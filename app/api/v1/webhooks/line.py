"""
LINE Webhook エンドポイント
LINE Messaging APIからのWebhookイベントを処理します。
"""

import base64
import json
import logging
import time
from typing import Any, Dict
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import Response

from app.core.config import settings
from app.core.security import verify_webhook_signature
from app.core.tasks_queue import (
    enqueue_line_event,
    is_line_tasks_queue_configured,
)
from app.core.tasks_security import LineWorkerAuthError, verify_line_worker_token
from app.db.session import async_session_maker
from app.repositories.firestore_conversation_repository import (
    FirestoreConversationRepository,
)
from app.repositories.firestore_webhook_claim_repository import (
    FirestoreWebhookEventClaimRepository,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks", tags=["LINE Webhooks"])


def _resolve_event_id(event: Dict[str, Any]) -> str:
    """LINE配信のwebhookEventIdを取得する。欠落時は一時IDを払い出す。"""
    event_id = event.get("webhookEventId")
    if isinstance(event_id, str) and event_id:
        return event_id
    return uuid4().hex


def _decode_worker_payload(body: bytes) -> Dict[str, Any]:
    """ワーカー本文をデコードする。

    新形式は生のJSONバイト列。旧形式（bodyを誤ってBase64エンコードして
    登録したタスク）はJSON解析失敗時に一度だけBase64デコードして再試行する。
    いずれも検証は呼び出し側で行うため、不正な値はValueErrorを送出する。
    """
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        try:
            # 旧形式はurlsafe_b64encodeで登録されたため、urlsafe_decodeは
            # 標準・URLセーフ両方のアルファベットを受け付けて安全に扱える。
            decoded = base64.urlsafe_b64decode(body)
            payload = json.loads(decoded)
        except (
            json.JSONDecodeError,
            UnicodeDecodeError,
            ValueError,
            TypeError,
        ):
            raise ValueError("invalid_worker_payload")
    if not isinstance(payload, dict):
        raise ValueError("invalid_worker_payload")
    return payload


async def _process_one_event(
    event: Dict[str, Any],
    line_service: Any,
    rag_service: Any,
    conversation_repository: Any = None,
) -> None:
    """単一のLINEイベントを処理し、失敗時は例外を伝播させる。

    Cloud Tasksワーカーはこの例外を受けて5xxを返し、キューの再試行で
    未完了イベントの再処理を実現する。
    """
    # BackgroundTasks はリクエストスコープ外のため get_db（Depends）が使えない。
    # DATABASE_BACKEND に応じてDBセッションを取得
    if settings.database_backend == "firestore":
        # Firestore時はDBセッション不要
        result = await line_service.process_webhook_event(event, db=None)
    else:
        # PostgreSQL時はasync_session_makerでセッションを取得
        async with async_session_maker() as db:
            result = await line_service.process_webhook_event(event, db)

    if not result:
        return

    # 回数制限とプラン別RAG設定を確定してからRAGを実行する。
    # 上限超過時の不要なVertex AI呼び出しと、誤コーパス利用を防ぐ。
    if (
        result.get("status") == "processed"
        and result.get("message")
        and result.get("reply_token")
    ):
        rag_result: Dict[str, Any] = {}
        try:
            rag_started = time.perf_counter()
            rag_result = await rag_service.query(
                text=result["message"],
                max_results=10,
                corpus_id=result.get("corpus_id"),
                model_name=result.get("model_name"),
                user_id=result.get("user_id"),
                plan=result.get("plan") or "free",
            )
            answer = rag_result.get(
                "answer",
                "申し訳ありません、回答を生成できませんでした。",
            )
            logger.info(
                "LINE RAG latency: %.1fms",
                (time.perf_counter() - rag_started) * 1000,
            )
        except Exception as exc:
            logger.error(
                "RAG query failed: error_type=%s",
                type(exc).__name__,
            )
            answer = (
                "申し訳ありません、エラーが発生しました。"
                "しばらくしてからもう一度お試しください。"
            )

        await line_service._send_reply(result["reply_token"], answer)

        # 回答送信に成功した場合だけ会話を保存する。保存失敗が
        # 返信済みの回答や他イベント処理を止めないようにする。
        if rag_result:
            try:
                repository = (
                    conversation_repository
                    or FirestoreConversationRepository()
                )
                await repository.save_conversation(
                    question_text=result["message"],
                    answer_text=answer,
                )
            except Exception as exc:
                logger.error(
                    "Conversation save failed after LINE reply: error_type=%s",
                    type(exc).__name__,
                )


async def _process_line_events(
    events: list,
    line_service: Any,
    rag_service: Any,
    conversation_repository: Any = None,
) -> None:
    """
    LINE イベントをバックグラウンドで処理します

    Webhook は即座に 200 OK を返す必要があるため、
    メッセージ処理はバックグラウンドタスクで実行します。

    Phase 1（現在）のメインフロー（Stripe/DB 不要）:
      message イベント → RAG 応答生成 → リプライ送信。
    Phase 2: line_service.process_webhook_event 内でサブスク検証が入り、
      result に制限/拒否フラグが設定される（下記 [Phase 2] マーカー参照）。

    Args:
        events: LINE イベントのリスト
        line_service: LineService インスタンス
        rag_service: RAGService インスタンス
    """
    for event in events:
        try:
            await _process_one_event(
                event,
                line_service,
                rag_service,
                conversation_repository,
            )
        except Exception as exc:
            logger.error(
                "Error processing LINE event: error_type=%s",
                type(exc).__name__,
            )


@router.post("/line")
async def handle_line_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
) -> Response:
    """
    LINE Webhook を処理します

    LINE Platform からの Webhook リクエストを受け付けます。
    HMAC-SHA256 署名でリクエストを検証し、即座に 200 OK を返却した後、
    バックグラウンドでメッセージ処理を実行します。

    Returns:
        200 OK（即座に返却）
    """
    # raw body を取得（署名検証に必要）
    body = await request.body()

    # 署名ヘッダーを取得
    signature = request.headers.get("X-Line-Signature", "")

    # 署名検証
    if not verify_webhook_signature(body, signature, settings.line_channel_secret):
        logger.warning("Invalid LINE webhook signature")
        return Response(
            content=json.dumps({"error": "Invalid signature"}),
            status_code=401,
            media_type="application/json",
        )

    # JSON パース
    try:
        data: Dict[str, Any] = json.loads(body)
    except json.JSONDecodeError:
        logger.warning("Invalid JSON in LINE webhook")
        return Response(
            content=json.dumps({"error": "Invalid JSON"}),
            status_code=400,
            media_type="application/json",
        )

    # イベントを取得
    events = data.get("events", [])
    if not events:
        return Response(content="{}", media_type="application/json")

    # Cloud Tasks経由処理が有効な場合は、イベントごとにタスク登録して
    # 即座に200を返す。ワーカーは処理完了までHTTPリクエストを維持するため、
    # Cloud Runのリクエストベース課金でも応答後のCPU制限を受けない。
    # 登録に失敗したイベントだけ従来どおりインライン処理へフォールバックする。
    if is_line_tasks_queue_configured():
        fallback_events = []
        for event in events:
            event_id = _resolve_event_id(event)
            try:
                await enqueue_line_event(event=event, event_id=event_id)
            except Exception as exc:
                logger.warning(
                    "LINE task enqueue failed; processing inline: "
                    "event_id=%s error_type=%s",
                    event_id,
                    type(exc).__name__,
                )
                fallback_events.append(event)
        if fallback_events:
            background_tasks.add_task(
                _process_line_events,
                events=fallback_events,
                line_service=request.app.state.line_service,
                rag_service=request.app.state.rag_service,
            )
        return Response(content="{}", media_type="application/json")

    # バックグラウンドでイベント処理
    background_tasks.add_task(
        _process_line_events,
        events=events,
        line_service=request.app.state.line_service,
        rag_service=request.app.state.rag_service,
    )

    # 即座に 200 OK を返す（LINE の要件）
    return Response(content="{}", media_type="application/json")


@router.post("/line-worker")
async def handle_line_worker_event(request: Request) -> Response:
    """Cloud Tasksから呼び出されるLINE回答処理ワーカー。

    Cloud Tasksが署名したOIDCトークンを検証した後、単一イベントを処理する。
    LINEへの返信が完了するまでHTTPレスポンスを返さないため、処理中は
    Cloud RunのCPU割り当てが維持される。失敗時は5xxを返してキューの
    再試行に委ねる。重複配信はFirestore claimで排除する。
    """
    try:
        await verify_line_worker_token(request.headers.get("Authorization", ""))
    except LineWorkerAuthError as exc:
        logger.warning(
            "LINE worker auth rejected: reason=%s",
            exc.code,
        )
        return Response(
            content=json.dumps({"error": "unauthorized"}),
            status_code=401,
            media_type="application/json",
        )

    body = await request.body()
    try:
        payload = _decode_worker_payload(body)
        event = payload["event"]
        event_id = str(payload["event_id"])
        if not isinstance(event, dict) or not event_id:
            raise ValueError("invalid_worker_payload")
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        logger.warning("LINE worker received invalid payload")
        return Response(
            content=json.dumps({"error": "invalid_payload"}),
            status_code=400,
            media_type="application/json",
        )

    claim_repository = FirestoreWebhookEventClaimRepository()
    claimed = await claim_repository.try_claim(event_id)
    if not claimed:
        logger.info(
            "LINE worker skipped duplicate event: event_id=%s",
            event_id,
        )
        return Response(
            content=json.dumps({"status": "duplicate"}),
            media_type="application/json",
        )

    try:
        await _process_one_event(
            event,
            line_service=request.app.state.line_service,
            rag_service=request.app.state.rag_service,
        )
    except Exception as exc:
        logger.error(
            "LINE worker processing failed: event_id=%s error_type=%s",
            event_id,
            type(exc).__name__,
        )
        await claim_repository.release(event_id)
        return Response(
            content=json.dumps({"error": "processing_failed"}),
            status_code=500,
            media_type="application/json",
        )

    await claim_repository.mark_completed(event_id)
    logger.info("LINE worker completed: event_id=%s", event_id)
    return Response(content="{}", media_type="application/json")

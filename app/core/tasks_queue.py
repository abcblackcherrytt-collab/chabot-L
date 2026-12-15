"""Cloud Tasksキュー操作（LINE Webhook非同期処理用）。

単一のLINE WebhookイベントをCloud Tasksへ登録する。クライアントは遅延生成して
プロセス内で共有し、タスク発行ごとのSDK初期化を避ける。
google-cloud-tasksが未インストールの環境でもimportしないよう、SDK importは
関数内で行う（ローカルテストは本モジュールの関数をモックして実行する）。
"""

import json
import logging
import threading
from typing import Any, Dict

from app.core.config import settings

logger = logging.getLogger(__name__)

# Cloud Tasksから呼び出される回答処理ワーカーのパス。
# webhookルーター（prefix=/webhooks, /api/v1）に登録される。
LINE_WORKER_PATH = "/api/v1/webhooks/line-worker"

_client: Any = None
_client_lock = threading.Lock()


def resolve_project_id() -> str:
    """タスク発行先のGCPプロジェクトIDを返す。"""
    return settings.line_tasks_project_id or settings.firestore_project_id


def resolve_worker_url() -> str:
    """タスク配信先のワーカーURLを組み立てる。"""
    audience = settings.line_tasks_audience.strip()
    if not audience:
        raise LookupError("line_tasks_audience_not_configured")
    return audience.rstrip("/") + LINE_WORKER_PATH


def is_line_tasks_queue_configured() -> bool:
    """Cloud Tasks経由処理の有効化に必要な設定が揃っているかを返す。"""
    return bool(
        settings.line_tasks_enabled
        and settings.line_tasks_invoker_service_account.strip()
        and settings.line_tasks_invoker_subject.strip()
        and settings.line_tasks_audience.strip()
    )


def validate_line_tasks_configuration() -> None:
    """Cloud Tasks有効時の設定不備を起動時に検出する。"""
    if settings.line_tasks_enabled and not is_line_tasks_queue_configured():
        raise RuntimeError("line_tasks_enabled_but_not_configured")


def _get_async_client() -> Any:
    """プロセス内で共有するCloudTasksAsyncClientを返す（遅延生成）。"""
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                from google.cloud import tasks_v2

                _client = tasks_v2.CloudTasksAsyncClient()
    return _client


async def enqueue_line_event(event: Dict[str, Any], event_id: str) -> None:
    """単一のLINE WebhookイベントをCloud Tasksへ登録する。

    失敗時は例外を伝播させ、呼び出し元（Webhookエンドポイント）が
    従来のインライン処理へフォールバックする。
    """
    from google.cloud import tasks_v2

    client = _get_async_client()
    project_id = resolve_project_id()
    location = settings.line_tasks_queue_location
    queue = settings.line_tasks_queue_name
    parent = client.queue_path(project_id, location, queue)
    payload = build_line_task_payload(event, event_id)
    task = {
        # 同名タスクは約1時間の重複登録が拒否され、LINE/Webhook再送による
        # 二重タスク作成を抑える。冪等性の本処理はワーカー側のclaimで行う。
        "name": f"{parent}/tasks/line-{event_id}",
        "http_request": {
            "http_method": tasks_v2.HttpMethod.POST,
            "url": resolve_worker_url(),
            "headers": {"Content-Type": "application/json"},
            "body": payload,
            "oidc_token": {
                "service_account_email": settings.line_tasks_invoker_service_account,
                "audience": settings.line_tasks_audience,
            },
        },
    }
    await client.create_task(request={"parent": parent, "task": task})
    logger.info(
        "LINE event task enqueued: event_id=%s queue=%s/%s",
        event_id,
        location,
        queue,
    )


def build_line_task_payload(event: Dict[str, Any], event_id: str) -> bytes:
    """Cloud Tasks本文用のJSONバイト列を構築する。

    Python SDKはhttp_request.bodyに生のバイト列を渡すとそのまま配信する。
    ここで追加のBase64エンコードを施すと、ワーカー側のjson.loadsが失敗する。
    """
    return json.dumps(
        {"event": event, "event_id": event_id},
        ensure_ascii=False,
    ).encode("utf-8")


async def close_tasks_queue_client() -> None:
    """共有Cloud Tasksクライアントのtransportを閉じる。"""
    global _client
    client = _client
    _client = None
    if client is not None:
        await client.transport.close()

"""LINE Webhookイベント重複処理排除用のclaimリポジトリ。

同一webhookEventIdの並行処理・再試行処理をFirestoreトランザクションで直列化し、
二重返信と二重の回数加算を防ぐ。処理が完了したイベントはcompleted状態で
保持し、TTL経過後も再処理しない。processing状態のclaimがTTLを過ぎた場合は
再取得できる（ワーカークラッシュ後の自己回復用）。
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from google.cloud import firestore

from app.core.config import settings
from app.core.firestore import get_firestore_client_sync

logger = logging.getLogger(__name__)


class FirestoreWebhookEventClaimRepository:
    """line_webhook_event_claimsコレクションでイベント処理権を管理する。"""

    collection_name = "line_webhook_event_claims"
    STATUS_PROCESSING = "processing"
    STATUS_COMPLETED = "completed"

    def __init__(
        self,
        client: Optional[firestore.AsyncClient] = None,
        claim_ttl_seconds: Optional[int] = None,
    ):
        self.db = client or get_firestore_client_sync()
        self.claim_ttl_seconds = (
            claim_ttl_seconds
            if claim_ttl_seconds is not None
            else settings.line_tasks_claim_ttl_seconds
        )

    @staticmethod
    def _utc_now() -> datetime:
        return datetime.now(timezone.utc)

    async def try_claim(self, event_id: str) -> bool:
        """イベント処理権を取得する。新鮮なclaimが既にある場合はFalse。"""
        doc_ref = self.db.collection(self.collection_name).document(event_id)
        transaction = self.db.transaction()
        now = self._utc_now()
        result = {"claimed": False}

        @firestore.async_transactional
        async def claim(tx: firestore.AsyncTransaction) -> None:
            snapshot = await doc_ref.get(transaction=tx)
            if snapshot.exists:
                data = snapshot.to_dict() or {}
                claimed_at = data.get("claimed_at")
                if isinstance(claimed_at, datetime) and claimed_at.tzinfo is None:
                    claimed_at = claimed_at.replace(tzinfo=timezone.utc)
                if data.get("status") == self.STATUS_COMPLETED:
                    # 完了済みイベントはTTL経過でも再処理しない。
                    return
                if (
                    isinstance(claimed_at, datetime)
                    and now - claimed_at < timedelta(seconds=self.claim_ttl_seconds)
                ):
                    # 進行中の新鮮なclaimは重複配信とみなす。
                    return
            tx.set(
                doc_ref,
                {"status": self.STATUS_PROCESSING, "claimed_at": now},
            )
            result["claimed"] = True

        await claim(transaction)
        return result["claimed"]

    async def mark_completed(self, event_id: str) -> None:
        """処理完了を記録し、以降の重複配信を確実に拒否する。"""
        doc_ref = self.db.collection(self.collection_name).document(event_id)
        await doc_ref.set(
            {
                "status": self.STATUS_COMPLETED,
                "claimed_at": firestore.SERVER_TIMESTAMP,
                "completed_at": self._utc_now(),
            },
            merge=True,
        )

    async def release(self, event_id: str) -> None:
        """処理失敗時にclaimを解放し、再試行で再処理できるようにする。"""
        doc_ref = self.db.collection(self.collection_name).document(event_id)
        try:
            await doc_ref.delete()
        except Exception as exc:
            logger.warning(
                "Webhook claim release failed: event_id=%s error_type=%s",
                event_id,
                type(exc).__name__,
            )

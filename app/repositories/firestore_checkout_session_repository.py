"""Stripe Checkout重複申し込み防止用のFirestoreロック。"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from google.cloud import firestore

from app.core.firestore import get_firestore_client_sync


class FirestoreCheckoutSessionRepository:
    """ユーザー単位でCheckout開始処理を直列化する。"""

    collection_name = "stripe_checkout_sessions"
    claim_ttl = timedelta(minutes=10)

    def __init__(self, client: Optional[firestore.AsyncClient] = None) -> None:
        self.db = client or get_firestore_client_sync()

    async def claim(self, user_id: str) -> Dict[str, Any]:
        """Checkout開始権を取得し、既存OpenセッションがあればURLを返す。"""
        document = self.db.collection(self.collection_name).document(user_id)
        transaction = self.db.transaction()

        @firestore.async_transactional
        async def claim_in_transaction(tx) -> Dict[str, Any]:
            snapshot = await document.get(transaction=tx)
            now = datetime.now(timezone.utc)
            if snapshot.exists:
                stored = snapshot.to_dict()
                expires_at = self._as_utc(stored.get("expires_at"))
                if expires_at and expires_at > now:
                    return {
                        "claimed": False,
                        "claim_id": stored.get("claim_id"),
                        "checkout_session_id": stored.get("checkout_session_id"),
                        "checkout_url": stored.get("checkout_url"),
                    }

            claim_id = str(uuid.uuid4())
            tx.set(
                document,
                {
                    "user_id": user_id,
                    "claim_id": claim_id,
                    "status": "claimed",
                    "checkout_session_id": None,
                    "checkout_url": None,
                    "acquired_at": now,
                    "expires_at": now + self.claim_ttl,
                },
            )
            return {"claimed": True, "claim_id": claim_id}

        return await claim_in_transaction(transaction)

    async def record(
        self,
        user_id: str,
        *,
        claim_id: str,
        checkout_session_id: str,
        checkout_url: str,
    ) -> None:
        """作成済みCheckoutセッションを記録して再入口に使えるようにする。"""
        await self.db.collection(self.collection_name).document(user_id).update(
            {
                "status": "open",
                "claim_id": claim_id,
                "checkout_session_id": checkout_session_id,
                "checkout_url": checkout_url,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        )

    async def release(self, user_id: str, claim_id: str) -> None:
        """指定したclaim_idのCheckout開始権を解放する。"""
        document = self.db.collection(self.collection_name).document(user_id)
        transaction = self.db.transaction()

        @firestore.async_transactional
        async def release_in_transaction(tx) -> None:
            snapshot = await document.get(transaction=tx)
            if not snapshot.exists:
                return
            stored = snapshot.to_dict()
            if stored.get("claim_id") != claim_id:
                return
            tx.delete(document)

        await release_in_transaction(transaction)

    async def invalidate(
        self,
        user_id: str,
        checkout_session_id: str,
    ) -> None:
        """指定したOpenセッションの再入口用クレームを削除する。"""
        document = self.db.collection(self.collection_name).document(user_id)
        transaction = self.db.transaction()

        @firestore.async_transactional
        async def invalidate_in_transaction(tx) -> None:
            snapshot = await document.get(transaction=tx)
            if not snapshot.exists:
                return
            stored = snapshot.to_dict()
            if stored.get("checkout_session_id") != checkout_session_id:
                return
            tx.delete(document)

        await invalidate_in_transaction(transaction)

    @staticmethod
    def _as_utc(value: Any) -> Optional[datetime]:
        if isinstance(value, str):
            try:
                value = datetime.fromisoformat(value)
            except ValueError:
                return None
        if isinstance(value, datetime):
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
            return value
        return None

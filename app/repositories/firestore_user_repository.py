"""
Firestoreユーザーリポジトリ
Firestoreをデータベースバックエンドとして使用するユーザーリポジトリ実装です。
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional, Dict, Any

from google.cloud import firestore

from app.core.firestore import get_firestore_client_sync
from app.repositories.base_user_repository import BaseUserRepository

logger = logging.getLogger(__name__)


class FirestoreUserRepository(BaseUserRepository):
    """
    Firestoreユーザーリポジトリ

    Firestoreをデータベースとして使用する実装です。
    """

    def __init__(self, client: Optional[firestore.AsyncClient] = None):
        """Firestoreクライアントを初期化します"""
        self.db = client or get_firestore_client_sync()
        logger.info("Firestore user repository initialized")

    async def increment_auth_version(self, user_id: str) -> int:
        """認証世代を原子的に+1して返す（全セッション即時失効用）。

        世代番号は全Refresh/Access Tokenの検証に使われ、番号が古い
        トークンは失効扱いになる。

        Raises:
            LookupError: ユーザーが存在しない場合
        """
        doc_ref = self.db.collection('users').document(user_id)
        transaction = self.db.transaction()

        @firestore.async_transactional
        async def update_in_transaction(tx):
            doc = await doc_ref.get(transaction=tx)
            if not doc.exists:
                return None
            data = doc.to_dict() or {}
            next_version = int(data.get('auth_version') or 0) + 1
            tx.update(
                doc_ref,
                {
                    'auth_version': next_version,
                    'updated_at': datetime.now(timezone.utc).isoformat(),
                },
            )
            return next_version

        result = await update_in_transaction(transaction)
        if result is None:
            raise LookupError("user_not_found")
        logger.info("User auth version incremented: version=%s", result)
        return result

    async def find_by_line_user_id(self, line_user_id: str) -> Optional[Dict[str, Any]]:
        """
        LINEユーザーIDでユーザーを検索します

        Args:
            line_user_id: LINEユーザーID

        Returns:
            ユーザーデータの辞書、存在しない場合はNone
        """
        try:
            docs = await self.db.collection('users')\
                .where('line_user_id', '==', line_user_id)\
                .limit(1)\
                .get()

            for doc in docs:
                user_data = doc.to_dict()
                user_data['id'] = doc.id
                logger.debug("User found by LINE user ID")
                return user_data

            logger.debug("User not found by LINE user ID")
            return None

        except Exception as e:
            logger.error("Error finding user by LINE user ID: error_type=%s", type(e).__name__)
            raise

    async def create_line_user(
        self,
        line_user_id: str,
        display_name: str = "",
        email: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        LINEユーザーを新規作成します

        Args:
            line_user_id: LINEユーザーID
            display_name: 表示名
            email: メールアドレス（任意）

        Returns:
            作成されたユーザーデータの辞書
        """
        try:
            now = datetime.now(timezone.utc)
            user_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"line:{line_user_id}"))
            document = self.db.collection('users').document(user_id)
            transaction = self.db.transaction()

            @firestore.async_transactional
            async def create_in_transaction(tx) -> Dict[str, Any]:
                snapshot = await document.get(transaction=tx)
                if snapshot.exists:
                    existing = snapshot.to_dict() or {}
                    existing.setdefault('id', user_id)
                    return existing

                user_data = {
                    'id': user_id,
                    'line_user_id': line_user_id,
                    'display_name': display_name or f"User_{line_user_id[:8]}",
                    'email': email,
                    'subscription_plan': 'free',
                    'subscription_status': 'active',
                    'is_active': True,
                    'role': 'user',
                    'created_at': now.isoformat(),
                    'updated_at': now.isoformat()
                }
                tx.set(document, user_data)
                return user_data

            # follow・message・LINE Loginが同時に到着しても、Transactionで
            # 同一ユーザーを作成・読み込みし、保存済みフィールドを上書きしない。
            return await create_in_transaction(transaction)

        except Exception as e:
            logger.error("Error creating user: error_type=%s", type(e).__name__)
            raise

    async def find_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        """
        IDでユーザーを検索します

        Args:
            user_id: ユーザーID

        Returns:
            ユーザーデータの辞書、存在しない場合はNone
        """
        try:
            doc = await self.db.collection('users').document(user_id).get()

            if doc.exists:
                user_data = doc.to_dict()
                user_data['id'] = doc.id
                logger.debug("User found by internal ID")
                return user_data

            logger.debug("User not found by internal ID")
            return None

        except Exception as e:
            logger.error("Error finding user by ID: error_type=%s", type(e).__name__)
            raise

    async def get_subscription_plan(self, user_id: str) -> str:
        """
        ユーザーのサブスクリプションプランを取得します

        Args:
            user_id: ユーザーID

        Returns:
            サブスクリプションプラン（'free', 'basic', 'pro'）
        """
        user_data = await self.find_by_id(user_id)
        if user_data:
            return user_data.get('subscription_plan', 'free')

        return 'free'

    async def update_subscription_plan(self, user_id: str, plan: str) -> Dict[str, Any]:
        """
        サブスクリプションプランを更新します

        Args:
            user_id: ユーザーID
            plan: 新しいプラン（'free', 'basic', 'pro'）

        Returns:
            更新後のユーザーデータ
        """
        try:
            doc_ref = self.db.collection('users').document(user_id)

            # 更新データ
            update_data = {
                'subscription_plan': plan,
                'updated_at': datetime.now(timezone.utc).isoformat()
            }

            # プラン変更に応じてステータスも更新
            if plan == 'free':
                update_data['subscription_status'] = 'active'

            await doc_ref.update(update_data)

            # 更新後のデータを取得
            doc = await doc_ref.get()
            if not doc.exists:
                raise LookupError(f"User not found after plan update: {user_id}")
            updated_data = doc.to_dict()
            updated_data['id'] = doc.id

            logger.info("Updated user subscription plan: plan=%s", plan)
            return updated_data

        except Exception as e:
            logger.error("Error updating subscription plan: error_type=%s", type(e).__name__)
            raise

    async def update_subscription_data(
        self,
        user_id: str,
        updates: Dict[str, Any],
    ) -> None:
        """Stripe Webhookから許可されたサブスクリプション項目だけを更新する。"""
        allowed_fields = {
            "subscription_plan",
            "subscription_status",
            "stripe_subscription_id",
            "stripe_subscription_created_at",
            "current_period_start",
            "current_period_end",
            "cancel_at_period_end",
            "last_invoice_id",
            "last_invoice_status",
            "last_payment_at",
            "payment_failed_at",
        }
        invalid_fields = set(updates) - allowed_fields
        if invalid_fields:
            raise ValueError(
                "Unsupported subscription fields: "
                + ", ".join(sorted(invalid_fields))
            )

        update_data = dict(updates)
        update_data["updated_at"] = datetime.now(timezone.utc).isoformat()
        await self.db.collection("users").document(user_id).update(update_data)
        logger.info("Updated Stripe subscription state")

    async def is_active(self, user_id: str) -> bool:
        """
        ユーザーがアクティブかどうかを確認します

        Args:
            user_id: ユーザーID

        Returns:
            アクティブならTrue、そうでなければFalse
        """
        user_data = await self.find_by_id(user_id)
        if user_data:
            return user_data.get('is_active', False)

        return False

    async def deactivate_user(self, user_id: str) -> None:
        """
        ユーザーを非アクティブ化します（退会処理）

        Args:
            user_id: ユーザーID
        """
        try:
            doc_ref = self.db.collection('users').document(user_id)

            await doc_ref.update({
                'is_active': False,
                'updated_at': datetime.now(timezone.utc).isoformat()
            })

            logger.info("Deactivated user")

        except Exception as e:
            logger.error("Error deactivating user: error_type=%s", type(e).__name__)
            raise

    async def activate_user(self, user_id: str) -> None:
        """再フォローした既存ユーザーを有効化する。"""
        try:
            now = datetime.now(timezone.utc).isoformat()
            await self.db.collection('users').document(user_id).update({
                'is_active': True,
                'deactivated_at': None,
                'reactivated_at': now,
                'updated_at': now,
            })
            logger.info("Activated user")
        except Exception as e:
            logger.error("Error activating user: error_type=%s", type(e).__name__)
            raise

    # ===== Stripe 顧客管理関連メソッド =====

    async def find_by_stripe_customer_id(self, stripe_customer_id: str) -> Optional[Dict[str, Any]]:
        """
        Stripe カスタマーID でユーザーを検索します

        Args:
            stripe_customer_id: Stripe カスタマーID

        Returns:
            ユーザーデータの辞書、存在しない場合は None
        """
        try:
            docs = await self.db.collection('users')\
                .where('stripe_customer_id', '==', stripe_customer_id)\
                .limit(1)\
                .get()

            for doc in docs:
                user_data = doc.to_dict()
                user_data['id'] = doc.id
                logger.debug("User found by Stripe customer ID")
                return user_data

            logger.debug("User not found by Stripe customer ID")
            return None

        except Exception as e:
            logger.error("Error finding user by Stripe customer ID: error_type=%s", type(e).__name__)
            raise

    async def update_stripe_customer_id(self, user_id: str, stripe_customer_id: str) -> None:
        """
        ユーザーに Stripe カスタマーID を紐付けます

        Args:
            user_id: ユーザーID
            stripe_customer_id: Stripe カスタマーID
        """
        try:
            doc_ref = self.db.collection('users').document(user_id)

            await doc_ref.update({
                'stripe_customer_id': stripe_customer_id,
                'updated_at': datetime.now(timezone.utc).isoformat()
            })

            logger.info("Updated Stripe customer link")

        except Exception as e:
            logger.error("Error updating Stripe customer ID: error_type=%s", type(e).__name__)
            raise

    async def get_stripe_customer_id(self, user_id: str) -> Optional[str]:
        """
        ユーザーの Stripe カスタマーID を取得します

        Args:
            user_id: ユーザーID

        Returns:
            Stripe カスタマーID、存在しない場合は None
        """
        user_data = await self.find_by_id(user_id)
        if user_data:
            return user_data.get('stripe_customer_id')

        return None

"""
Stripe決済サービス
Stripe決済との連携を管理するサービスを定義します。
"""

import logging
from typing import Any, Dict, List, Optional

from app.clients.stripe import StripeClient, StripeError
from app.core.config import settings
from app.core.pricing import ACTIVE_STRIPE_SUBSCRIPTION_STATUSES
from app.repositories.firestore_stripe_event_repository import (
    FirestoreStripeEventRepository,
)
from app.repositories.firestore_user_repository import FirestoreUserRepository
from app.services.line_service import LineService

logger = logging.getLogger(__name__)


class StripeService:
    """
    Stripe決済サービス

    サブスクリプションの管理と決済処理を行います。
    冪等性と順序逆転対策を含みます。
    """

    def __init__(
        self,
        stripe_client: Optional[StripeClient] = None,
        event_repository: Optional[FirestoreStripeEventRepository] = None,
        user_repository: Optional[FirestoreUserRepository] = None,
        line_service: Optional[LineService] = None,
    ):
        """
        Stripeサービスを初期化します

        Args:
            stripe_client: Stripeクライアント（オプション）
        """
        self.client = stripe_client or StripeClient()
        self.event_repository = event_repository
        self.user_repository = user_repository
        self.line_service = line_service
        logger.info("Stripe service initialized")

    def _event_repository(self) -> FirestoreStripeEventRepository:
        """Webhook処理時だけFirestoreイベントリポジトリを生成する。"""
        if self.event_repository is None:
            self.event_repository = FirestoreStripeEventRepository()
        return self.event_repository

    def _user_repository(self) -> FirestoreUserRepository:
        """Webhook処理時だけFirestoreユーザーリポジトリを生成する。"""
        if self.user_repository is None:
            self.user_repository = FirestoreUserRepository()
        return self.user_repository

    def _line_service(self) -> LineService:
        """通知が必要な場合だけLINEサービスを生成する。"""
        if self.line_service is None:
            self.line_service = LineService()
        return self.line_service

    @staticmethod
    def _is_stale_subscription(user: Dict[str, Any], subscription_id: str) -> bool:
        """現在の契約と競合する古いSubscriptionイベントかを判定する。"""
        if not subscription_id:
            return False
        current_id = user.get("stripe_subscription_id")
        current_status = user.get("subscription_status")
        if not current_id or current_id == subscription_id:
            return False
        # 解約済みの旧契約IDは、再契約の新しいイベントを受け付けるため除外する。
        return current_status != "canceled"

    @staticmethod
    def _should_accept_subscription(
        user: Dict[str, Any],
        subscription: Dict[str, Any],
    ) -> bool:
        """最新契約として保存してよいSubscriptionかを判定する。"""
        current_id = user.get("stripe_subscription_id")
        subscription_id = subscription.get("id")
        if not current_id or current_id == subscription_id:
            return True

        current_created = user.get("stripe_subscription_created_at")
        subscription_created = subscription.get("created")
        if current_created is not None and subscription_created is not None:
            return subscription_created >= current_created
        # 作成時刻が揃わない旧データでは、有効な契約だけを新しい候補として
        # 受け付ける。終了済みイベントで現在の未払い契約を上書きしない。
        return subscription.get("status") in ACTIVE_STRIPE_SUBSCRIPTION_STATUSES

    @staticmethod
    def _plan_from_subscription(subscription: Dict[str, Any]) -> Optional[str]:
        """最新契約状態に応じた保存プランを解決する。"""
        price_id = StripeService._subscription_price_id(subscription)
        if not price_id:
            return None
        from app.core.pricing import get_plan_from_price_id

        plan = get_plan_from_price_id(price_id)
        if subscription.get("status") not in ACTIVE_STRIPE_SUBSCRIPTION_STATUSES:
            return "free"
        return plan

    @staticmethod
    def _event_customer_id(event: Dict[str, Any]) -> Optional[str]:
        """イベントから顧客単位ロックのキーを取り出す。"""
        customer_id = event.get("data", {}).get("object", {}).get("customer")
        return customer_id if isinstance(customer_id, str) and customer_id else None

    def _event_mode_matches(self, event: Dict[str, Any]) -> bool:
        """イベントのテスト/本番モードがAPI鍵と一致するかを判定する。"""
        livemode = event.get("livemode")
        if livemode is None:
            return True
        secret_key = getattr(self.client, "secret_key", "") or ""
        if not isinstance(secret_key, str):
            return True
        expected_live = secret_key.startswith(("sk_live_", "rk_live_"))
        return bool(livemode) == expected_live

    async def create_customer(
        self,
        email: str,
        name: Optional[str] = None,
        metadata: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        顧客を作成します

        [Phase 2] Phase 1（現在）では未使用（呼び出し元なし）。
        Phase 2 の接続ポイント:
          - line_service._handle_follow_event でユーザー作成時に呼ぶ [Phase 2 マーカー A4]
          - auth_line callback で初回ログイン時に呼ぶ [Phase 2 マーカー C1]

        Args:
            email: 顧客メールアドレス
            name: 顧客名（オプション）
            metadata: メタデータ（オプション）

        Returns:
            作成された顧客情報

        Raises:
            StripeError: 顧客作成エラーが発生した場合
        """
        try:
            customer = await self.client.create_customer(
                email=email,
                name=name,
                metadata=metadata,
            )
            return {
                "id": customer.get("id"),
                "email": customer.get("email"),
                "name": customer.get("name"),
                "created": customer.get("created"),
            }

        except StripeError as e:
            logger.error("Failed to create customer: error_type=%s", type(e).__name__)
            raise

    async def create_subscription(
        self,
        customer_id: str,
        price_id: str,
        payment_method_id: str,
        metadata: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        サブスクリプションを作成します

        Args:
            customer_id: 顧客ID
            price_id: 価格ID
            payment_method_id: 支払い方法ID
            metadata: メタデータ（オプション）

        Returns:
            作成されたサブスクリプション情報

        Raises:
            StripeError: サブスクリプション作成エラーが発生した場合
        """
        try:
            subscription = await self.client.create_subscription(
                customer_id=customer_id,
                price_id=price_id,
                payment_method_id=payment_method_id,
                metadata=metadata,
            )

            # 最新の請求書情報を取得
            invoice = subscription.get("latest_invoice") or {}
            payment_intent = invoice.get("payment_intent") or {}

            return {
                "id": subscription.get("id"),
                "customer_id": subscription.get("customer"),
                "status": subscription.get("status"),
                "price_id": (
                    subscription.get("items", {}).get("data", [{}])[0]
                    .get("price", {})
                    .get("id")
                ),
                "current_period_start": self._subscription_periods(subscription)[0],
                "current_period_end": self._subscription_periods(subscription)[1],
                "cancel_at_period_end": subscription.get("cancel_at_period_end"),
                "created": subscription.get("created"),
                "latest_invoice": {
                    "id": invoice.get("id"),
                    "amount": invoice.get("amount"),
                    "currency": invoice.get("currency"),
                    "status": invoice.get("status"),
                    "payment_intent_id": payment_intent.get("id"),
                },
            }

        except StripeError as e:
            logger.error("Failed to create subscription: error_type=%s", type(e).__name__)
            raise

    async def cancel_subscription(
        self,
        subscription_id: str,
    ) -> Dict[str, Any]:
        """
        サブスクリプションをキャンセルします

        Args:
            subscription_id: サブスクリプションID

        Returns:
            キャンセルされたサブスクリプション情報

        Raises:
            StripeError: キャンセルエラーが発生した場合
        """
        try:
            subscription = await self.client.cancel_subscription(subscription_id)

            return {
                "id": subscription.get("id"),
                "customer_id": subscription.get("customer"),
                "status": subscription.get("status"),
                "cancel_at": subscription.get("canceled_at"),
                "cancel_at_period_end": subscription.get("cancel_at_period_end"),
                "current_period_end": self._subscription_periods(subscription)[1],
            }

        except StripeError as e:
            logger.error("Failed to cancel subscription: error_type=%s", type(e).__name__)
            raise

    async def get_subscription(
        self,
        subscription_id: str,
    ) -> Dict[str, Any]:
        """
        サブスクリプション情報を取得します

        Args:
            subscription_id: サブスクリプションID

        Returns:
            サブスクリプション情報

        Raises:
            StripeError: 取得エラーが発生した場合
        """
        try:
            subscription = await self.client.retrieve_subscription(subscription_id)

            return {
                "id": subscription.get("id"),
                "customer_id": subscription.get("customer"),
                "status": subscription.get("status"),
                "price_id": (
                    subscription.get("items", {}).get("data", [{}])[0]
                    .get("price", {})
                    .get("id")
                ),
                "current_period_start": subscription.get("current_period_start"),
                "current_period_end": subscription.get("current_period_end"),
                "cancel_at_period_end": subscription.get("cancel_at_period_end"),
                "created": subscription.get("created"),
                "updated_at": subscription.get("updated_at"),
            }

        except StripeError as e:
            logger.error("Failed to get subscription: error_type=%s", type(e).__name__)
            raise

    async def get_customer_subscriptions(
        self,
        customer_id: str,
    ) -> List[Dict[str, Any]]:
        """
        顧客のサブスクリプション一覧を取得します

        Args:
            customer_id: 顧客ID

        Returns:
            サブスクリプション情報のリスト

        Raises:
            StripeError: 取得エラーが発生した場合
        """
        try:
            # 顧客のサブスクリプションを取得
            subscriptions = await self.client.list_subscriptions(
                customer_id=customer_id
            )

            return [
                {
                    "id": sub.get("id"),
                    "status": sub.get("status"),
                    "price_id": (
                        sub.get("items", {}).get("data", [{}])[0]
                        .get("price", {})
                        .get("id")
                        if sub.get("items", {}).get("data")
                        else None
                    ),
                    "current_period_start": self._subscription_periods(sub)[0],
                    "current_period_end": self._subscription_periods(sub)[1],
                    "cancel_at_period_end": sub.get("cancel_at_period_end"),
                }
                for sub in subscriptions.get("data", [])
            ]

        except StripeError as e:
            logger.error(
                "Failed to get customer subscriptions: error_type=%s",
                type(e).__name__,
            )
            raise

    async def list_prices(
        self,
        lookup_keys: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        利用可能な価格一覧を取得します

        Args:
            lookup_keys: 価格識別子（オプション）

        Returns:
            価格情報のリスト

        Raises:
            StripeError: 取得エラーが発生した場合
        """
        try:
            prices = await self.client.list_prices(lookup_keys=lookup_keys)

            return [
                {
                    "id": price.get("id"),
                    "product_id": price.get("product"),
                    "unit_amount": price.get("unit_amount"),
                    "currency": price.get("currency"),
                    "interval": (price.get("recurring") or {}).get("interval"),
                    "interval_count": (
                        (price.get("recurring") or {}).get("interval_count")
                    ),
                    "nickname": price.get("nickname"),
                }
                for price in prices
            ]

        except StripeError as e:
            logger.error("Failed to list prices: error_type=%s", type(e).__name__)
            raise

    async def process_webhook_event(
        self,
        event: Dict[str, Any],
    ) -> bool:
        """
        Stripe Webhookイベントを処理します

        冪等性と順序逆転対策を含みます。

        Args:
            event: Stripe Webhookイベントデータ

        Returns:
            処理が成功すればTrue

        Raises:
            StripeError: 処理エラーが発生した場合
        """
        event_id = event.get("id")
        event_type = event.get("type")
        if not event_id or not event_type:
            logger.warning("Webhook event missing ID or type")
            return False

        event_repository = self._event_repository()
        claim_result = await event_repository.claim(
            event_id=event_id,
            event_type=event_type,
            event_created=event.get("created"),
        )
        if claim_result == "completed":
            logger.info("Stripe webhook event already completed")
            return True
        if claim_result == "in_progress":
            logger.warning("Stripe webhook event is already processing")
            return False

        if not self._event_mode_matches(event):
            logger.warning("Stripe webhook event mode mismatch")
            await event_repository.mark_failed(event_id, "livemode_mismatch")
            return False

        logger.info("Processing Stripe webhook event: event_type=%s", event_type)
        customer_id = self._event_customer_id(event)
        lock_claimed = False
        if customer_id:
            lock_claimed = await event_repository.claim_customer_lock(
                customer_id, event_id
            )
            if not lock_claimed:
                logger.warning("Stripe customer webhook lock is busy")
                await event_repository.mark_failed(event_id, "customer_lock_busy")
                return False

        try:
            handlers = {
                "invoice.paid": self._handle_invoice_paid,
                "invoice.payment_failed": self._handle_invoice_payment_failed,
                "checkout.session.completed": self._handle_checkout_completed,
                "customer.subscription.created": self._handle_subscription_created,
                "customer.subscription.updated": self._handle_subscription_updated,
                "customer.subscription.deleted": self._handle_subscription_deleted,
            }
            handler = handlers.get(event_type)
            if handler is None:
                logger.info("Unhandled event type accepted: %s", event_type)
                success = True
            else:
                success = await handler(event)

            if not success:
                await event_repository.mark_failed(event_id, "handler_failed")
                return False

            await event_repository.mark_completed(event_id)
            return True
        except Exception as exc:
            logger.error(
                "Webhook event processing failed: type=%s error=%s",
                event_type,
                type(exc).__name__,
            )
            await event_repository.mark_failed(
                event_id,
                f"processing_error:{type(exc).__name__}",
            )
            return False
        finally:
            if lock_claimed:
                try:
                    await event_repository.release_customer_lock(event_id)
                except Exception as exc:
                    logger.warning(
                        "Stripe customer lock release failed: error_type=%s",
                        type(exc).__name__,
                    )

    async def _handle_invoice_paid(
        self,
        event: Dict[str, Any],
    ) -> bool:
        """
        請求書支払い済みイベントを処理します

        Args:
            event: イベントデータ

        Returns:
            処理が成功すればTrue
        """
        invoice = event.get("data", {}).get("object", {})
        subscription_id = self._invoice_subscription_id(invoice)
        customer_id = invoice.get("customer")
        if not subscription_id or not customer_id:
            logger.warning("Invoice paid event missing subscription or customer")
            return False

        user = await self._user_repository().find_by_stripe_customer_id(customer_id)
        if not user:
            logger.warning("User not found for paid invoice customer")
            return False

        if subscription_id and self._is_stale_subscription(user, subscription_id):
            logger.info("Ignore paid invoice for an old subscription")
            return True

        subscription = await self.client.retrieve_subscription(subscription_id)
        try:
            plan = self._plan_from_subscription(subscription)
        except ValueError:
            logger.warning(
                "Ignore paid invoice with an unknown price: price_id=%s",
                self._subscription_price_id(subscription),
            )
            return True

        await self._user_repository().update_subscription_data(
            user["id"],
            {
                **self._subscription_updates(subscription, plan=plan),
                "last_invoice_id": invoice.get("id"),
                "last_invoice_status": "paid",
                "last_payment_at": event.get("created"),
            },
        )
        return True

    async def _handle_invoice_payment_failed(
        self,
        event: Dict[str, Any],
    ) -> bool:
        """
        請求書支払い失敗イベントを処理します

        支払い失敗時にLINE通知を送信します。
        Stripe は自動で再試行しますが、
        最終的に失敗した場合は subscription.deleted イベントが発火します。

        Args:
            event: イベントデータ

        Returns:
            処理が成功すればTrue
        """
        invoice = event.get("data", {}).get("object", {})
        subscription_id = self._invoice_subscription_id(invoice)
        customer_id = invoice.get("customer")
        attempt_count = invoice.get("attempt_count", 0)

        if not customer_id:
            logger.warning("Payment failed event missing customer")
            return False
        user = await self._user_repository().find_by_stripe_customer_id(customer_id)
        if not user:
            logger.warning("User not found for failed invoice customer")
            return False

        last_payment_at = user.get("last_payment_at")
        event_created = event.get("created")
        if (
            isinstance(last_payment_at, (int, float))
            and isinstance(event_created, (int, float))
            and event_created <= last_payment_at
        ):
            logger.info("Ignore late payment failure after successful payment")
            return True

        if self._is_stale_subscription(user, subscription_id):
            logger.info("Ignore failed invoice for an old subscription")
            return True

        subscription = (
            await self.client.retrieve_subscription(subscription_id)
            if subscription_id
            else None
        )
        status_updates = (
            self._subscription_updates(subscription, plan=None)
            if subscription
            else {"subscription_status": "past_due"}
        )

        await self._user_repository().update_subscription_data(
            user["id"],
            {
                **status_updates,
                "last_invoice_id": invoice.get("id"),
                "last_invoice_status": "payment_failed",
                "payment_failed_at": event.get("created"),
            },
        )
        await self._line_service().send_subscription_notification(
            user["line_user_id"],
            f"❌ お支払いに失敗しました（{attempt_count}回目）。\n\n"
            "お支払い方法を確認してください。\n"
            "支払いが完了するまでサービスが制限される可能性があります。",
        )
        return True

    async def _handle_checkout_completed(
        self,
        event: Dict[str, Any],
    ) -> bool:
        """Checkout完了イベントで本人・契約を照合してFirestoreへ反映する。"""
        session = event.get("data", {}).get("object", {})
        customer_id = session.get("customer")
        subscription_id = session.get("subscription")
        metadata = session.get("metadata") or {}
        claimed_user_id = metadata.get("user_id")

        if not customer_id:
            logger.warning("Checkout completed event missing customer")
            return False
        user = await self._user_repository().find_by_stripe_customer_id(customer_id)
        if not user:
            logger.warning("User not found for completed checkout customer")
            return False
        if claimed_user_id and claimed_user_id != user.get("id"):
            logger.warning("Checkout metadata user does not own Stripe customer")
            return False

        if not subscription_id:
            logger.info("Checkout completed without subscription")
            return True

        subscription = await self.client.retrieve_subscription(subscription_id)
        if not self._should_accept_subscription(user, subscription):
            logger.info("Ignore completed checkout for an old subscription")
            return True
        try:
            plan = self._plan_from_subscription(subscription)
        except ValueError:
            logger.warning(
                "Ignore completed checkout with an unknown price: price_id=%s",
                self._subscription_price_id(subscription),
            )
            return True
        if plan is None:
            logger.warning("Completed checkout subscription has no price")
            return False

        await self._user_repository().update_subscription_data(
            user["id"],
            self._subscription_updates(subscription, plan=plan),
        )
        return True

    async def _handle_subscription_created(
        self,
        event: Dict[str, Any],
    ) -> bool:
        """
        サブスクリプション作成イベントを処理します

        Firestore連携によりプラン更新とLINE通知を行います。

        Args:
            event: イベントデータ

        Returns:
            処理が成功すればTrue
        """
        subscription = event.get("data", {}).get("object", {})
        customer_id = subscription.get("customer")
        subscription_id = subscription.get("id")

        if not customer_id or not subscription_id:
            return False
        user = await self._user_repository().find_by_stripe_customer_id(customer_id)
        if not user:
            logger.warning("User not found for created subscription customer")
            return False

        subscription = await self.client.retrieve_subscription(subscription_id)
        if not self._should_accept_subscription(user, subscription):
            logger.info("Ignore created event for an old subscription")
            return True

        try:
            plan = self._plan_from_subscription(subscription)
        except ValueError:
            logger.warning(
                "Ignore created subscription with an unknown price: price_id=%s",
                self._subscription_price_id(subscription),
            )
            return True
        if plan is None:
            return False
        await self._user_repository().update_subscription_data(
            user["id"],
            self._subscription_updates(subscription, plan=plan),
        )
        if subscription.get("status") in ACTIVE_STRIPE_SUBSCRIPTION_STATUSES:
            await self._line_service().send_subscription_notification(
                user["line_user_id"],
                "🎉 有料プランへのご登録が完了しました！\n\n"
                f"プラン: {plan.upper()}",
            )
        return True

    async def _handle_subscription_updated(
        self,
        event: Dict[str, Any],
    ) -> bool:
        """
        サブスクリプション更新イベントを処理します

        Args:
            event: イベントデータ

        Returns:
            処理が成功すればTrue
        """
        subscription = event.get("data", {}).get("object", {})
        customer_id = subscription.get("customer")
        if not customer_id or not subscription.get("id"):
            return False
        user = await self._user_repository().find_by_stripe_customer_id(customer_id)
        if not user:
            logger.warning("User not found for updated subscription customer")
            return False

        subscription = await self.client.retrieve_subscription(subscription["id"])
        if not self._should_accept_subscription(user, subscription):
            logger.info("Ignore update for an old subscription")
            return True

        try:
            plan = self._plan_from_subscription(subscription)
        except ValueError:
            logger.warning(
                "Ignore updated subscription with an unknown price: price_id=%s",
                self._subscription_price_id(subscription),
            )
            return True
        await self._user_repository().update_subscription_data(
            user["id"],
            self._subscription_updates(subscription, plan=plan),
        )
        return True

    async def _handle_subscription_deleted(
        self,
        event: Dict[str, Any],
    ) -> bool:
        """
        サブスクリプション削除イベントを処理します

        解約時の処理としてfreeプラン戻しとLINE通知を行います。

        Args:
            event: イベントデータ

        Returns:
            処理が成功すればTrue
        """
        subscription = event.get("data", {}).get("object", {})
        customer_id = subscription.get("customer")
        subscription_id = subscription.get("id")

        if not customer_id or not subscription_id:
            return False
        user = await self._user_repository().find_by_stripe_customer_id(customer_id)
        if not user:
            logger.warning("User not found for deleted subscription customer")
            return False

        subscription = await self.client.retrieve_subscription(subscription_id)
        if not self._should_accept_subscription(user, subscription):
            logger.info("Ignore deletion of an old subscription")
            return True

        await self._user_repository().update_subscription_data(
            user["id"],
            self._subscription_updates(subscription, plan="free"),
        )
        await self._line_service().send_subscription_notification(
            user["line_user_id"],
            "📱 有料プランのサブスクリプションが終了しました。\n\n"
            "フリープラン（1日3回）として継続利用可能です。",
        )
        return True

    @staticmethod
    def _subscription_price_id(subscription: Dict[str, Any]) -> Optional[str]:
        """SubscriptionオブジェクトからPrice IDを安全に取得する。"""
        items = subscription.get("items", {}).get("data", [])
        if not items:
            return None
        return items[0].get("price", {}).get("id")

    @staticmethod
    def _subscription_periods(
        subscription: Dict[str, Any],
    ) -> tuple[Optional[int], Optional[int]]:
        """Subscription期間を新旧Stripeイベント形式から取得する。"""
        items = subscription.get("items", {}).get("data", [])
        first_item = items[0] if items else {}
        return (
            subscription.get("current_period_start")
            or first_item.get("current_period_start"),
            subscription.get("current_period_end")
            or first_item.get("current_period_end"),
        )

    @staticmethod
    def _invoice_subscription_id(invoice: Dict[str, Any]) -> Optional[str]:
        """InvoiceのSubscription IDを新旧Stripeイベント形式から取得する。"""
        subscription_id = invoice.get("subscription")
        if subscription_id:
            return subscription_id
        parent = invoice.get("parent") or {}
        subscription_details = parent.get("subscription_details") or {}
        return subscription_details.get("subscription")

    @staticmethod
    def _subscription_updates(
        subscription: Dict[str, Any],
        plan: Optional[str],
    ) -> Dict[str, Any]:
        """Firestoreへ保存するSubscription状態を組み立てる。"""
        updates = {
            "subscription_status": subscription.get("status", "active"),
            "stripe_subscription_id": subscription.get("id"),
            "stripe_subscription_created_at": subscription.get("created"),
            "current_period_start": StripeService._subscription_periods(subscription)[0],
            "current_period_end": StripeService._subscription_periods(subscription)[1],
            "cancel_at_period_end": bool(
                subscription.get("cancel_at_period_end", False)
            ),
        }
        if plan:
            updates["subscription_plan"] = plan
        return updates

    async def health_check(self) -> Dict[str, Any]:
        """
        Stripeサービスのヘルスチェックを行います

        Returns:
            ヘルスチェック結果
        """
        try:
            # 簡易なヘルスチェック
            # 実際にはStripe APIの可用性をチェック
            prices = await self.list_prices()

            return {
                "status": "healthy",
                "service": "stripe",
                "stripe_available": True,
                "prices_count": len(prices),
            }

        except Exception as e:
            logger.error("Stripe health check failed: error_type=%s", type(e).__name__)
            return {
                "status": "unhealthy",
                "service": "stripe",
                "stripe_available": False,
                "error": "Stripe service unavailable",
            }

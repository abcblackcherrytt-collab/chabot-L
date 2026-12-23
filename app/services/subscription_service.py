"""
サブスクリプションサービス

Stripe Checkoutセッション作成とサブスクリプション管理の業務ロジックを提供します。
"""

import logging
import uuid
from typing import Any, Dict, Optional

from app.clients.stripe import StripeClient, StripeError
from app.core.config import settings
from app.core.pricing import (
    ACTIVE_STRIPE_SUBSCRIPTION_STATUSES,
    TERMINAL_STRIPE_SUBSCRIPTION_STATUSES,
    get_checkout_urls,
    get_plan_config,
    get_plan_from_price_id,
)
from app.repositories.firestore_user_repository import FirestoreUserRepository
from app.repositories.firestore_checkout_session_repository import (
    FirestoreCheckoutSessionRepository,
)

logger = logging.getLogger(__name__)


def _checkout_session_matches_plan(
    session: Dict[str, Any],
    *,
    plan: str,
    price_id: str,
) -> bool:
    """Open Checkoutセッションが指定プランと一致するかを判定する。"""
    metadata_plan = (session.get("metadata") or {}).get("plan")
    if metadata_plan:
        return metadata_plan == plan

    line_items = session.get("line_items") or {}
    items = line_items.get("data") or []
    if items:
        item_price_id = (items[0].get("price") or {}).get("id")
        return item_price_id == price_id
    return False


class ExistingSubscriptionError(RuntimeError):
    """管理対象のStripe契約がすでにあるため新規Checkoutを拒否する。"""


class CheckoutInProgressError(RuntimeError):
    """同時申し込みまたは決済前セッションがすでに存在する場合。"""


def _subscription_price_id(subscription: Dict[str, Any]) -> Optional[str]:
    """SubscriptionオブジェクトからPrice IDを取り出す。"""
    items = subscription.get("items", {}).get("data", [])
    if not items:
        return None
    return items[0].get("price", {}).get("id")


def _subscription_period_end(subscription: Dict[str, Any]) -> Optional[int]:
    """新旧Stripe形式から現在の請求期間終了日を取り出す。"""
    items = subscription.get("items", {}).get("data", [])
    first_item = items[0] if items else {}
    return subscription.get("current_period_end") or first_item.get(
        "current_period_end"
    )


class SubscriptionService:
    """
    サブスクリプションサービス

    Stripe CheckoutとFirestoreの連携を管理します。
    """

    def __init__(
        self,
        stripe_client: Optional[StripeClient] = None,
    ):
        """
        サブスクリプションサービスを初期化

        Args:
            stripe_client: Stripeクライアント（オプション）
        """
        self.stripe_client = stripe_client or StripeClient()
        self.user_repo = FirestoreUserRepository()
        self.checkout_repo = FirestoreCheckoutSessionRepository()
        logger.info("Subscription service initialized")

    async def create_checkout_session(
        self,
        user_id: str,
        plan: str,
    ) -> str:
        """
        Stripe Checkoutセッションを作成

        Args:
            user_id: ユーザーID
            plan: プラン名（basic, pro）

        Returns:
            Checkout URL

        Raises:
            ValueError: 不正なプラン名の場合
            StripeError: Checkout作成エラーの場合
        """
        try:
            # プラン設定を取得
            plan_config = get_plan_config(plan)
            price_id = plan_config["price_id"]

            if not price_id:
                raise ValueError(f"Price ID not configured for plan: {plan}")

            # ユーザー情報を取得
            user = await self.user_repo.find_by_id(user_id)
            if not user:
                raise ValueError(f"User not found: {user_id}")

            if user.get("stripe_customer_id"):
                subscriptions = await self.stripe_client.list_subscriptions(
                    customer_id=user["stripe_customer_id"]
                )
                current_subscriptions = [
                    subscription
                    for subscription in subscriptions.get("data", [])
                    if subscription.get("status")
                    not in TERMINAL_STRIPE_SUBSCRIPTION_STATUSES
                ]
                if current_subscriptions:
                    logger.info(
                        "Rejected duplicate checkout: subscription_status=%s",
                        current_subscriptions[0].get("status"),
                    )
                    raise ExistingSubscriptionError(
                        "Use Stripe Customer Portal to manage the current subscription"
                    )

                checkout_sessions = await self.stripe_client.list_checkout_sessions(
                    customer_id=user["stripe_customer_id"], status="open"
                )
                open_checkout_sessions = [
                    session
                    for session in checkout_sessions.get("data", [])
                    if session.get("url")
                ]
                matching_checkout_sessions = [
                    session
                    for session in open_checkout_sessions
                    if _checkout_session_matches_plan(
                        session,
                        plan=plan,
                        price_id=price_id,
                    )
                ]
                if matching_checkout_sessions:
                    logger.info("Reusing an open Stripe Checkout session")
                    return matching_checkout_sessions[0]["url"]

                for session in open_checkout_sessions:
                    await self.stripe_client.expire_checkout_session(
                        session["id"]
                    )
                    await self.checkout_repo.invalidate(
                        user_id,
                        session["id"],
                    )

            logger.info("Creating checkout session: plan=%s", plan)

            checkout_claim = await self.checkout_repo.claim(user_id)
            if not checkout_claim.get("claimed"):
                existing_url = checkout_claim.get("checkout_url")
                if existing_url:
                    existing_session_id = checkout_claim.get("checkout_session_id")
                    if existing_session_id:
                        cached_session = await self.stripe_client.get_checkout_session(
                            existing_session_id
                        )
                        if (
                            cached_session.get("status") == "open"
                            and _checkout_session_matches_plan(
                                cached_session,
                                plan=plan,
                                price_id=price_id,
                            )
                        ):
                            logger.info("Reusing a recorded open Checkout session")
                            return existing_url

                        if cached_session.get("status") == "open":
                            await self.stripe_client.expire_checkout_session(
                                existing_session_id
                            )
                        await self.checkout_repo.invalidate(
                            user_id,
                            existing_session_id,
                        )

                    existing_claim_id = checkout_claim.get("claim_id")
                    if existing_claim_id:
                        await self.checkout_repo.release(
                            user_id,
                            existing_claim_id,
                        )

                    checkout_claim = await self.checkout_repo.claim(user_id)
                    if not checkout_claim.get("claimed"):
                        replacement_url = checkout_claim.get("checkout_url")
                        replacement_session_id = checkout_claim.get(
                            "checkout_session_id"
                        )
                        if replacement_url and replacement_session_id:
                            replacement_session = (
                                await self.stripe_client.get_checkout_session(
                                    replacement_session_id
                                )
                            )
                            if (
                                replacement_session.get("status") == "open"
                                and _checkout_session_matches_plan(
                                    replacement_session,
                                    plan=plan,
                                    price_id=price_id,
                                )
                            ):
                                return replacement_url
                        raise CheckoutInProgressError(
                            "Checkout session is already being prepared"
                        )
                else:
                    if user.get("stripe_customer_id"):
                        checkout_sessions = (
                            await self.stripe_client.list_checkout_sessions(
                                customer_id=user["stripe_customer_id"], status="open"
                            )
                        )
                        open_sessions = [
                            session
                            for session in checkout_sessions.get("data", [])
                            if session.get("url")
                        ]
                        matching_sessions = [
                            session
                            for session in open_sessions
                            if _checkout_session_matches_plan(
                                session,
                                plan=plan,
                                price_id=price_id,
                            )
                        ]
                        if matching_sessions:
                            return matching_sessions[0]["url"]
                    raise CheckoutInProgressError(
                        "Checkout session is already being prepared"
                    )

            claim_id = checkout_claim["claim_id"]
            try:
                # Stripe顧客IDの取得または作成
                stripe_customer_id = await self._get_or_create_stripe_customer(
                    user,
                    idempotency_key=f"chabot-customer:{user_id}:{claim_id}",
                )

                # FirestoreにStripe顧客IDを紐付け（まだの場合）
                if not user.get("stripe_customer_id"):
                    await self.user_repo.update_stripe_customer_id(
                        user_id, stripe_customer_id
                    )
                    logger.info("Linked Stripe customer to user")

                checkout_urls = get_checkout_urls()
                idempotency_key = f"chabot-checkout:{user_id}:{claim_id}"

                # Stripe Checkoutセッション作成
                checkout_session = await self.stripe_client.create_checkout_session(
                    customer_id=stripe_customer_id,
                    price_id=price_id,
                    success_url=checkout_urls["success_url"],
                    cancel_url=checkout_urls["cancel_url"],
                    metadata={
                        "user_id": user_id,
                        "plan": plan,
                    },
                    idempotency_key=idempotency_key,
                )
                await self.checkout_repo.record(
                    user_id,
                    claim_id=claim_id,
                    checkout_session_id=checkout_session.get("id", ""),
                    checkout_url=checkout_session.get("url", ""),
                )
            except Exception:
                await self.checkout_repo.release(user_id, claim_id)
                raise

            checkout_url = checkout_session.get("url")
            logger.info("Created Stripe checkout session")

            return checkout_url

        except ValueError as e:
            logger.error("Subscription validation failed: %s", type(e).__name__)
            raise
        except StripeError as e:
            logger.error("Stripe operation failed: %s", type(e).__name__)
            raise
        except CheckoutInProgressError as e:
            logger.info("Checkout already in progress: %s", type(e).__name__)
            raise
        except Exception as e:
            logger.error("Unexpected subscription error: %s", type(e).__name__)
            raise

    async def _get_or_create_stripe_customer(
        self,
        user: Dict[str, Any],
        *,
        idempotency_key: str,
    ) -> str:
        """
        Stripe顧客を取得または作成

        Args:
            user: ユーザーデータ辞書

        Returns:
            Stripe顧客ID
        """
        try:
            # 既存のStripe顧客IDを確認
            existing_customer_id = user.get("stripe_customer_id")
            if existing_customer_id:
                logger.info("Using existing Stripe customer")
                return existing_customer_id

            # 新規Stripe顧客作成
            customer = await self.stripe_client.create_customer(
                email=user.get("email"),
                name=user.get("display_name"),
                metadata={
                    "user_id": user.get("id"),
                },
                idempotency_key=idempotency_key,
            )

            customer_id = customer.get("id")
            logger.info("Created new Stripe customer")

            return customer_id

        except StripeError as e:
            logger.error(
                "Failed to create Stripe customer: error_type=%s",
                type(e).__name__,
            )
            raise

    async def create_portal_session(self, user_id: str) -> str:
        """既存契約ユーザー用のCustomer Portal URLを作成する。"""
        user = await self.user_repo.find_by_id(user_id)
        if not user:
            raise ValueError(f"User not found: {user_id}")

        customer_id = user.get("stripe_customer_id")
        if not customer_id:
            raise ValueError("No Stripe customer")

        subscriptions = await self.stripe_client.list_subscriptions(
            customer_id=customer_id
        )
        current_subscriptions = [
            subscription
            for subscription in subscriptions.get("data", [])
            if subscription.get("status")
            not in TERMINAL_STRIPE_SUBSCRIPTION_STATUSES
        ]
        if not current_subscriptions:
            raise ValueError("No current Stripe subscription")

        portal_urls = get_checkout_urls()
        session = await self.stripe_client.create_portal_session(
            customer_id=customer_id,
            return_url=portal_urls["portal_return_url"],
        )
        portal_url = session.get("url")
        if not portal_url:
            raise StripeError("Customer Portal URL is missing")
        return portal_url

    async def handle_checkout_success(
        self,
        session_id: str,
    ) -> Dict[str, Any]:
        """
        Checkout成功後の処理

        Args:
            session_id: CheckoutセッションID

        Returns:
            処理結果
        """
        try:
            # セッション情報を取得
            session = await self.stripe_client.get_checkout_session(session_id)

            customer_id = session.get("customer")
            subscription_id = session.get("subscription")
            metadata = session.get("metadata", {})

            logger.info("Processing successful Stripe Checkout return")

            # ユーザー情報を確認
            user = await self.user_repo.find_by_stripe_customer_id(customer_id)
            if not user:
                logger.warning("User not found for Stripe customer")
                return {"status": "user_not_found", "session_id": session_id}

            # サブスクリプション情報を取得
            if subscription_id:
                subscription = await self.stripe_client.retrieve_subscription(
                    subscription_id
                )

                # 価格IDからプランを特定
                price_id = _subscription_price_id(subscription)

                try:
                    plan = get_plan_from_price_id(price_id)
                    subscription_status = subscription.get("status")
                    effective_plan = (
                        plan
                        if subscription_status in ACTIVE_STRIPE_SUBSCRIPTION_STATUSES
                        else "free"
                    )

                    # Firestoreでプラン更新（webhookでも更新されるが念のため）
                    await self.user_repo.update_subscription_data(
                        user["id"],
                        {
                            "subscription_plan": effective_plan,
                            "subscription_status": subscription_status or "active",
                            "stripe_subscription_id": subscription_id,
                            "stripe_subscription_created_at": subscription.get("created"),
                            "current_period_start": subscription.get(
                                "current_period_start"
                            )
                            or (
                                subscription.get("items", {}).get("data", [{}])[0].get(
                                    "current_period_start"
                                )
                            ),
                            "current_period_end": _subscription_period_end(
                                subscription
                            ),
                            "cancel_at_period_end": bool(
                                subscription.get("cancel_at_period_end", False)
                            ),
                        },
                    )

                    logger.info(
                        "Updated user plan after checkout: plan=%s status=%s",
                        effective_plan,
                        subscription_status,
                    )

                    return {
                        "status": "success",
                        "plan": effective_plan,
                        "user_id": user["id"],
                        "subscription_id": subscription_id,
                    }

                except ValueError:
                    logger.error("Invalid Stripe price ID after checkout")
                    return {
                        "status": "invalid_price",
                        "session_id": session_id,
                    }

            return {
                "status": "success",
                "session_id": session_id,
                "customer_id": customer_id,
            }

        except StripeError as e:
            logger.error(
                "Stripe error handling checkout success: error_type=%s",
                type(e).__name__,
            )
            return {"status": "error", "error": "Stripe operation failed"}
        except Exception as e:
            logger.error(
                "Unexpected error handling checkout success: error_type=%s",
                type(e).__name__,
            )
            return {"status": "error", "error": "Checkout processing failed"}

    async def get_user_subscription_status(
        self,
        user_id: str,
    ) -> Dict[str, Any]:
        """
        ユーザーのサブスクリプション状態を取得

        Args:
            user_id: ユーザーID

        Returns:
            サブスクリプション状態情報
        """
        try:
            # ユーザー情報を取得
            user = await self.user_repo.find_by_id(user_id)
            if not user:
                return {"status": "user_not_found"}

            # Stripe顧客IDを取得
            stripe_customer_id = user.get("stripe_customer_id")
            if not stripe_customer_id:
                return {
                    "status": "no_subscription",
                    "plan": user.get("subscription_plan", "free"),
                }

            # Stripeサブスクリプションを取得
            subscriptions = await self.stripe_client.list_subscriptions(
                customer_id=stripe_customer_id
            )

            # 終了済みを除外し、有効な契約から最新のものを扱う
            current_subscriptions = [
                sub
                for sub in subscriptions.get("data", [])
                if sub.get("status") not in TERMINAL_STRIPE_SUBSCRIPTION_STATUSES
            ]

            if not current_subscriptions:
                return {
                    "status": "no_active_subscription",
                    "plan": user.get("subscription_plan", "free"),
                }

            subscription = max(
                current_subscriptions,
                key=lambda sub: sub.get("created") or 0,
            )

            # 価格IDからプランを特定
            price_id = _subscription_price_id(subscription)

            try:
                plan = get_plan_from_price_id(price_id)
                plan_config = get_plan_config(plan)
                subscription_status = subscription.get("status")

                return {
                    "status": (
                        "active"
                        if subscription_status
                        in ACTIVE_STRIPE_SUBSCRIPTION_STATUSES
                        else subscription_status
                    ),
                    "plan": plan,
                    "subscription_id": subscription.get("id"),
                    "current_period_end": _subscription_period_end(subscription),
                    "cancel_at_period_end": subscription.get("cancel_at_period_end"),
                    "monthly_limit": plan_config.get("monthly_limit"),
                }

            except ValueError:
                return {
                    "status": "invalid_price",
                    "plan": user.get("subscription_plan", "free"),
                }

        except Exception as e:
            logger.error(
                "Error getting subscription status: error_type=%s",
                type(e).__name__,
            )
            return {"status": "error", "error": "Subscription status unavailable"}

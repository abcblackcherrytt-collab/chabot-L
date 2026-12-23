"""サブスクリプション重複契約防止とPortal導線のテスト。"""

from unittest.mock import AsyncMock, MagicMock

import pytest
import asyncio

from app.services import subscription_service as subscription_module
from app.services.subscription_service import (
    CheckoutInProgressError,
    ExistingSubscriptionError,
    SubscriptionService,
)


@pytest.fixture(autouse=True)
def checkout_repository(monkeypatch) -> MagicMock:
    """CheckoutロックのFirestore依存をモックする。"""
    repository = MagicMock()
    repository.claim = AsyncMock(
        return_value={"claimed": True, "claim_id": "claim-1"}
    )
    repository.record = AsyncMock()
    repository.release = AsyncMock()
    monkeypatch.setattr(
        subscription_module,
        "FirestoreCheckoutSessionRepository",
        lambda: repository,
    )
    return repository


@pytest.mark.asyncio
async def test_checkout_rejects_existing_stripe_subscription(monkeypatch) -> None:
    """既存契約者は新規Checkoutを作らずPortal管理へ誘導すること。"""
    repository = MagicMock()
    repository.find_by_id = AsyncMock(
        return_value={
            "id": "user-1",
            "stripe_customer_id": "cus_existing",
            "subscription_plan": "basic",
            "subscription_status": "active",
        }
    )
    repository.update_stripe_customer_id = AsyncMock()
    monkeypatch.setattr(
        subscription_module, "FirestoreUserRepository", lambda: repository
    )
    client = MagicMock()
    client.list_checkout_sessions = AsyncMock(return_value={"data": []})
    client.list_subscriptions = AsyncMock(
        return_value={"data": [{"id": "sub_existing", "status": "active"}]}
    )
    client.create_checkout_session = AsyncMock()
    monkeypatch.setattr(
        subscription_module, "get_plan_config", lambda plan: {"price_id": "price_1"}
    )

    with pytest.raises(ExistingSubscriptionError):
        await SubscriptionService(stripe_client=client).create_checkout_session(
            user_id="user-1", plan="pro"
        )

    client.create_checkout_session.assert_not_awaited()


@pytest.mark.asyncio
async def test_checkout_allows_new_session_after_incomplete_expired(
    monkeypatch,
    checkout_repository,
) -> None:
    """初回決済が期限切れ終了した契約は再申し込みを妨げないこと。"""
    repository = MagicMock()
    repository.find_by_id = AsyncMock(
        return_value={"id": "user-1", "stripe_customer_id": "cus_existing"}
    )
    monkeypatch.setattr(
        subscription_module, "FirestoreUserRepository", lambda: repository
    )
    client = MagicMock()
    client.list_subscriptions = AsyncMock(
        return_value={"data": [{"id": "sub_expired", "status": "incomplete_expired"}]}
    )
    client.list_checkout_sessions = AsyncMock(return_value={"data": []})
    client.create_checkout_session = AsyncMock(
        return_value={"id": "cs_new", "url": "https://checkout.stripe.com/new"}
    )
    checkout_repository.claim = AsyncMock(
        return_value={"claimed": True, "claim_id": "claim-new"}
    )
    monkeypatch.setattr(
        subscription_module, "get_plan_config", lambda plan: {"price_id": "price_1"}
    )

    result = await SubscriptionService(stripe_client=client).create_checkout_session(
        user_id="user-1", plan="basic"
    )

    assert result == "https://checkout.stripe.com/new"
    client.create_checkout_session.assert_awaited_once()


@pytest.mark.asyncio
async def test_new_customer_uses_claim_scoped_idempotency_key(
    monkeypatch,
) -> None:
    """同時申し込みでもクレーム単位のStripe冪等キーで顧客作成をまとめること。"""
    repository = MagicMock()
    repository.find_by_id = AsyncMock(return_value={"id": "user-1"})
    repository.update_stripe_customer_id = AsyncMock()
    monkeypatch.setattr(
        subscription_module, "FirestoreUserRepository", lambda: repository
    )
    client = MagicMock()
    client.list_checkout_sessions = AsyncMock(return_value={"data": []})
    client.list_subscriptions = AsyncMock(return_value={"data": []})
    client.create_customer = AsyncMock(return_value={"id": "cus_new"})
    client.create_checkout_session = AsyncMock(return_value={"url": "https://checkout.stripe.com/test"})
    monkeypatch.setattr(
        subscription_module, "get_plan_config", lambda plan: {"price_id": "price_1"}
    )

    await SubscriptionService(stripe_client=client).create_checkout_session(
        user_id="user-1", plan="basic"
    )

    client.create_customer.assert_awaited_once_with(
        email=None,
        name=None,
        metadata={"user_id": "user-1"},
        idempotency_key="chabot-customer:user-1:claim-1",
    )
    client.create_checkout_session.assert_awaited_once_with(
        customer_id="cus_new",
        price_id="price_1",
        success_url="https://your-app.com/subscription/success",
        cancel_url="https://your-app.com/subscription/cancel",
        metadata={"user_id": "user-1", "plan": "basic"},
        idempotency_key="chabot-checkout:user-1:claim-1",
    )


@pytest.mark.asyncio
async def test_open_checkout_session_is_reused(monkeypatch) -> None:
    """決済前の重複申し込みで既存Openセッションを使い回すこと。"""
    repository = MagicMock()
    repository.find_by_id = AsyncMock(
        return_value={"id": "user-1", "stripe_customer_id": "cus_existing"}
    )
    monkeypatch.setattr(
        subscription_module, "FirestoreUserRepository", lambda: repository
    )
    client = MagicMock()
    client.list_checkout_sessions = AsyncMock(
        return_value={
            "data": [
                {
                    "id": "cs_existing",
                    "status": "open",
                    "url": "https://checkout.stripe.com/existing",
                    "metadata": {"plan": "pro"},
                }
            ]
        }
    )
    client.list_subscriptions = AsyncMock(return_value={"data": []})
    client.create_checkout_session = AsyncMock()
    monkeypatch.setattr(
        subscription_module, "get_plan_config", lambda plan: {"price_id": "price_1"}
    )

    result = await SubscriptionService(stripe_client=client).create_checkout_session(
        user_id="user-1", plan="pro"
    )

    assert result == "https://checkout.stripe.com/existing"
    client.create_checkout_session.assert_not_awaited()


@pytest.mark.asyncio
async def test_open_checkout_session_for_another_plan_is_replaced(
    monkeypatch,
    checkout_repository,
) -> None:
    """途中でプランを選び直した場合は旧Checkoutを失効して作り直すこと。"""
    repository = MagicMock()
    repository.find_by_id = AsyncMock(
        return_value={"id": "user-1", "stripe_customer_id": "cus_existing"}
    )
    monkeypatch.setattr(
        subscription_module, "FirestoreUserRepository", lambda: repository
    )
    client = MagicMock()
    client.list_subscriptions = AsyncMock(return_value={"data": []})
    client.list_checkout_sessions = AsyncMock(
        return_value={
            "data": [
                {
                    "id": "cs_basic",
                    "status": "open",
                    "url": "https://checkout.stripe.com/basic",
                    "metadata": {"plan": "basic"},
                }
            ]
        }
    )
    client.expire_checkout_session = AsyncMock(
        return_value={"id": "cs_basic", "status": "expired"}
    )
    client.create_checkout_session = AsyncMock(
        return_value={
            "id": "cs_pro",
            "url": "https://checkout.stripe.com/pro",
        }
    )
    checkout_repository.claim = AsyncMock(
        return_value={"claimed": True, "claim_id": "claim-pro"}
    )
    checkout_repository.invalidate = AsyncMock()
    monkeypatch.setattr(
        subscription_module,
        "get_plan_config",
        lambda plan: {"price_id": f"price_{plan}"},
    )

    result = await SubscriptionService(stripe_client=client).create_checkout_session(
        user_id="user-1", plan="pro"
    )

    assert result == "https://checkout.stripe.com/pro"
    client.expire_checkout_session.assert_awaited_once_with("cs_basic")
    checkout_repository.invalidate.assert_awaited_once_with("user-1", "cs_basic")
    client.create_checkout_session.assert_awaited_once_with(
        customer_id="cus_existing",
        price_id="price_pro",
        success_url="https://your-app.com/subscription/success",
        cancel_url="https://your-app.com/subscription/cancel",
        metadata={"user_id": "user-1", "plan": "pro"},
        idempotency_key="chabot-checkout:user-1:claim-pro",
    )


@pytest.mark.asyncio
async def test_concurrent_checkout_is_prevented_by_claim(
    monkeypatch,
    checkout_repository,
) -> None:
    """同時申し込みはFirestoreクレームで1件だけStripeへ渡すこと。"""
    repository = MagicMock()
    repository.find_by_id = AsyncMock(return_value={"id": "user-1"})
    repository.update_stripe_customer_id = AsyncMock()
    monkeypatch.setattr(
        subscription_module, "FirestoreUserRepository", lambda: repository
    )
    client = MagicMock()
    client.list_subscriptions = AsyncMock(return_value={"data": []})
    client.create_customer = AsyncMock(return_value={"id": "cus_new"})
    client.create_checkout_session = AsyncMock(
        return_value={
            "id": "cs_1",
            "url": "https://checkout.stripe.com/1",
        }
    )
    checkout_repository.claim = AsyncMock(
        side_effect=[
            {"claimed": True, "claim_id": "claim-1"},
            {"claimed": False, "checkout_url": None},
        ]
    )
    monkeypatch.setattr(
        subscription_module, "get_plan_config", lambda plan: {"price_id": "price_1"}
    )

    results = await asyncio.gather(
        SubscriptionService(stripe_client=client).create_checkout_session(
            user_id="user-1", plan="basic"
        ),
        SubscriptionService(stripe_client=client).create_checkout_session(
            user_id="user-1", plan="basic"
        ),
        return_exceptions=True,
    )

    successful = [result for result in results if isinstance(result, str)]
    errors = [result for result in results if isinstance(result, Exception)]
    assert successful == ["https://checkout.stripe.com/1"]
    assert len(errors) == 1
    assert isinstance(errors[0], CheckoutInProgressError)
    client.create_checkout_session.assert_awaited_once()
    assert (
        client.create_checkout_session.await_args.kwargs["idempotency_key"]
        == "chabot-checkout:user-1:claim-1"
    )
    checkout_repository.record.assert_awaited_once()


@pytest.mark.asyncio
async def test_recorded_checkout_url_is_revalidated_before_reuse(
    monkeypatch,
    checkout_repository,
) -> None:
    """キャッシュ済みCheckout URLはOpenかつ同一プランのときだけ使うこと。"""
    repository = MagicMock()
    repository.find_by_id = AsyncMock(
        return_value={"id": "user-1", "stripe_customer_id": "cus_existing"}
    )
    monkeypatch.setattr(
        subscription_module, "FirestoreUserRepository", lambda: repository
    )
    client = MagicMock()
    client.list_subscriptions = AsyncMock(return_value={"data": []})
    client.list_checkout_sessions = AsyncMock(return_value={"data": []})
    client.get_checkout_session = AsyncMock(
        return_value={
            "id": "cs_old",
            "status": "expired",
            "metadata": {"plan": "basic"},
        }
    )
    client.create_checkout_session = AsyncMock(
        return_value={"id": "cs_pro", "url": "https://checkout.stripe.com/pro"}
    )
    checkout_repository.claim = AsyncMock(
        side_effect=[
            {
                "claimed": False,
                "claim_id": "claim-old",
                "checkout_session_id": "cs_old",
                "checkout_url": "https://checkout.stripe.com/old",
            },
            {"claimed": True, "claim_id": "claim-pro"},
        ]
    )
    checkout_repository.invalidate = AsyncMock()
    monkeypatch.setattr(
        subscription_module, "get_plan_config", lambda plan: {"price_id": "price_pro"}
    )

    result = await SubscriptionService(stripe_client=client).create_checkout_session(
        user_id="user-1", plan="pro"
    )

    assert result == "https://checkout.stripe.com/pro"
    client.get_checkout_session.assert_awaited_once_with("cs_old")
    checkout_repository.invalidate.assert_awaited_once_with("user-1", "cs_old")
    checkout_repository.release.assert_awaited_once_with("user-1", "claim-old")
    client.create_checkout_session.assert_awaited_once()


@pytest.mark.asyncio
async def test_portal_session_uses_customer_and_return_url(monkeypatch) -> None:
    """既存契約ユーザーに本人用Customer Portal URLを発行すること。"""
    repository = MagicMock()
    repository.find_by_id = AsyncMock(
        return_value={"id": "user-1", "stripe_customer_id": "cus_existing"}
    )
    monkeypatch.setattr(
        subscription_module, "FirestoreUserRepository", lambda: repository
    )
    client = MagicMock()
    client.list_subscriptions = AsyncMock(
        return_value={"data": [{"id": "sub_existing", "status": "active"}]}
    )
    client.create_portal_session = AsyncMock(
        return_value={"url": "https://billing.stripe.com/test"}
    )

    result = await SubscriptionService(stripe_client=client).create_portal_session(
        user_id="user-1"
    )

    assert result == "https://billing.stripe.com/test"
    client.create_portal_session.assert_awaited_once_with(
        customer_id="cus_existing",
        return_url="https://your-app.com/api/v1/subscription/portal-return",
    )


@pytest.mark.asyncio
async def test_status_reports_unpaid_contract_without_downgrade_error(
    monkeypatch,
) -> None:
    """未払い契約を契約管理可能な状態として表示すること。"""
    repository = MagicMock()
    repository.find_by_id = AsyncMock(
        return_value={
            "id": "user-1",
            "stripe_customer_id": "cus_existing",
            "subscription_plan": "basic",
        }
    )
    monkeypatch.setattr(
        subscription_module, "FirestoreUserRepository", lambda: repository
    )
    client = MagicMock()
    client.list_subscriptions = AsyncMock(
        return_value={
            "data": [
                {
                    "id": "sub_unpaid",
                    "created": 200,
                    "status": "past_due",
                    "cancel_at_period_end": False,
                    "items": {
                        "data": [
                            {
                                "price": {"id": "price_basic"},
                                "current_period_start": 100,
                                "current_period_end": 200,
                            }
                        ]
                    },
                }
            ]
        }
    )
    monkeypatch.setattr(
        subscription_module,
        "get_plan_from_price_id",
        lambda price_id: "basic",
    )
    monkeypatch.setattr(
        subscription_module,
        "get_plan_config",
        lambda plan: {"monthly_limit": 100},
    )

    result = await SubscriptionService(stripe_client=client).get_user_subscription_status(
        user_id="user-1"
    )

    assert result["status"] == "past_due"
    assert result["plan"] == "basic"
    assert result["current_period_end"] == 200
    assert result["cancel_at_period_end"] is False


@pytest.mark.asyncio
async def test_portal_allows_unpaid_but_rejects_expired_subscription(
    monkeypatch,
) -> None:
    """未払い契約はPortal管理可能にし、終了済み契約は案内しないこと。"""
    repository = MagicMock()
    repository.find_by_id = AsyncMock(
        return_value={"id": "user-1", "stripe_customer_id": "cus_existing"}
    )
    monkeypatch.setattr(
        subscription_module, "FirestoreUserRepository", lambda: repository
    )
    client = MagicMock()
    client.list_subscriptions = AsyncMock(
        return_value={"data": [{"id": "sub_unpaid", "status": "past_due"}]}
    )
    client.create_portal_session = AsyncMock(
        return_value={"url": "https://billing.stripe.com/unpaid"}
    )

    result = await SubscriptionService(stripe_client=client).create_portal_session(
        user_id="user-1"
    )

    assert result == "https://billing.stripe.com/unpaid"

    client.list_subscriptions = AsyncMock(
        return_value={"data": [{"id": "sub_old", "status": "incomplete_expired"}]}
    )
    with pytest.raises(ValueError):
        await SubscriptionService(stripe_client=client).create_portal_session(
            user_id="user-1"
        )

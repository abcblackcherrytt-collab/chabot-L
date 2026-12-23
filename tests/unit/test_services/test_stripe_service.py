"""
Unit tests for Stripe Service
Stripeサービスのユニットテスト
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.stripe_service import StripeService


def _webhook_service(
    *,
    claim_result="claimed",
    user=None,
):
    """Firestore依存をモックしたWebhookサービスを返す。"""
    event_repository = MagicMock()
    event_repository.claim = AsyncMock(return_value=claim_result)
    event_repository.mark_completed = AsyncMock()
    event_repository.mark_failed = AsyncMock()
    event_repository.claim_customer_lock = AsyncMock(return_value=True)
    event_repository.release_customer_lock = AsyncMock()
    user_repository = MagicMock()
    user_repository.find_by_stripe_customer_id = AsyncMock(return_value=user)
    user_repository.update_subscription_data = AsyncMock()
    line_service = MagicMock()
    line_service.send_subscription_notification = AsyncMock()
    stripe_client = MagicMock()
    stripe_client.retrieve_subscription = AsyncMock(
        return_value={
            "id": "sub_test123",
            "customer": "cus_test123",
            "status": "active",
            "current_period_start": 100,
            "current_period_end": 200,
            "items": {"data": [{"price": {"id": "price_test_basic"}}]},
        }
    )
    service = StripeService(
        stripe_client=stripe_client,
        event_repository=event_repository,
        user_repository=user_repository,
        line_service=line_service,
    )
    return service, event_repository, user_repository, line_service


class TestStripeService:
    """Stripeサービスのテストクラス"""

    @pytest.mark.asyncio
    async def test_create_customer_success(self, mock_stripe_customer):
        """
        顧客作成が成功することをテスト
        """
        mock_client = AsyncMock()
        mock_client.create_customer = AsyncMock(return_value=mock_stripe_customer)

        service = StripeService(stripe_client=mock_client)

        result = await service.create_customer(
            email="test@example.com",
            name="Test User",
            metadata={"user_id": "123"},
        )

        assert result["id"] == "cus_test123"
        assert result["email"] == "test@example.com"
        assert result["name"] == "Test User"
        mock_client.create_customer.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_subscription_success(self, mock_stripe_subscription):
        """
        サブスクリプション作成が成功することをテスト
        """
        mock_client = AsyncMock()
        mock_client.create_subscription = AsyncMock(return_value=mock_stripe_subscription)

        service = StripeService(stripe_client=mock_client)

        result = await service.create_subscription(
            customer_id="cus_test123",
            price_id="price_test123",
            payment_method_id="pm_test123",
            metadata={"user_id": "123"},
        )

        assert result["id"] == "sub_test123"
        assert result["status"] == "active"
        assert result["customer_id"] == "cus_test123"
        assert "latest_invoice" in result
        mock_client.create_subscription.assert_called_once()

    @pytest.mark.asyncio
    async def test_cancel_subscription_success(self, mock_stripe_subscription):
        """
        サブスクリプションキャンセルが成功することをテスト
        """
        mock_subscription = {
            "id": "sub_test123",
            "customer": "cus_test123",
            "status": "canceled",
            "canceled_at": 1234567890,
            "cancel_at_period_end": True,
            "current_period_end": 1234567890 + 2592000,
        }

        mock_client = AsyncMock()
        mock_client.cancel_subscription = AsyncMock(return_value=mock_subscription)

        service = StripeService(stripe_client=mock_client)

        result = await service.cancel_subscription("sub_test123")

        assert result["id"] == "sub_test123"
        assert result["status"] == "canceled"
        assert result["cancel_at_period_end"] is True
        mock_client.cancel_subscription.assert_called_once_with("sub_test123")

    @pytest.mark.asyncio
    async def test_get_subscription_success(self, mock_stripe_subscription):
        """
        サブスクリプション情報取得が成功することをテスト
        """
        mock_client = AsyncMock()
        mock_client.retrieve_subscription = AsyncMock(return_value=mock_stripe_subscription)

        service = StripeService(stripe_client=mock_client)

        result = await service.get_subscription("sub_test123")

        assert result["id"] == "sub_test123"
        assert result["status"] == "active"
        assert result["customer_id"] == "cus_test123"
        mock_client.retrieve_subscription.assert_called_once_with("sub_test123")

    @pytest.mark.asyncio
    async def test_get_customer_subscriptions_success(self):
        """
        顧客のサブスクリプション一覧取得が成功することをテスト
        """
        def make_subscription(sub_id, status, has_price):
            return {
                "id": sub_id,
                "status": status,
                "current_period_start": 1234567890,
                "current_period_end": 1234567890 + 2592000,
                "cancel_at_period_end": False,
                "items": (
                    {"data": [{"price": {"id": "price_test123"}}]}
                    if has_price
                    else {"data": []}
                ),
            }

        mock_subscriptions = {
            "data": [
                make_subscription("sub_test123", "active", has_price=True),
                make_subscription("sub_test456", "canceled", has_price=False),
            ]
        }

        mock_client = AsyncMock()
        mock_client.list_subscriptions = AsyncMock(return_value=mock_subscriptions)

        service = StripeService(stripe_client=mock_client)

        result = await service.get_customer_subscriptions("cus_test123")

        assert len(result) == 2
        assert result[0]["id"] == "sub_test123"
        assert result[0]["price_id"] == "price_test123"
        assert result[1]["id"] == "sub_test456"
        assert result[1]["price_id"] is None
        mock_client.list_subscriptions.assert_called_once_with(
            customer_id="cus_test123"
        )

    @pytest.mark.asyncio
    async def test_list_prices_success(self):
        """
        価格一覧取得が成功することをテスト
        """
        def make_price(price_id):
            return {
                "id": price_id,
                "product": "prod_test123",
                "unit_amount": 1000,
                "currency": "jpy",
                "recurring": {"interval": "month", "interval_count": 1},
                "nickname": "Test Price",
            }

        mock_prices = [
            make_price("price_test123"),
            make_price("price_test456"),
        ]

        mock_client = AsyncMock()
        mock_client.list_prices = AsyncMock(return_value=mock_prices)

        service = StripeService(stripe_client=mock_client)

        result = await service.list_prices()

        assert len(result) == 2
        assert result[0]["id"] == "price_test123"
        assert result[0]["currency"] == "jpy"
        assert result[0]["interval"] == "month"
        mock_client.list_prices.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_webhook_event_invoice_paid_updates_firestore(self):
        """invoice.paidをFirestoreへ反映して完了マークすること。"""
        user = {"id": "user-123", "line_user_id": "U_test123"}
        service, events, users, _ = _webhook_service(user=user)
        event = {
            "id": "evt_paid",
            "type": "invoice.paid",
            "created": 1234567890,
            "data": {"object": {
                "id": "in_test123",
                "customer": "cus_test123",
                "subscription": "sub_test123",
                "period_start": 100,
                "period_end": 200,
            }},
        }

        with patch("app.core.pricing.get_plan_from_price_id", return_value="basic"):
            assert await service.process_webhook_event(event) is True
        updates = users.update_subscription_data.await_args.args[1]
        assert updates["subscription_status"] == "active"
        assert updates["last_invoice_status"] == "paid"
        events.mark_completed.assert_awaited_once_with("evt_paid")

    @pytest.mark.asyncio
    async def test_invoice_paid_supports_current_stripe_subscription_shape(self):
        """新形式Invoiceのparent.subscription_detailsからSubscription IDを取得すること。"""
        user = {"id": "user-123", "line_user_id": "U_test123"}
        service, _, users, _ = _webhook_service(user=user)
        event = {
            "id": "evt_paid_new_shape",
            "type": "invoice.paid",
            "created": 1234567890,
            "data": {"object": {
                "id": "in_test123",
                "customer": "cus_test123",
                "parent": {
                    "subscription_details": {"subscription": "sub_test123"}
                },
                "period_start": 100,
                "period_end": 200,
            }},
        }

        with patch("app.core.pricing.get_plan_from_price_id", return_value="basic"):
            assert await service.process_webhook_event(event) is True
        updates = users.update_subscription_data.await_args.args[1]
        assert updates["stripe_subscription_id"] == "sub_test123"
        assert updates["current_period_end"] == 200

    @pytest.mark.asyncio
    async def test_process_webhook_event_payment_failed_updates_and_notifies(self):
        """支払い失敗を保存してLINE通知すること。"""
        user = {"id": "user-123", "line_user_id": "U_test123"}
        service, events, users, line = _webhook_service(user=user)
        service.client.retrieve_subscription = AsyncMock(
            return_value={
                "id": "sub_test123",
                "customer": "cus_test123",
                "status": "canceled",
                "items": {"data": [{"price": {"id": "price_test_basic"}}]},
            }
        )
        service.client.retrieve_subscription = AsyncMock(
            return_value={
                "id": "sub_test123",
                "customer": "cus_test123",
                "status": "canceled",
                "items": {"data": [{"price": {"id": "price_test_basic"}}]},
            }
        )
        service.client.retrieve_subscription = AsyncMock(
            return_value={
                "id": "sub_test123",
                "customer": "cus_test123",
                "status": "past_due",
                "items": {"data": [{"price": {"id": "price_test_basic"}}]},
            }
        )
        event = {
            "id": "evt_failed",
            "type": "invoice.payment_failed",
            "created": 1234567890,
            "data": {"object": {
                "id": "in_test123",
                "customer": "cus_test123",
                "subscription": "sub_test123",
                "attempt_count": 2,
            }},
        }

        assert await service.process_webhook_event(event) is True
        updates = users.update_subscription_data.await_args.args[1]
        assert updates["subscription_status"] == "past_due"
        line.send_subscription_notification.assert_awaited_once()
        events.mark_completed.assert_awaited_once_with("evt_failed")

    @pytest.mark.asyncio
    async def test_subscription_created_and_updated_persist_full_state(self):
        """created/updatedでプラン・状態・請求期間を保存すること。"""
        user = {"id": "user-123", "line_user_id": "U_test123"}
        service, events, users, line = _webhook_service(user=user)
        subscription = {
            "id": "sub_test123",
            "customer": "cus_test123",
            "status": "active",
            "current_period_start": 100,
            "current_period_end": 200,
            "items": {"data": [{"price": {"id": "price_test_basic"}}]},
        }
        service.client.retrieve_subscription = AsyncMock(
            side_effect=[
                subscription,
                {**subscription, "status": "past_due"},
            ]
        )
        with patch("app.core.pricing.get_plan_from_price_id", return_value="basic"):
            created = {
                "id": "evt_created",
                "type": "customer.subscription.created",
                "created": 1,
                "data": {"object": subscription},
            }
            assert await service.process_webhook_event(created) is True
            updated = {
                "id": "evt_updated",
                "type": "customer.subscription.updated",
                "created": 2,
                "data": {"object": {**subscription, "status": "past_due"}},
            }
            assert await service.process_webhook_event(updated) is True

        first_updates = users.update_subscription_data.await_args_list[0].args[1]
        second_updates = users.update_subscription_data.await_args_list[1].args[1]
        assert first_updates["subscription_plan"] == "basic"
        assert second_updates["subscription_status"] == "past_due"
        assert second_updates["subscription_plan"] == "free"
        line.send_subscription_notification.assert_awaited_once()
        assert events.mark_completed.await_count == 2

    @pytest.mark.asyncio
    async def test_subscription_created_supports_current_stripe_period_shape(self):
        """新形式Subscriptionのitemsから請求期間を取得すること。"""
        user = {"id": "user-123", "line_user_id": "U_test123"}
        service, _, users, line = _webhook_service(user=user)
        event = {
            "id": "evt_created_new_shape",
            "type": "customer.subscription.created",
            "created": 1,
            "data": {"object": {
                "id": "sub_test123",
                "customer": "cus_test123",
                "status": "active",
                "items": {"data": [{
                    "price": {"id": "price_test_basic"},
                    "current_period_start": 100,
                    "current_period_end": 200,
                }]},
            }},
        }

        with patch("app.core.pricing.get_plan_from_price_id", return_value="basic"):
            assert await service.process_webhook_event(event) is True

        updates = users.update_subscription_data.await_args.args[1]
        assert updates["subscription_plan"] == "basic"
        assert updates["current_period_start"] == 100
        assert updates["current_period_end"] == 200
        line.send_subscription_notification.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_subscription_deleted_returns_user_to_free(self):
        """解約イベントでfreeへ戻し再契約判定用に契約IDを残すこと。"""
        user = {"id": "user-123", "line_user_id": "U_test123"}
        service, events, users, line = _webhook_service(user=user)
        service.client.retrieve_subscription = AsyncMock(
            return_value={
                "id": "sub_test123",
                "customer": "cus_test123",
                "status": "canceled",
                "items": {"data": [{"price": {"id": "price_test_basic"}}]},
            }
        )
        event = {
            "id": "evt_deleted",
            "type": "customer.subscription.deleted",
            "created": 1,
            "data": {"object": {
                "id": "sub_test123",
                "customer": "cus_test123",
            }},
        }

        assert await service.process_webhook_event(event) is True
        updates = users.update_subscription_data.await_args.args[1]
        assert updates["subscription_plan"] == "free"
        assert updates["stripe_subscription_id"] == "sub_test123"
        assert updates["subscription_status"] == "canceled"
        line.send_subscription_notification.assert_awaited_once()
        events.mark_completed.assert_awaited_once_with("evt_deleted")

    @pytest.mark.asyncio
    async def test_webhook_failure_is_retryable(self):
        """業務処理失敗時はfailedにして完了扱いしないこと。"""
        service, events, _, _ = _webhook_service(user=None)
        event = {
            "id": "evt_retry",
            "type": "customer.subscription.deleted",
            "created": 1,
            "data": {"object": {"id": "sub_1", "customer": "cus_1"}},
        }

        assert await service.process_webhook_event(event) is False
        events.mark_failed.assert_awaited_once_with("evt_retry", "handler_failed")
        events.mark_completed.assert_not_awaited()


    @pytest.mark.asyncio
    async def test_completed_webhook_is_skipped(self):
        """Firestoreで完了済みなら副作用を再実行しないこと。"""
        service, events, users, _ = _webhook_service(claim_result="completed")
        event = {"id": "evt_done", "type": "invoice.paid", "created": 1}

        assert await service.process_webhook_event(event) is True
        users.update_subscription_data.assert_not_awaited()
        events.mark_completed.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_in_progress_webhook_returns_retryable_failure(self):
        """同時処理中の重複配信は非成功として再送させること。"""
        service, events, _, _ = _webhook_service(claim_result="in_progress")
        event = {"id": "evt_busy", "type": "invoice.paid", "created": 1}

        assert await service.process_webhook_event(event) is False
        events.mark_completed.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_unhandled_webhook_is_recorded_completed(self):
        """未対応イベントも永続的に完了記録して再処理しないこと。"""
        service, events, _, _ = _webhook_service()
        event = {"id": "evt_unknown", "type": "unhandled.event", "created": 1}

        assert await service.process_webhook_event(event) is True
        events.mark_completed.assert_awaited_once_with("evt_unknown")

    @pytest.mark.asyncio
    async def test_health_check_success(self):
        """
        ヘルスチェックが成功することをテスト
        """
        mock_prices = [
            MagicMock(id="price_test123"),
        ]

        mock_client = AsyncMock()
        mock_client.list_prices = AsyncMock(return_value=mock_prices)

        service = StripeService(stripe_client=mock_client)

        result = await service.health_check()

        assert result["status"] == "healthy"
        assert result["service"] == "stripe"
        assert result["stripe_available"] is True
        assert result["prices_count"] == 1

    @pytest.mark.asyncio
    async def test_health_check_failure(self):
        """
        ヘルスチェックが失敗した場合、適切なエラーレスポンスが返されることをテスト
        """
        mock_client = AsyncMock()
        mock_client.list_prices = AsyncMock(side_effect=Exception("Connection error"))

        service = StripeService(stripe_client=mock_client)

        result = await service.health_check()

        assert result["status"] == "unhealthy"
        assert result["service"] == "stripe"
        assert result["stripe_available"] is False
        assert "error" in result

@pytest.mark.asyncio
async def test_old_subscription_deletion_does_not_cancel_new_contract() -> None:
    """古い契約の解約イベントで新しい有料契約をfreeへ戻さないこと。"""
    user = {
        "id": "user-123",
        "line_user_id": "U_test123",
        "stripe_customer_id": "cus_test123",
        "stripe_subscription_id": "sub_new",
        "subscription_status": "active",
    }
    service, events, users, _ = _webhook_service(user=user)
    service.client.retrieve_subscription = AsyncMock(
        return_value={
            "id": "sub_old",
            "customer": "cus_test123",
            "status": "canceled",
            "items": {"data": [{"price": {"id": "price_test_basic"}}]},
        }
    )
    event = {
        "id": "evt_old_deleted",
        "type": "customer.subscription.deleted",
        "created": 1,
        "data": {"object": {"id": "sub_old", "customer": "cus_test123"}},
    }

    with patch("app.core.pricing.get_plan_from_price_id", return_value="basic"):
        assert await service.process_webhook_event(event) is True
    users.update_subscription_data.assert_not_awaited()
    events.mark_completed.assert_awaited_once_with("evt_old_deleted")


@pytest.mark.asyncio
async def test_old_subscription_deletion_does_not_overwrite_past_due_contract() -> None:
    """古い解約イベントで新しい未払い契約をcanceledへ上書きしないこと。"""
    user = {
        "id": "user-123",
        "line_user_id": "U_test123",
        "stripe_customer_id": "cus_test123",
        "stripe_subscription_id": "sub_new",
        "subscription_status": "past_due",
        "subscription_plan": "free",
        "stripe_subscription_created_at": 200,
    }
    service, events, users, line = _webhook_service(user=user)
    service.client.retrieve_subscription = AsyncMock(
        return_value={
            "id": "sub_old",
            "customer": "cus_test123",
            "created": 100,
            "status": "canceled",
            "items": {"data": [{"price": {"id": "price_test_basic"}}]},
        }
    )
    event = {
        "id": "evt_old_deleted_past_due",
        "type": "customer.subscription.deleted",
        "created": 1,
        "data": {"object": {"id": "sub_old", "customer": "cus_test123"}},
    }

    with patch("app.core.pricing.get_plan_from_price_id", return_value="basic"):
        assert await service.process_webhook_event(event) is True
    users.update_subscription_data.assert_not_awaited()
    line.send_subscription_notification.assert_not_awaited()
    events.mark_completed.assert_awaited_once_with("evt_old_deleted_past_due")


@pytest.mark.asyncio
async def test_new_subscription_arrives_before_old_deletion() -> None:
    """旧契約の解約通知より新契約が先でも、新しい有効契約を保存すること。"""
    user = {
        "id": "user-123",
        "line_user_id": "U_test123",
        "stripe_customer_id": "cus_test123",
        "stripe_subscription_id": "sub_old",
        "subscription_status": "active",
        "stripe_subscription_created_at": 100,
    }
    service, _, users, _ = _webhook_service(user=user)
    service.client.retrieve_subscription = AsyncMock(
        return_value={
            "id": "sub_new",
            "customer": "cus_test123",
            "status": "active",
            "created": 200,
            "items": {"data": [{"price": {"id": "price_test_pro"}}]},
        }
    )
    event = {
        "id": "evt_new_created",
        "type": "customer.subscription.created",
        "created": 200,
        "data": {"object": {"id": "sub_new", "customer": "cus_test123"}},
    }

    with patch("app.core.pricing.get_plan_from_price_id", return_value="pro"):
        assert await service.process_webhook_event(event) is True
    updates = users.update_subscription_data.await_args.args[1]
    assert updates["stripe_subscription_id"] == "sub_new"
    assert updates["subscription_plan"] == "pro"


@pytest.mark.asyncio
async def test_customer_webhook_lock_serializes_concurrent_events() -> None:
    """同一顧客のWebhook同時処理を1件だけ実行し、他方を再送させること。"""
    user = {
        "id": "user-123",
        "line_user_id": "U_test123",
        "stripe_customer_id": "cus_test123",
        "stripe_subscription_id": "sub_test123",
    }
    event_repository = MagicMock()
    event_repository.claim = AsyncMock(return_value="claimed")
    event_repository.claim_customer_lock = AsyncMock(side_effect=[True, False])
    event_repository.mark_completed = AsyncMock()
    event_repository.mark_failed = AsyncMock()
    event_repository.release_customer_lock = AsyncMock()
    user_repository = MagicMock()
    user_repository.find_by_stripe_customer_id = AsyncMock(return_value=user)
    user_repository.update_subscription_data = AsyncMock()
    stripe_client = MagicMock()
    stripe_client.retrieve_subscription = AsyncMock(
        return_value={
            "id": "sub_test123",
            "customer": "cus_test123",
            "status": "active",
            "items": {"data": [{"price": {"id": "price_test_basic"}}]},
        }
    )
    service = StripeService(
        stripe_client=stripe_client,
        event_repository=event_repository,
        user_repository=user_repository,
        line_service=MagicMock(send_subscription_notification=AsyncMock()),
    )

    def make_event(event_id: str, status: str):
        return {
            "id": event_id,
            "type": "customer.subscription.updated",
            "created": 1,
            "data": {"object": {
                "id": "sub_test123",
                "customer": "cus_test123",
                "status": status,
                "items": {"data": [{"price": {"id": "price_test_basic"}}]},
            }},
        }

    with patch("app.core.pricing.get_plan_from_price_id", return_value="basic"):
        results = await asyncio.gather(
            service.process_webhook_event(make_event("evt_1", "active")),
            service.process_webhook_event(make_event("evt_2", "past_due")),
        )

    assert sorted(results) == [False, True]
    user_repository.update_subscription_data.assert_awaited_once()
    event_repository.mark_failed.assert_awaited_once_with(
        "evt_2", "customer_lock_busy"
    )


@pytest.mark.asyncio
async def test_late_update_after_deletion_uses_latest_canceled_state() -> None:
    """解約後の古いupdatedイベントで契約を復活させないこと。"""
    user = {
        "id": "user-123",
        "line_user_id": "U_test123",
        "stripe_customer_id": "cus_test123",
        "stripe_subscription_id": "sub_old",
        "subscription_status": "canceled",
        "subscription_plan": "free",
    }
    service, _, users, _ = _webhook_service(user=user)
    service.client.retrieve_subscription = AsyncMock(
        return_value={
            "id": "sub_old",
            "customer": "cus_test123",
            "status": "canceled",
            "items": {"data": [{"price": {"id": "price_test_basic"}}]},
        }
    )
    event = {
        "id": "evt_late_update",
        "type": "customer.subscription.updated",
        "created": 1,
        "data": {"object": {
            "id": "sub_old",
            "customer": "cus_test123",
            "status": "active",
            "items": {"data": [{"price": {"id": "price_test_basic"}}]},
        }},
    }

    with patch("app.core.pricing.get_plan_from_price_id", return_value="basic"):
        assert await service.process_webhook_event(event) is True
    updates = users.update_subscription_data.await_args.args[1]
    assert updates["subscription_status"] == "canceled"
    assert updates["subscription_plan"] == "free"


@pytest.mark.asyncio
async def test_paid_invoice_does_not_activate_incomplete_subscription() -> None:
    """支払い済み請求書でも最新契約が未完了ならactiveにしないこと。"""
    user = {
        "id": "user-123",
        "line_user_id": "U_test123",
        "stripe_customer_id": "cus_test123",
        "stripe_subscription_id": "sub_test123",
    }
    service, _, users, _ = _webhook_service(user=user)
    service.client.retrieve_subscription = AsyncMock(
        return_value={
            "id": "sub_test123",
            "customer": "cus_test123",
            "status": "incomplete",
            "items": {"data": [{"price": {"id": "price_test_basic"}}]},
        }
    )
    event = {
        "id": "evt_paid_incomplete",
        "type": "invoice.paid",
        "created": 1,
        "data": {"object": {
            "id": "in_test123",
            "customer": "cus_test123",
            "subscription": "sub_test123",
        }},
    }

    with patch("app.core.pricing.get_plan_from_price_id", return_value="basic"):
        assert await service.process_webhook_event(event) is True
    updates = users.update_subscription_data.await_args.args[1]
    assert updates["subscription_status"] == "incomplete"


@pytest.mark.asyncio
async def test_paid_invoice_restores_paid_plan_after_payment_failure() -> None:
    """支払い回復後の入金イベントで有料プランを復元すること。"""
    user = {
        "id": "user-123",
        "line_user_id": "U_test123",
        "stripe_customer_id": "cus_test123",
        "stripe_subscription_id": "sub_test123",
        "subscription_status": "past_due",
        "subscription_plan": "free",
    }
    service, events, users, _ = _webhook_service(user=user)
    event = {
        "id": "evt_paid_recovery",
        "type": "invoice.paid",
        "created": 200,
        "data": {"object": {
            "id": "in_recovery",
            "customer": "cus_test123",
            "subscription": "sub_test123",
        }},
    }

    with patch("app.core.pricing.get_plan_from_price_id", return_value="basic"):
        assert await service.process_webhook_event(event) is True

    updates = users.update_subscription_data.await_args.args[1]
    assert updates["subscription_status"] == "active"
    assert updates["subscription_plan"] == "basic"
    assert updates["last_invoice_status"] == "paid"
    events.mark_completed.assert_awaited_once_with("evt_paid_recovery")


@pytest.mark.asyncio
async def test_late_payment_failure_after_successful_payment_is_ignored() -> None:
    """支払い成功後の遅着した失敗イベントで状態と通知を戻さないこと。"""
    user = {
        "id": "user-123",
        "line_user_id": "U_test123",
        "stripe_customer_id": "cus_test123",
        "stripe_subscription_id": "sub_test123",
        "subscription_status": "active",
        "subscription_plan": "basic",
        "last_payment_at": 300,
    }
    service, events, users, line = _webhook_service(user=user)
    event = {
        "id": "evt_late_failure",
        "type": "invoice.payment_failed",
        "created": 200,
        "data": {"object": {
            "id": "in_failed",
            "customer": "cus_test123",
            "subscription": "sub_test123",
            "attempt_count": 1,
        }},
    }

    assert await service.process_webhook_event(event) is True
    users.update_subscription_data.assert_not_awaited()
    line.send_subscription_notification.assert_not_awaited()
    events.mark_completed.assert_awaited_once_with("evt_late_failure")


@pytest.mark.asyncio
async def test_payment_failed_without_subscription_keeps_existing_contract() -> None:
    """契約IDのない請求失敗で既存契約IDを上書き削除しないこと。"""
    user = {
        "id": "user-123",
        "line_user_id": "U_test123",
        "stripe_customer_id": "cus_test123",
        "stripe_subscription_id": "sub_test123",
        "subscription_status": "active",
        "subscription_plan": "basic",
    }
    service, _, users, _ = _webhook_service(user=user)
    event = {
        "id": "evt_failed_no_sub",
        "type": "invoice.payment_failed",
        "created": 200,
        "data": {"object": {
            "id": "in_failed_no_sub",
            "customer": "cus_test123",
            "attempt_count": 1,
        }},
    }

    assert await service.process_webhook_event(event) is True
    updates = users.update_subscription_data.await_args.args[1]
    assert "stripe_subscription_id" not in updates
    assert updates["subscription_status"] == "past_due"


@pytest.mark.asyncio
async def test_checkout_completed_persists_verified_subscription() -> None:
    """Checkout完了イベントで本人確認後に契約状態を保存すること。"""
    user = {
        "id": "user-123",
        "line_user_id": "U_test123",
        "stripe_customer_id": "cus_test123",
    }
    service, events, users, _ = _webhook_service(user=user)
    event = {
        "id": "evt_checkout_completed",
        "type": "checkout.session.completed",
        "created": 1,
        "data": {"object": {
            "id": "cs_test123",
            "customer": "cus_test123",
            "subscription": "sub_test123",
            "metadata": {"user_id": "user-123"},
        }},
    }

    with patch("app.core.pricing.get_plan_from_price_id", return_value="basic"):
        assert await service.process_webhook_event(event) is True

    updates = users.update_subscription_data.await_args.args[1]
    assert updates["subscription_plan"] == "basic"
    assert updates["stripe_subscription_id"] == "sub_test123"
    events.mark_completed.assert_awaited_once_with("evt_checkout_completed")


@pytest.mark.asyncio
async def test_checkout_completed_rejects_customer_owner_mismatch() -> None:
    """Checkout metadataのユーザーが顧客保有者と一致しない場合は失敗扱いにすること。"""
    user = {
        "id": "user-123",
        "line_user_id": "U_test123",
        "stripe_customer_id": "cus_test123",
    }
    service, events, users, _ = _webhook_service(user=user)
    event = {
        "id": "evt_checkout_mismatch",
        "type": "checkout.session.completed",
        "created": 1,
        "data": {"object": {
            "id": "cs_other",
            "customer": "cus_test123",
            "subscription": "sub_test123",
            "metadata": {"user_id": "user-other"},
        }},
    }

    assert await service.process_webhook_event(event) is False
    users.update_subscription_data.assert_not_awaited()
    events.mark_failed.assert_awaited_once_with(
        "evt_checkout_mismatch", "handler_failed"
    )


@pytest.mark.asyncio
async def test_webhook_livemode_mismatch_is_rejected() -> None:
    """テスト鍵運用中に本番モードのイベントを拒否すること。"""
    service, events, users, _ = _webhook_service(user=None)
    service.client.secret_key = "sk_test_key"
    event = {
        "id": "evt_live_mode",
        "type": "invoice.paid",
        "created": 1,
        "livemode": True,
        "data": {"object": {"customer": "cus_test123"}},
    }

    assert await service.process_webhook_event(event) is False
    users.update_subscription_data.assert_not_awaited()
    events.mark_failed.assert_awaited_once_with("evt_live_mode", "livemode_mismatch")


@pytest.mark.asyncio
async def test_unknown_price_update_is_recorded_without_failure() -> None:
    """未知Priceの更新イベントを失敗再送にせず完了記録すること。"""
    user = {
        "id": "user-123",
        "line_user_id": "U_test123",
        "stripe_customer_id": "cus_test123",
        "stripe_subscription_id": "sub_test123",
    }
    service, events, users, _ = _webhook_service(user=user)
    event = {
        "id": "evt_unknown_price",
        "type": "customer.subscription.updated",
        "created": 1,
        "data": {"object": {
            "id": "sub_test123",
            "customer": "cus_test123",
            "status": "active",
        }},
    }

    with patch(
        "app.core.pricing.get_plan_from_price_id",
        side_effect=ValueError("unknown price"),
    ):
        assert await service.process_webhook_event(event) is True

    users.update_subscription_data.assert_not_awaited()
    events.mark_failed.assert_not_awaited()
    events.mark_completed.assert_awaited_once_with("evt_unknown_price")

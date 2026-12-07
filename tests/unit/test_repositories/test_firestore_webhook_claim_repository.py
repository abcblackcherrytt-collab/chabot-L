"""LINE Webhook claimリポジトリのTransaction呼び出しを検証する。"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from google.cloud import firestore

from app.repositories.firestore_webhook_claim_repository import (
    FirestoreWebhookEventClaimRepository,
)


def _client(transaction: MagicMock) -> MagicMock:
    """Transactionを持つFirestoreクライアントのモックを作る。"""
    client = MagicMock()
    client.transaction.return_value = transaction
    document = MagicMock()
    document.get = AsyncMock(return_value=MagicMock(exists=False))
    client.collection.return_value.document.return_value = document
    return client


@pytest.mark.asyncio
async def test_try_claim_executes_decorated_transaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Firestore AsyncTransactionを直接呼ばず、decorated関数へ渡す。"""
    monkeypatch.setattr(firestore, "async_transactional", lambda fn: fn)
    transaction = MagicMock()
    client = _client(transaction)
    repository = FirestoreWebhookEventClaimRepository(
        client=client,
        claim_ttl_seconds=900,
    )

    assert await repository.try_claim("event-1") is True

    document = client.collection.return_value.document.return_value
    document.get.assert_awaited_once_with(transaction=transaction)
    transaction.set.assert_called_once()


@pytest.mark.asyncio
async def test_try_claim_rejects_fresh_processing_claim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """新鮮なprocessing claimは再取得しない。"""
    monkeypatch.setattr(firestore, "async_transactional", lambda fn: fn)
    transaction = MagicMock()
    client = _client(transaction)
    snapshot = MagicMock()
    snapshot.exists = True
    snapshot.to_dict.return_value = {
        "status": FirestoreWebhookEventClaimRepository.STATUS_PROCESSING,
        "claimed_at": FirestoreWebhookEventClaimRepository._utc_now(),
    }
    client.collection.return_value.document.return_value.get = AsyncMock(
        return_value=snapshot
    )
    repository = FirestoreWebhookEventClaimRepository(
        client=client,
        claim_ttl_seconds=900,
    )

    assert await repository.try_claim("event-1") is False
    transaction.set.assert_not_called()

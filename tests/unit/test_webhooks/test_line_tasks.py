"""LINE WebhookのCloud Tasks経由処理（応答後CPU制限の回避）を検証する。"""

from unittest.mock import AsyncMock, MagicMock

import base64
import json

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.core.tasks_security import LineWorkerAuthError
from app.server import app


WEBHOOK_PATH = "/api/v1/webhooks/line"
WORKER_PATH = "/api/v1/webhooks/line-worker"


def _event(event_id: str = "evt-1", message: str = "肩が痛い") -> dict:
    return {
        "type": "message",
        "replyToken": "reply-token",
        "webhookEventId": event_id,
        "source": {"type": "user", "userId": "U123"},
        "message": {"type": "text", "id": "m1", "text": message},
    }


class _FakeClaimRepository:
    def __init__(self, claimable: bool = True):
        self.claimable = claimable
        self.claimed_ids = []
        self.released_ids = []
        self.completed_ids = []

    async def try_claim(self, event_id: str) -> bool:
        self.claimed_ids.append(event_id)
        return self.claimable

    async def mark_completed(self, event_id: str) -> None:
        self.completed_ids.append(event_id)

    async def release(self, event_id: str) -> None:
        self.released_ids.append(event_id)


@pytest.fixture
def mock_app_services():
    """app.stateへ配置されるサービスのモックを用意する。"""
    line_service = MagicMock()
    line_service.process_webhook_event = AsyncMock(return_value=None)
    rag_service = MagicMock()
    rag_service.query = AsyncMock(return_value={"answer": "回答"})
    app.state.line_service = line_service
    app.state.rag_service = rag_service
    return line_service, rag_service


def _patch_webhook_common(monkeypatch) -> AsyncMock:
    """署名検証を通し、インライン処理を監視対象にする。"""
    from app.api.v1.webhooks import line as webhook_module

    monkeypatch.setattr(webhook_module, "verify_webhook_signature", lambda *a, **k: True)
    inline = AsyncMock()
    monkeypatch.setattr(webhook_module, "_process_line_events", inline)
    return inline


@pytest.mark.asyncio
async def test_enabled_webhook_enqueues_each_event_and_skips_inline(
    monkeypatch,
    mock_app_services,
) -> None:
    """有効時はイベントごとにタスク登録し、インライン処理を実行しない。"""
    from app.api.v1.webhooks import line as webhook_module

    _patch_webhook_common(monkeypatch)
    monkeypatch.setattr(webhook_module, "is_line_tasks_queue_configured", lambda: True)
    enqueue = AsyncMock()
    monkeypatch.setattr(webhook_module, "enqueue_line_event", enqueue)

    events = [_event("evt-a"), _event("evt-b")]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post(WEBHOOK_PATH, json={"events": events})

    assert response.status_code == 200
    assert [call.kwargs["event_id"] for call in enqueue.await_args_list] == [
        "evt-a",
        "evt-b",
    ]
    assert [call.kwargs["event"] for call in enqueue.await_args_list] == events
    webhook_module._process_line_events.assert_not_awaited()


@pytest.mark.asyncio
async def test_enabled_webhook_falls_back_inline_when_enqueue_fails(
    monkeypatch,
    mock_app_services,
) -> None:
    """タスク登録失敗イベントだけ従来どおりインライン処理する。"""
    from app.api.v1.webhooks import line as webhook_module

    _patch_webhook_common(monkeypatch)
    monkeypatch.setattr(webhook_module, "is_line_tasks_queue_configured", lambda: True)
    enqueue = AsyncMock(side_effect=RuntimeError("tasks unavailable"))
    monkeypatch.setattr(webhook_module, "enqueue_line_event", enqueue)

    events = [_event("evt-a"), _event("evt-b")]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post(WEBHOOK_PATH, json={"events": events})

    assert response.status_code == 200
    webhook_module._process_line_events.assert_awaited_once()
    assert webhook_module._process_line_events.await_args.kwargs["events"] == events


@pytest.mark.asyncio
async def test_disabled_webhook_uses_inline_processing(
    monkeypatch,
    mock_app_services,
) -> None:
    """無効時はタスク登録せず従来のインライン処理を維持する。"""
    from app.api.v1.webhooks import line as webhook_module

    _patch_webhook_common(monkeypatch)
    monkeypatch.setattr(webhook_module, "is_line_tasks_queue_configured", lambda: False)
    enqueue = AsyncMock()
    monkeypatch.setattr(webhook_module, "enqueue_line_event", enqueue)

    events = [_event("evt-a"), _event("evt-b")]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post(WEBHOOK_PATH, json={"events": events})

    assert response.status_code == 200
    enqueue.assert_not_awaited()
    webhook_module._process_line_events.assert_awaited_once()
    assert webhook_module._process_line_events.await_args.kwargs["events"] == events


@pytest.mark.asyncio
async def test_worker_rejects_missing_bearer_token(monkeypatch) -> None:
    """Authorizationヘッダー欠落の呼び出しを401で拒否する。"""
    from app.api.v1.webhooks import line as webhook_module

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post(
            WORKER_PATH,
            json={"event": _event(), "event_id": "evt-1"},
        )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_worker_rejects_invalid_oidc_token(monkeypatch) -> None:
    """署名検証に失敗するトークンを401で拒否する（Google鍵取得はモック）。"""
    from app.api.v1.webhooks import line as webhook_module
    from app.core import tasks_security

    async def fake_certs(force: bool = False):
        return {}

    monkeypatch.setattr(tasks_security, "_fetch_google_oauth_certs", fake_certs)
    monkeypatch.setattr(settings, "line_tasks_audience", "https://service.example")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post(
            WORKER_PATH,
            headers={"Authorization": "Bearer not-a-valid-token"},
            json={"event": _event(), "event_id": "evt-1"},
        )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_worker_processes_claimed_event(
    monkeypatch,
    mock_app_services,
) -> None:
    """claim取得後はイベントを処理し、完了を記録して200を返す。"""
    from app.api.v1.webhooks import line as webhook_module

    monkeypatch.setattr(
        webhook_module,
        "verify_line_worker_token",
        AsyncMock(),
    )
    fake = _FakeClaimRepository(claimable=True)
    monkeypatch.setattr(
        webhook_module,
        "FirestoreWebhookEventClaimRepository",
        lambda: fake,
    )
    line_service, _ = mock_app_services

    event = _event("evt-ok")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post(
            WORKER_PATH,
            json={"event": event, "event_id": "evt-ok"},
        )

    assert response.status_code == 200
    assert fake.claimed_ids == ["evt-ok"]
    assert fake.completed_ids == ["evt-ok"]
    assert fake.released_ids == []
    line_service.process_webhook_event.assert_awaited_once()


@pytest.mark.asyncio
async def test_worker_skips_duplicate_event(
    monkeypatch,
    mock_app_services,
) -> None:
    """重複配信イベントは処理せずduplicateを返す。"""
    from app.api.v1.webhooks import line as webhook_module

    monkeypatch.setattr(
        webhook_module,
        "verify_line_worker_token",
        AsyncMock(),
    )
    fake = _FakeClaimRepository(claimable=False)
    monkeypatch.setattr(
        webhook_module,
        "FirestoreWebhookEventClaimRepository",
        lambda: fake,
    )
    line_service, _ = mock_app_services

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post(
            WORKER_PATH,
            json={"event": _event("evt-dup"), "event_id": "evt-dup"},
        )

    assert response.status_code == 200
    assert response.json() == {"status": "duplicate"}
    line_service.process_webhook_event.assert_not_awaited()
    assert fake.completed_ids == []


@pytest.mark.asyncio
async def test_worker_failure_releases_claim_and_returns_500(
    monkeypatch,
    mock_app_services,
) -> None:
    """処理失敗時はclaimを解放し、キュー再試行のため5xxを返す。"""
    from app.api.v1.webhooks import line as webhook_module

    monkeypatch.setattr(
        webhook_module,
        "verify_line_worker_token",
        AsyncMock(),
    )
    fake = _FakeClaimRepository(claimable=True)
    monkeypatch.setattr(
        webhook_module,
        "FirestoreWebhookEventClaimRepository",
        lambda: fake,
    )
    line_service, _ = mock_app_services
    line_service.process_webhook_event = AsyncMock(
        side_effect=RuntimeError("processing failed")
    )

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post(
            WORKER_PATH,
            json={"event": _event("evt-fail"), "event_id": "evt-fail"},
        )

    assert response.status_code == 500
    assert fake.released_ids == ["evt-fail"]
    assert fake.completed_ids == []


def test_build_line_task_payload_is_raw_json() -> None:
    """タスク本文は追加のBase64を施さずJSONバイト列のまま渡す。"""
    from app.core.tasks_queue import build_line_task_payload

    event = _event("evt-raw", message="肩が痛い")
    body = build_line_task_payload(event, "evt-raw")

    payload = json.loads(body)
    assert payload == {"event": event, "event_id": "evt-raw"}
    assert "肩が痛い" in body.decode("utf-8")


@pytest.mark.asyncio
async def test_worker_accepts_legacy_base64_payload(
    monkeypatch,
    mock_app_services,
) -> None:
    """旧形式（Base64エンコード済み）タスクも一度だけデコードして処理する。"""
    from app.api.v1.webhooks import line as webhook_module

    monkeypatch.setattr(
        webhook_module,
        "verify_line_worker_token",
        AsyncMock(),
    )
    fake = _FakeClaimRepository(claimable=True)
    monkeypatch.setattr(
        webhook_module,
        "FirestoreWebhookEventClaimRepository",
        lambda: fake,
    )
    line_service, _ = mock_app_services

    event = _event("evt-legacy", message="肩が痛い")
    raw = json.dumps(
        {"event": event, "event_id": "evt-legacy"},
        ensure_ascii=False,
    ).encode("utf-8")
    legacy_body = base64.urlsafe_b64encode(raw)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post(
            WORKER_PATH,
            headers={"Authorization": "Bearer valid"},
            content=legacy_body,
        )

    assert response.status_code == 200
    assert fake.claimed_ids == ["evt-legacy"]
    assert fake.completed_ids == ["evt-legacy"]
    line_service.process_webhook_event.assert_awaited_once()


@pytest.mark.asyncio
async def test_worker_rejects_invalid_payload(monkeypatch) -> None:
    """JSONにもBase64+JSONにもならない本文は400で拒否する。"""
    from app.api.v1.webhooks import line as webhook_module

    monkeypatch.setattr(
        webhook_module,
        "verify_line_worker_token",
        AsyncMock(),
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post(
            WORKER_PATH,
            headers={"Authorization": "Bearer valid"},
            content=b"not-json-and-not-base64-json",
        )

    assert response.status_code == 400
    assert response.json() == {"error": "invalid_payload"}

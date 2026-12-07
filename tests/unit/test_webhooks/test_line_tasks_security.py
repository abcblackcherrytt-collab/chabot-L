"""Cloud Tasksワーカー認証の主体限定を検証する。"""

import time
from typing import Any, Dict

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from google.auth import crypt, jwt

from app.core.config import settings
from app.core.tasks_queue import (
    is_line_tasks_queue_configured,
    validate_line_tasks_configuration,
)
from app.core.tasks_security import LineWorkerAuthError, verify_line_worker_token


EXPECTED_EMAIL = "line-webhook-invoker@example.iam.gserviceaccount.com"
EXPECTED_SUBJECT = "123456789012345678901"
AUDIENCE = "https://worker.example"


@pytest.fixture
def local_google_certs(monkeypatch: pytest.MonkeyPatch):
    """Google公開鍵取得をローカルRSA鍵へ置き換える。"""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )

    async def fake_certs(force: bool = False) -> Dict[str, str]:
        return {"local-worker-key": public_pem.decode("ascii")}

    monkeypatch.setattr(
        "app.core.tasks_security._fetch_google_oauth_certs", fake_certs
    )
    return crypt.RSASigner.from_string(key_pem, key_id="local-worker-key")


def _settings(
    monkeypatch: pytest.MonkeyPatch,
    **overrides: Any,
) -> None:
    values = {
        "line_tasks_enabled": True,
        "line_tasks_audience": AUDIENCE,
        "line_tasks_invoker_service_account": EXPECTED_EMAIL,
        "line_tasks_invoker_subject": EXPECTED_SUBJECT,
    }
    values.update(overrides)
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value)


def _token(
    signer: crypt.RSASigner,
    **claims: Any,
) -> str:
    now = int(time.time())
    payload = {
        "iss": "https://accounts.google.com",
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + 300,
        "email": EXPECTED_EMAIL,
        "email_verified": True,
        "sub": EXPECTED_SUBJECT,
    }
    payload.update(claims)
    payload = {key: value for key, value in payload.items() if value is not None}
    return jwt.encode(signer, payload).decode("ascii")


async def _verify(
    monkeypatch: pytest.MonkeyPatch,
    signer: crypt.RSASigner,
    **claims: Any,
) -> LineWorkerAuthError | None:
    _settings(monkeypatch, **{key: value for key, value in claims.items() if key.startswith("line_tasks_")})
    token_claims = {
        key: value for key, value in claims.items() if not key.startswith("line_tasks_")
    }
    try:
        await verify_line_worker_token("Bearer " + _token(signer, **token_claims))
    except LineWorkerAuthError as exc:
        return exc
    return None


@pytest.mark.asyncio
async def test_worker_accepts_only_expected_account_and_subject(
    monkeypatch: pytest.MonkeyPatch,
    local_google_certs: crypt.RSASigner,
) -> None:
    """許可SAのemail・uniqueId・email_verifiedが全て一致するときだけ通す。"""
    assert await _verify(monkeypatch, local_google_certs) is None


@pytest.mark.asyncio
async def test_worker_rejects_unexpected_email(
    monkeypatch: pytest.MonkeyPatch,
    local_google_certs: crypt.RSASigner,
) -> None:
    """異なるサービスアカウントのemailを拒否する。"""
    error = await _verify(
        monkeypatch,
        local_google_certs,
        email="other@example.iam.gserviceaccount.com",
    )
    assert error is not None and error.code == "unexpected_token_email"


@pytest.mark.asyncio
async def test_worker_rejects_subject_mismatch(
    monkeypatch: pytest.MonkeyPatch,
    local_google_certs: crypt.RSASigner,
) -> None:
    """同名でもuniqueIdが違うサービスアカウントを拒否する。"""
    error = await _verify(
        monkeypatch,
        local_google_certs,
        sub="987654321098765432109",
    )
    assert error is not None and error.code == "unexpected_token_subject"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "email_verified",
    [False, None, "true"],
)
async def test_worker_rejects_non_boolean_verified_email(
    monkeypatch: pytest.MonkeyPatch,
    local_google_certs: crypt.RSASigner,
    email_verified: Any,
) -> None:
    """email_verifiedは真偽値trueだけを許可する。"""
    error = await _verify(
        monkeypatch,
        local_google_certs,
        email_verified=email_verified,
    )
    assert error is not None and error.code == "email_not_verified"


@pytest.mark.asyncio
async def test_worker_rejects_disabled_or_incomplete_configuration(
    monkeypatch: pytest.MonkeyPatch,
    local_google_certs: crypt.RSASigner,
) -> None:
    """無効設定・認証設定欠損では署名検証以前に拒否する。"""
    disabled = await _verify(
        monkeypatch,
        local_google_certs,
        line_tasks_enabled=False,
    )
    assert disabled is not None and disabled.code == "worker_disabled"

    missing_subject = await _verify(
        monkeypatch,
        local_google_certs,
        line_tasks_invoker_subject="",
    )
    assert missing_subject is not None
    assert missing_subject.code == "worker_identity_not_configured"


def test_queue_configuration_requires_invoker_subject(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """subject未設定ではキュー投入を有効化しない。"""
    _settings(monkeypatch, line_tasks_invoker_subject="")
    assert is_line_tasks_queue_configured() is False
    with pytest.raises(RuntimeError, match="line_tasks_enabled_but_not_configured"):
        validate_line_tasks_configuration()


def test_queue_configuration_accepts_complete_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """全設定が揃っていれば起動検査を通過する。"""
    _settings(monkeypatch)
    assert is_line_tasks_queue_configured() is True
    validate_line_tasks_configuration()

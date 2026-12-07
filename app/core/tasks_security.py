"""LINE Webhookワーカー用のOIDCトークン検証。

Cloud TasksはOIDCトークンを Authorization: Bearer ヘッダーで送信する。
署名・issuer・audienceを検証した後、許可サービスアカウントのemailと
uniqueId（sub）を設定値へ完全一致させる。Google公開鍵はプロセス内で
キャッシュする。
"""

import logging
import time
from typing import Any, Dict

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

GOOGLE_OAUTH_CERTS_URL = "https://www.googleapis.com/oauth2/v1/certs"
GOOGLE_ID_TOKEN_ISSUERS = ("accounts.google.com", "https://accounts.google.com")
_CERTS_CACHE_TTL_SECONDS = 600.0

_certs_cache: Dict[str, Any] = {}
_certs_cached_at: float = 0.0


class LineWorkerAuthError(Exception):
    """ワーカー呼び出しの認証失敗。code属性で失敗理由を表す。"""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


async def _fetch_google_oauth_certs(force: bool = False) -> Dict[str, Any]:
    """Google OAuth IDトークン検証用公開鍵（PEM形式）を取得し、キャッシュする。"""
    global _certs_cache, _certs_cached_at
    if (
        not force
        and _certs_cache
        and time.monotonic() - _certs_cached_at < _CERTS_CACHE_TTL_SECONDS
    ):
        return _certs_cache
    async with httpx.AsyncClient() as client:
        response = await client.get(GOOGLE_OAUTH_CERTS_URL)
        response.raise_for_status()
        _certs_cache = response.json() or {}
    _certs_cached_at = time.monotonic()
    return _certs_cache


async def verify_line_worker_token(authorization: str) -> None:
    """Cloud Tasks発行OIDCトークンを検証する。失敗時はLineWorkerAuthError。"""
    from google.auth import jwt as google_jwt

    if not authorization.lower().startswith("bearer "):
        raise LineWorkerAuthError("missing_bearer_token")
    token = authorization[7:].strip()
    if not token:
        raise LineWorkerAuthError("missing_bearer_token")

    audience = settings.line_tasks_audience.strip()
    expected_email = settings.line_tasks_invoker_service_account.strip()
    expected_subject = settings.line_tasks_invoker_subject.strip()
    if not settings.line_tasks_enabled:
        raise LineWorkerAuthError("worker_disabled")
    if not audience or not expected_email or not expected_subject:
        raise LineWorkerAuthError("worker_identity_not_configured")

    payload = None
    certs = await _fetch_google_oauth_certs()
    try:
        payload = google_jwt.decode(
            token,
            certs=certs,
            verify=True,
            audience=audience,
        )
    except Exception:
        # 公開鍵ローテーション直後の未知kidに備えて一度だけ鍵を更新し再試行する。
        certs = await _fetch_google_oauth_certs(force=True)
        try:
            payload = google_jwt.decode(
                token,
                certs=certs,
                verify=True,
                audience=audience,
            )
        except Exception as exc:
            logger.warning(
                "LINE worker token decode failed: error_type=%s",
                type(exc).__name__,
            )
            raise LineWorkerAuthError("invalid_worker_token") from exc

    if payload.get("iss") not in GOOGLE_ID_TOKEN_ISSUERS:
        raise LineWorkerAuthError("invalid_id_token_issuer")

    if payload.get("email") != expected_email:
        raise LineWorkerAuthError("unexpected_token_email")
    if payload.get("email_verified") is not True:
        raise LineWorkerAuthError("email_not_verified")
    if payload.get("sub") != expected_subject:
        raise LineWorkerAuthError("unexpected_token_subject")

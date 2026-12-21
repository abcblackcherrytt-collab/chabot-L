"""
LINE Login エンドポイント
LINE Login v2.1（OIDC準拠）によるユーザー認証を提供します。
"""

import logging
import base64
import hashlib
import secrets
import urllib.parse
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.auth_cookies import set_refresh_token_cookie
from app.core.config import settings
from app.core.rate_limit import RateLimiter, client_ip
from app.core.security import verify_line_id_token
from app.services.firestore_auth_service import FirestoreAuthService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/line", tags=["LINE Auth"])

LINE_AUTH_URL = "https://access.line.me/oauth2/v2.1/authorize"
LINE_TOKEN_URL = "https://api.line.me/oauth2/v2.1/token"
LOGIN_RETURN_COOKIE_NAME = "line_login_return_to"

# 認証導線の簡易IPレート制限（インスタンス単位・60秒に10回まで）。
_login_rate_limiter = RateLimiter(max_requests=10, window_seconds=60)


def _enforce_login_rate_limit(request: Request) -> None:
    """LINE Login導線への短時間集中アクセスを抑える。"""
    _login_rate_limiter.check(client_ip(request))


def _allowed_return_to(return_to: Optional[str]) -> Optional[str]:
    """ログイン後遷移先として、管理対象の相対URLだけを許可する。"""
    allowed_prefix = f"/api/{settings.api_version}/subscription/checkout/"
    manage_page = f"/api/{settings.api_version}/subscription/manage"
    invite_complete = f"/api/{settings.api_version}/invite/complete"
    if return_to and (
        return_to.startswith(allowed_prefix)
        or return_to == manage_page
        or return_to == invite_complete
    ):
        return return_to
    return None


@router.get("")
async def line_login(
    request: Request,
    return_to: Optional[str] = None,
    _: None = Depends(_enforce_login_rate_limit),
) -> RedirectResponse:
    """
    LINE Login 認証ページにリダイレクトします

    CSRF 対策の state パラメータと
    リプレイ攻撃対策の nonce パラメータを生成します。

    Returns:
        LINE 認証ページへのリダイレクト
    """
    # state パラメータ生成（CSRF対策）
    state = secrets.token_urlsafe(32)
    # nonce パラメータ生成（リプレイ攻撃対策）
    nonce = secrets.token_urlsafe(32)

    # PKCE code_verifier / code_challenge 生成
    code_verifier = secrets.token_urlsafe(64)
    code_challenge = base64.urlsafe_b64encode(
        hashlib.sha256(code_verifier.encode("ascii")).digest()
    ).rstrip(b"=").decode("ascii")

    params = {
        "response_type": "code",
        "client_id": settings.line_login_channel_id,
        "redirect_uri": settings.line_login_callback_url,
        "state": state,
        "scope": "profile openid email",
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }

    auth_url = f"{LINE_AUTH_URL}?{urllib.parse.urlencode(params)}"

    logger.info("Redirecting to LINE Login")

    response = RedirectResponse(url=auth_url, status_code=303)

    # state と code_verifier をCookieに保存（HttpOnly + Secure）
    response.set_cookie(
        key="line_login_state",
        value=state,
        httponly=True,
        secure=not settings.debug,
        samesite="lax",
        max_age=600,  # 10分
    )
    response.set_cookie(
        key="line_code_verifier",
        value=code_verifier,
        httponly=True,
        secure=not settings.debug,
        samesite="lax",
        max_age=600,
    )
    response.set_cookie(
        key="line_login_nonce",
        value=nonce,
        httponly=True,
        secure=not settings.debug,
        samesite="lax",
        max_age=600,
    )
    safe_return_to = _allowed_return_to(return_to)
    if safe_return_to:
        response.set_cookie(
            key=LOGIN_RETURN_COOKIE_NAME,
            value=safe_return_to,
            path=f"/api/{settings.api_version}/auth",
            httponly=True,
            secure=not settings.debug,
            samesite="lax",
            max_age=600,
        )

    return response


@router.get("/callback")
async def line_login_callback(
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    error_description: Optional[str] = None,
    _: None = Depends(_enforce_login_rate_limit),
):
    """
    LINE Login コールバックを処理します

    認可コードをアクセストークンに交換し、
    ID トークンからユーザー情報を取得して JWT を発行します。

    Args:
        code: 認可コード
        state: CSRF対策のstateパラメータ
        error: エラーコード
        error_description: エラー説明

    Returns:
        認証結果（JWT アクセストークン・リフレッシュトークン）
    """
    # エラーレスポンスの処理
    if error:
        logger.warning("LINE Login was rejected by the identity provider")
        raise HTTPException(
            status_code=400,
            detail="LINE Login failed",
        )

    # 必須パラメータの確認
    if not code or not state:
        raise HTTPException(
            status_code=400,
            detail="Missing authorization code or state parameter",
        )

    # state 検証（CSRF対策）
    cookie_state = request.cookies.get("line_login_state")
    if not cookie_state or cookie_state != state:
        logger.warning("State mismatch in LINE Login callback")
        raise HTTPException(
            status_code=401,
            detail="Invalid state parameter (possible CSRF attack)",
        )

    # 認可コードをトークンに交換
    import httpx

    code_verifier = request.cookies.get("line_code_verifier", "")

    token_data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": settings.line_login_callback_url,
        "client_id": settings.line_login_channel_id,
        "client_secret": settings.line_login_channel_secret,
    }

    if code_verifier:
        token_data["code_verifier"] = code_verifier

    async with httpx.AsyncClient() as http_client:
        token_response = await http_client.post(
            LINE_TOKEN_URL,
            data=token_data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

    if token_response.status_code != 200:
        logger.error(
            f"LINE token exchange failed: {token_response.status_code}"
        )
        raise HTTPException(
            status_code=401,
            detail="Failed to exchange authorization code for token",
        )

    token_json = token_response.json()
    id_token = token_json.get("id_token", "")

    # ID トークン検証
    expected_nonce = request.cookies.get("line_login_nonce", "")
    if not expected_nonce:
        raise HTTPException(
            status_code=401,
            detail="Expired or invalid nonce",
        )

    id_payload = await verify_line_id_token(
        id_token=id_token,
        channel_id=settings.line_login_channel_id,
        nonce=expected_nonce,
    )

    if not id_payload:
        raise HTTPException(
            status_code=401,
            detail="ID token verification failed",
        )

    # nonce 検証（リプレイ攻撃対策）
    received_nonce = id_payload.get("nonce", "")
    if received_nonce != expected_nonce:
        logger.warning("Nonce mismatch in ID token")
        raise HTTPException(
            status_code=401,
            detail="Nonce verification failed (possible replay attack)",
        )

    # ユーザー情報取得
    line_user_id = id_payload.get("sub", "")
    display_name = id_payload.get("name", "")
    email = id_payload.get("email", f"line_{line_user_id}@chabot.local")

    if not line_user_id:
        raise HTTPException(
            status_code=400,
            detail="Missing LINE user ID in ID token",
        )

    logger.info("LINE Login succeeded")

    auth_service = FirestoreAuthService()
    user = await auth_service.user_repository.find_by_line_user_id(line_user_id)
    if user is None:
        user = await auth_service.user_repository.create_line_user(
            line_user_id=line_user_id,
            display_name=display_name,
            email=email,
        )
    elif not user.get("is_active", False):
        raise HTTPException(status_code=403, detail="User account is inactive")

    tokens = await auth_service.issue_tokens(user, line_user_id)

    return_to = _allowed_return_to(request.cookies.get(LOGIN_RETURN_COOKIE_NAME))
    if return_to:
        response = RedirectResponse(url=return_to, status_code=303)
    else:
        response = HTMLResponse(
            content=(
                "<!doctype html><html lang='ja'><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                "<title>ログイン完了</title>"
                "<body style='font-family:sans-serif;max-width:36rem;"
                "margin:4rem auto;padding:1rem'>"
                "<h1>LINEログインが完了しました</h1>"
                "<p>決済へ進むには、LINEのプラン登録リンクをもう一度開いてください。</p>"
                "<p>再ログインは不要です。</p></body></html>"
            ),
            headers={"Cache-Control": "no-store"},
        )
    set_refresh_token_cookie(response, tokens["refresh_token"])
    response.delete_cookie("line_login_state", path="/")
    response.delete_cookie("line_code_verifier", path="/")
    response.delete_cookie("line_login_nonce", path="/")
    response.delete_cookie(
        LOGIN_RETURN_COOKIE_NAME,
        path=f"/api/{settings.api_version}/auth",
    )
    return response

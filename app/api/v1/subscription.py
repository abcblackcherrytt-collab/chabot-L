"""
サブスクリプション管理エンドポイント

Stripe Checkoutとサブスクリプション管理のAPIエンドポイントを提供します。
"""

import html
import logging
import urllib.parse
from typing import Annotated, Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

from app.core.auth_cookies import (
    REFRESH_TOKEN_COOKIE_NAME,
    set_refresh_token_cookie,
)
from app.core.config import settings
from app.core.pricing import (
    PLANS,
    get_plan_config,
    is_stripe_plan_usable,
    resolve_effective_plan,
    validate_plan_availability,
)
from app.core.security import decode_token
from app.clients.stripe import StripeError
from app.repositories.firestore_user_repository import FirestoreUserRepository
from app.services.firestore_auth_service import FirestoreAuthService
from app.services.subscription_service import (
    CheckoutInProgressError,
    ExistingSubscriptionError,
    SubscriptionService,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/subscription", tags=["subscription"])


# 選択画面に表示するプラン情報。金額はStripe側のPrice設定と合わせて運用する。
PLAN_SELECTION_CSS = """
  :root { color-scheme: light; font-family: -apple-system,BlinkMacSystemFont,'Hiragino Sans',sans-serif; }
  * { box-sizing: border-box; }
  body { margin: 0; min-height: 100vh; background: #f5f7fb; color: #172033; }
  main { width: min(100% - 32px, 720px); margin: 0 auto; padding: 40px 0 32px; }
  .eyebrow { margin: 0 0 10px; color: #4967c5; font-size: .78rem; font-weight: 700; letter-spacing: .14em; }
  h1 { margin: 0; font-size: clamp(1.8rem, 7vw, 2.5rem); letter-spacing: -.04em; }
  .lead { margin: 14px 0 28px; color: #5d6880; line-height: 1.7; }
  .current-plan { margin: 16px 0 0; padding: 12px 16px; border: 1px solid #d5def3; border-radius: 12px; background: #edf1fc; color: #414c68; font-size: .9rem; font-weight: 600; }
  .current-plan strong { color: #172033; }
  .plans { display: grid; gap: 14px; }
  .plan { position: relative; display: block; padding: 22px; border: 1px solid #dce2ef; border-radius: 18px; background: #fff; color: inherit; text-decoration: none; box-shadow: 0 8px 24px rgba(32,48,88,.06); transition: transform .15s, box-shadow .15s; }
  .plan:hover { transform: translateY(-2px); box-shadow: 0 12px 30px rgba(32,48,88,.13); }
  .plan:focus-visible { outline: 3px solid #172033; outline-offset: 3px; box-shadow: 0 12px 30px rgba(32,48,88,.13); }
  .plan.pro { border: 2px solid #536bd0; padding: 21px; }
  .badge { position: absolute; top: -12px; right: 18px; padding: 5px 10px; border-radius: 99px; background: #536bd0; color: #fff; font-size: .72rem; font-weight: 700; }
  .plan.current { border: 2px dashed #b7c1da; background: #f6f8fc; box-shadow: none; cursor: default; }
  .plan.current:hover { transform: none; box-shadow: none; }
  .badge-current { background: #276749; }
  .plan-head { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
  h2 { margin: 0; font-size: 1.2rem; }
  .price { margin: 14px 0 4px; font-size: 1.65rem; font-weight: 800; letter-spacing: -.04em; }
  .price small { color: #68738a; font-size: .78rem; font-weight: 500; letter-spacing: 0; }
  .limit { margin: 0; color: #536bd0; font-size: .9rem; font-weight: 700; }
  ul { display: grid; gap: 8px; margin: 18px 0 0; padding: 0; list-style: none; color: #59647b; font-size: .88rem; line-height: 1.45; }
  li::before { content: '✓'; margin-right: 8px; color: #536bd0; font-weight: 800; }
  .arrow { float: right; color: #536bd0; font-size: 1.4rem; }
  .note { margin: 24px 2px 0; color: #778197; font-size: .78rem; line-height: 1.7; }
  .note strong { color: #59647b; }
  .manage-box { margin: 22px 0 0; padding: 18px 22px; border: 1px solid #d5def3; border-radius: 16px; background: #fff; }
  .manage-box h2 { font-size: 1rem; }
  .manage-box p { margin: 8px 0 14px; color: #59647b; font-size: .86rem; line-height: 1.6; }
  .manage-box a { display: inline-block; padding: 10px 16px; border-radius: 10px; background: #172033; color: #fff; font-size: .86rem; font-weight: 700; text-decoration: none; }
  @media (prefers-reduced-motion: reduce) { .plan { transition: none; } .plan:hover { transform: none; } }
  @media (min-width: 620px) { .plans { grid-template-columns: 1fr 1fr; } }
"""


PLAN_SELECTION_TEMPLATE = """<!doctype html>
<html lang='ja'>
<head>
<meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<title>プランを選択 | Chabot</title>
<link rel='stylesheet' href='/api/v1/subscription/select.css'>
</head>
<body><main>
  <p class='eyebrow'>CHABOT SUBSCRIPTION</p>
  <h1>あなたに合うプランを選ぶ</h1>
{current_plan_banner}
  <p class='lead'>専門的な回答を、必要な量に合わせて。登録後はStripeの安全な決済ページへ進みます。</p>
  <section class='plans' aria-label='プラン一覧'>
{basic_card}
{pro_card}
  </section>
{manage_section}
  <p class='note'><strong>お申し込みについて</strong><br>ボタンを押すとLINEログイン後、Stripeの決済ページへ移動します。プランの変更・解約はいつでも行えます。</p>
</main></body></html>"""


# 選択画面に表示するカード情報。金額はStripe側のPrice設定と合わせて運用する。
PLAN_SELECTION_CARDS: Dict[str, Dict[str, Any]] = {
    "basic": {
        "title": "ベーシックプラン",
        "price": "499円",
        "limit": "1日 100問まで",
        "features": ("有料コーパスによる詳しい回答", "日々の学習・業務におすすめ"),
        "promo_badge": "",
    },
    "pro": {
        "title": "プロプラン",
        "price": "999円",
        "limit": "1日 500問まで",
        "features": ("有料コーパスによる詳しい回答", "質問数が多い方におすすめ"),
        "promo_badge": "<span class='badge'>たくさん使う方へ</span>",
    },
}


def _plan_selection_card(
    plan: str,
    *,
    is_current: bool,
    has_paid_contract: bool = False,
) -> str:
    """プラン選択画面のカードHTMLを組み立てる。

    現在登録中のプランはリンクを持たない選択不可カードとして描画する。
    """
    card = PLAN_SELECTION_CARDS[plan]
    extra_class = " pro" if plan == "pro" else ""
    features = "".join(f"<li>{feature}</li>" for feature in card["features"])
    if is_current:
        badge = "      <span class='badge badge-current'>ご利用中のプラン</span>\n"
        return (
            f"    <div class='plan{extra_class} current' aria-disabled='true'>\n"
            f"{badge}"
            f"      <div class='plan-head'><h2>{card['title']}</h2></div>\n"
            f"      <p class='price'>{card['price']} <small>/ 月（税込）</small></p>\n"
            f"      <p class='limit'>{card['limit']}</p>\n"
            f"      <ul>{features}</ul>\n"
            f"    </div>"
        )
    promo_badge = f"      {card['promo_badge']}\n" if card["promo_badge"] else ""
    href = (
        "/api/v1/subscription/manage"
        if has_paid_contract
        else f"/api/v1/subscription/checkout/{plan}"
    )
    return (
        f"    <a class='plan{extra_class}' href='{href}'>\n"
        f"{promo_badge}"
        f"      <div class='plan-head'><h2>{card['title']}</h2>"
        "<span class='arrow' aria-hidden='true'>→</span></div>\n"
        f"      <p class='price'>{card['price']} <small>/ 月（税込）</small></p>\n"
        f"      <p class='limit'>{card['limit']}</p>\n"
        f"      <ul>{features}</ul>\n"
        f"    </a>"
    )


def _current_plan_banner(current_plan: str) -> str:
    """ログイン済みユーザーの現在プラン表示を組み立てる。"""
    plan_name = PLANS.get(current_plan, {}).get("name", current_plan)
    return (
        "  <p class='current-plan'>現在のプラン：<strong>"
        f"{html.escape(plan_name, quote=False)}</strong></p>"
    )


def _manage_section(has_paid_contract: bool) -> str:
    """既存契約ユーザー用の契約管理リンクを組み立てる。"""
    if not has_paid_contract:
        return ""
    return (
        "  <section class='manage-box' aria-label='契約管理'>\n"
        "    <h2>お支払い方法・解約の管理</h2>\n"
        "    <p>カード変更・請求先の確認・プラン変更・解約はStripeの契約管理画面から行えます。</p>\n"
        "    <a href='/api/v1/subscription/manage'>契約管理画面を開く</a>\n"
        "  </section>"
    )


def _render_plan_selection_page(
    current_plan: str | None,
    *,
    has_paid_contract: bool = False,
) -> str:
    """現在プランの有無に応じてプラン選択画面のHTMLを組み立てる。"""
    banner = _current_plan_banner(current_plan) if current_plan else ""
    return PLAN_SELECTION_TEMPLATE.format(
        current_plan_banner=banner,
        basic_card=_plan_selection_card(
            "basic",
            is_current=current_plan == "basic",
            has_paid_contract=has_paid_contract,
        ),
        pro_card=_plan_selection_card(
            "pro",
            is_current=current_plan == "pro",
            has_paid_contract=has_paid_contract,
        ),
        manage_section=_manage_section(has_paid_contract),
    )


# ========== 依存性注入 ==========

def get_subscription_service() -> SubscriptionService:
    """サブスクリプションサービスの依存性"""
    return SubscriptionService()


# ========== Pydanticスキーマ ==========

class CheckoutRequest(BaseModel):
    """Checkoutセッション作成リクエスト"""

    plan: str = Field(..., description="プラン名（basic, pro）")


class CheckoutResponse(BaseModel):
    """Checkoutセッション作成レスポンス"""

    checkout_url: str = Field(..., description="Stripe Checkout URL")
    plan: str = Field(..., description="プラン名")


class SubscriptionStatusResponse(BaseModel):
    """サブスクリプションステータスレスポンス"""

    status: str = Field(..., description="サブスクリプションステータス")
    plan: str | None = Field(None, description="プラン名")
    subscription_id: str | None = Field(None, description="StripeサブスクリプションID")
    current_period_end: int | str | None = Field(None, description="現在の期間終了日")
    cancel_at_period_end: bool | None = Field(
        None, description="期間末での解約予約状態"
    )
    monthly_limit: int | None = Field(None, description="月次メッセージ制限")


class PlanInfoResponse(BaseModel):
    """プラン情報レスポンス"""

    plans: dict = Field(..., description="利用可能なプラン情報")


# ========== エンドポイント ==========


def _checkout_login_url(plan: str) -> str:
    """Checkoutへ戻る相対URLを付けたLINE Login URLを返す。"""
    return_to = f"/api/{settings.api_version}/subscription/checkout/{plan}"
    query = urllib.parse.urlencode({"return_to": return_to})
    return f"/api/{settings.api_version}/auth/line?{query}"


def _manage_login_url() -> str:
    """契約管理へ戻るLINE Login URLを返す。"""
    return_to = f"/api/{settings.api_version}/subscription/manage"
    query = urllib.parse.urlencode({"return_to": return_to})
    return f"/api/{settings.api_version}/auth/line?{query}"


async def _authenticated_user(request: Request) -> tuple[str, str]:
    """Refresh Cookieをローテーションし、認証ユーザーIDと新Tokenを返す。"""
    refresh_token = request.cookies.get(REFRESH_TOKEN_COOKIE_NAME)
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="LINE Login is required",
        )

    tokens = await FirestoreAuthService().authenticate_refresh(refresh_token)
    access_payload = decode_token(tokens["access_token"]) if tokens else None
    user_id = access_payload.get("sub") if access_payload else None
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="LINE Login session is invalid or expired",
        )
    return user_id, tokens["refresh_token"]


def _validate_checkout_url(checkout_url: str) -> None:
    """Stripe公式Checkoutホスト以外へのリダイレクトを拒否する。"""
    parsed_checkout_url = urllib.parse.urlparse(checkout_url)
    if (
        parsed_checkout_url.scheme != "https"
        or parsed_checkout_url.hostname != "checkout.stripe.com"
    ):
        logger.error("Rejected unexpected Checkout URL host")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Invalid checkout destination",
        )


def _validate_portal_url(portal_url: str) -> None:
    """Stripe公式Customer Portalホスト以外への遷移を拒否する。"""
    parsed = urllib.parse.urlparse(portal_url)
    if parsed.scheme != "https" or parsed.hostname != "billing.stripe.com":
        logger.error("Rejected unexpected Customer Portal URL host")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Invalid billing portal destination",
        )


@router.get("/checkout/{plan}", response_model=None)
async def redirect_to_checkout(
    plan: str,
    request: Request,
    subscription_service: Annotated[SubscriptionService, Depends(get_subscription_service)],
) -> RedirectResponse | HTMLResponse:
    """LINEの登録リンクから認証済みStripe Checkoutへリダイレクトする。"""
    if plan not in {"basic", "pro"}:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Unknown subscription plan",
        )

    plan_config = get_plan_config(plan)
    if not plan_config.get("price_id"):
        return HTMLResponse(
            content=(
                "<!doctype html><html lang='ja'><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                "<title>決済準備中</title>"
                "<body style='font-family:sans-serif;max-width:36rem;margin:4rem auto;padding:1rem'>"
                "<h1>決済ページを準備中です</h1>"
                "<p>プラン登録の受付開始まで、もうしばらくお待ちください。</p>"
                "</body></html>"
            ),
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            headers={"Cache-Control": "no-store"},
        )

    refresh_token = request.cookies.get(REFRESH_TOKEN_COOKIE_NAME)
    if not refresh_token:
        return RedirectResponse(url=_checkout_login_url(plan), status_code=303)

    tokens = await FirestoreAuthService().authenticate_refresh(refresh_token)
    if not tokens:
        return RedirectResponse(url=_checkout_login_url(plan), status_code=303)

    access_payload = decode_token(tokens["access_token"])
    user_id = access_payload.get("sub") if access_payload else None
    if not user_id:
        return RedirectResponse(url=_checkout_login_url(plan), status_code=303)

    try:
        checkout_url = await subscription_service.create_checkout_session(
            user_id=user_id,
            plan=plan,
        )
    except ExistingSubscriptionError:
        logger.info("Redirecting existing subscriber to Customer Portal")
        response = RedirectResponse(url="/api/v1/subscription/manage", status_code=303)
        set_refresh_token_cookie(response, tokens["refresh_token"])
        return response
    except CheckoutInProgressError:
        response = HTMLResponse(
            content="決済手続きを準備しています。しばらくしてからもう一度お試しください。",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            headers={"Cache-Control": "no-store"},
        )
        set_refresh_token_cookie(response, tokens["refresh_token"])
        return response
    except (ValueError, StripeError) as exc:
        logger.warning(
            "Checkout could not start for plan=%s: error_type=%s",
            plan,
            type(exc).__name__,
        )
        response = HTMLResponse(
            content="決済ページを準備中です。しばらくしてからもう一度お試しください。",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            headers={"Cache-Control": "no-store"},
        )
        set_refresh_token_cookie(response, tokens["refresh_token"])
        return response

    _validate_checkout_url(checkout_url)

    response = RedirectResponse(url=checkout_url, status_code=303)
    set_refresh_token_cookie(response, tokens["refresh_token"])
    return response


@router.get("/manage", response_model=None)
async def manage_subscription(
    request: Request,
    subscription_service: Annotated[SubscriptionService, Depends(get_subscription_service)],
) -> RedirectResponse | HTMLResponse:
    """リッチメニューから本人用Stripe Customer Portalへ遷移する。"""
    refresh_token = request.cookies.get(REFRESH_TOKEN_COOKIE_NAME)
    if not refresh_token:
        return RedirectResponse(url=_manage_login_url(), status_code=303)

    tokens = await FirestoreAuthService().authenticate_refresh(refresh_token)
    if not tokens:
        return RedirectResponse(url=_manage_login_url(), status_code=303)
    access_payload = decode_token(tokens["access_token"])
    user_id = access_payload.get("sub") if access_payload else None
    if not user_id:
        return RedirectResponse(url=_manage_login_url(), status_code=303)

    try:
        portal_url = await subscription_service.create_portal_session(user_id)
    except ValueError:
        response = HTMLResponse(
            content=(
                "<!doctype html><html lang='ja'><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                "<title>契約管理 | Chabot</title>"
                "<body style='font-family:sans-serif;max-width:36rem;margin:4rem auto;"
                "padding:1rem'><h1>現在管理中の契約はありません</h1>"
                "<p>サービス提供による利用権限の場合は請求情報の管理は不要です。</p>"
                "<p><a href='/api/v1/subscription/select'>プランを選ぶ</a></p></body></html>"
            ),
            status_code=status.HTTP_200_OK,
            headers={"Cache-Control": "no-store"},
        )
        set_refresh_token_cookie(response, tokens["refresh_token"])
        return response
    except StripeError:
        response = HTMLResponse(
            content="契約管理ページを準備中です。しばらくしてからもう一度お試しください。",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            headers={"Cache-Control": "no-store"},
        )
        set_refresh_token_cookie(response, tokens["refresh_token"])
        return response

    _validate_portal_url(portal_url)
    response = RedirectResponse(url=portal_url, status_code=303)
    set_refresh_token_cookie(response, tokens["refresh_token"])
    return response


@router.get("/select", response_class=HTMLResponse)
async def select_plan(request: Request) -> HTMLResponse:
    """リッチメニューから遷移する、basic/proのプラン選択画面を表示する。

    保存済みLINE Loginセッションがある場合は現在のプランを表示し、
    登録中の同一プランを選択不可カードとして描画する。セッションがない・
    無効な場合は従来どおり全プランを選択できる画面を返す。
    """
    current_plan: str | None = None
    rotated_refresh_token: str | None = None
    user: Dict[str, Any] | None = None
    refresh_token = request.cookies.get(REFRESH_TOKEN_COOKIE_NAME)
    if refresh_token:
        try:
            tokens = await FirestoreAuthService().authenticate_refresh(refresh_token)
            if tokens:
                # ローテーション成功で旧Tokenは失効するため、必ず新Tokenを載せ替える。
                rotated_refresh_token = tokens["refresh_token"]
                access_payload = decode_token(tokens["access_token"])
                user_id = access_payload.get("sub") if access_payload else None
                if user_id:
                    user = await FirestoreUserRepository().find_by_id(user_id)
                    if user:
                        current_plan = resolve_effective_plan(user)
        except Exception as exc:
            logger.warning(
                "Plan selection current-plan lookup failed: error_type=%s",
                type(exc).__name__,
            )
            current_plan = None

    response = HTMLResponse(
        content=_render_plan_selection_page(
            current_plan,
            has_paid_contract=is_stripe_plan_usable(user) if user else False,
        ),
        headers={"Cache-Control": "no-store"},
    )
    if rotated_refresh_token:
        set_refresh_token_cookie(response, rotated_refresh_token)
    return response


@router.get("/select.css")
async def plan_selection_stylesheet() -> Response:
    """CSP準拠でプラン選択画面のスタイルを同一オリジン配信する。"""
    return Response(
        content=PLAN_SELECTION_CSS,
        media_type="text/css",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/success", response_class=HTMLResponse)
async def checkout_success() -> HTMLResponse:
    """Stripe Checkout完了後の案内を表示する。"""
    return HTMLResponse(
        "<!doctype html><html lang='ja'><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>登録受け付け完了</title><body style='font-family:sans-serif;"
        "max-width:36rem;margin:4rem auto;padding:1rem'>"
        "<h1>プラン登録を受け付けました</h1>"
        "<p>契約状態の反映には少し時間がかかる場合があります。しばらく経っても"
        "有料プランへ切り替わらない場合は、契約管理画面でご確認ください。</p>"
        "</body></html>"
    )


@router.get("/cancel", response_class=HTMLResponse)
async def checkout_cancel() -> HTMLResponse:
    """Stripe Checkoutキャンセル後の案内を表示する。"""
    return HTMLResponse(
        "<!doctype html><html lang='ja'><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>登録キャンセル</title><body style='font-family:sans-serif;max-width:36rem;"
        "margin:4rem auto;padding:1rem'><h1>プラン登録をキャンセルしました</h1>"
        "<p>決済は行われていません。LINEへ戻ってください。</p></body></html>"
    )


@router.get("/portal-return", response_class=HTMLResponse)
async def customer_portal_return() -> HTMLResponse:
    """Customer Portalから戻ったときの案内を表示する。"""
    return HTMLResponse(
        "<!doctype html><html lang='ja'><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>契約管理完了 | Chabot</title><body style='font-family:sans-serif;"
        "max-width:36rem;margin:4rem auto;padding:1rem'><h1>契約管理を終了しました</h1>"
        "<p>変更内容はStripeで受け付けられています。反映まで少し時間がかかる場合があります。</p>"
        "<p><a href='/api/v1/subscription/select'>プラン選択へ戻る</a></p></body></html>",
        headers={"Cache-Control": "no-store"},
    )

@router.post("/checkout/create", response_model=CheckoutResponse)
async def create_checkout_session(
    payload: CheckoutRequest,
    request: Request,
    response: Response,
    subscription_service: Annotated[SubscriptionService, Depends(get_subscription_service)],
) -> CheckoutResponse:
    """
    Stripe Checkoutセッションを作成

    認証済みユーザーが指定プランのサブスクリプション登録を行うための
    Checkout URLを生成します。

    Args:
        request: Checkoutリクエスト（プラン名）
        subscription_service: サブスクリプションサービス

    Returns:
        Checkoutレスポンス（Checkout URL）

    Raises:
        HTTPException: バリデーションエラー、Stripeエラーの場合
    """
    try:
        user_id, rotated_refresh_token = await _authenticated_user(request)
        plan = payload.plan

        # プランバリデーション
        if not validate_plan_availability(plan):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid or unavailable plan: {plan}"
            )

        # Checkoutセッション作成
        checkout_url = await subscription_service.create_checkout_session(
            user_id=user_id,
            plan=plan,
        )
        _validate_checkout_url(checkout_url)
        set_refresh_token_cookie(response, rotated_refresh_token)

        logger.info(f"Created checkout session for plan {plan}")

        return CheckoutResponse(
            checkout_url=checkout_url,
            plan=plan,
        )

    except HTTPException:
        raise
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid checkout request",
        )
    except ExistingSubscriptionError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active subscription already exists",
            headers={"Location": "/api/v1/subscription/manage"},
        )
    except CheckoutInProgressError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A checkout session is already being prepared",
        )
    except Exception as exc:
        logger.error(
            "Error creating checkout session: error_type=%s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Checkout session creation failed",
        )


@router.get("/plans", response_model=PlanInfoResponse)
async def get_available_plans() -> PlanInfoResponse:
    """
    利用可能なプラン情報を取得

    Returns:
        プラン情報レスポンス
    """
    try:
        plans_info = {}

        for plan_name in ["free", "basic", "pro"]:
            try:
                plan_config = get_plan_config(plan_name)
                plans_info[plan_name] = {
                    "name": plan_config["name"],
                    "monthly_limit": plan_config["monthly_limit"],
                    "available": validate_plan_availability(plan_name),
                }
            except ValueError:
                plans_info[plan_name] = {
                    "name": "Unknown",
                    "monthly_limit": 0,
                    "available": False,
                }

        return PlanInfoResponse(plans=plans_info)

    except Exception as exc:
        logger.error(
            "Error getting plan info: error_type=%s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get plan information",
        )


@router.get("/status", response_model=SubscriptionStatusResponse)
async def get_subscription_status(
    request: Request,
    response: Response,
    subscription_service: Annotated[SubscriptionService, Depends(get_subscription_service)],
) -> SubscriptionStatusResponse:
    """
    ユーザーのサブスクリプションステータスを取得

    Returns:
        サブスクリプションステータスレスポンス

    Raises:
        HTTPException: ステータス取得エラーの場合
    """
    try:
        user_id, rotated_refresh_token = await _authenticated_user(request)

        # サブスクリプションステータス取得
        status_data = await subscription_service.get_user_subscription_status(
            user_id
        )

        logger.info(f"Retrieved subscription status: {status_data.get('status')}")
        set_refresh_token_cookie(response, rotated_refresh_token)

        return SubscriptionStatusResponse(**status_data)

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(
            "Error getting subscription status: error_type=%s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get subscription status",
        )

"""
設定管理モジュール
環境変数とアプリケーション設定を管理します。
"""

from typing import Dict, List
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """アプリケーション設定"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",  # 余分な環境変数を無視
        env_nested_delimiter="",  # 自動的なリスト変換を無効化
    )

    # アプリケーション設定
    app_name: str = "chabot"
    app_env: str = "development"
    debug: bool = True
    api_version: str = "v1"

    # 管理UIはIAP等の認証境界が完成するまで既定で無効にする。
    admin_ui_enabled: bool = False
    # 管理UI認証モード。"iap"（Cloud IAPアサーション検証）または "dev"（ローカル開発用）。
    admin_auth_mode: str = "iap"
    # IAPアサーションの期待audience（例: /projects/<番号>/apps/<プロジェクトID>）。
    admin_iap_audience: str = ""
    # devモードで管理者として認めるメールアドレス（カンマ区切り・debug=True時のみ有効）。
    admin_dev_emails: str = ""
    # run_iamモードで許容するIDトークンのaudience（カンマ区切り・サービスURL）。
    admin_run_iam_audiences: str = ""
    # 管理セッションの有効期間（秒）。
    admin_session_ttl_seconds: int = 3600
    # 無料登録URLの既定有効期間（時間）。
    admin_invite_default_ttl_hours: int = 72
    # クーポン発行・引き換えの一時停止フラグ。Falseの間は新規発行・引き換えを
    # サーバー側で拒否する。付与済みのplan_overrideには影響しない。
    coupon_enabled: bool = False

    # サーバー設定
    host: str = "0.0.0.0"
    port: int = 8000

    # データベース設定
    database_url: str = "postgresql+asyncpg://user:password@localhost:5432/chabot"

    # データベースバックエンド選択（移行用）
    # "firestore": Firestoreを使用（初期運用・無料）
    # "postgresql": Cloud SQLを使用（本番運用）
    database_backend: str = "firestore"

    # Firestore設定（database_backend="firestore"時使用）
    firestore_project_id: str = "takahashi-451312"
    firestore_database_id: str = "chabotline"

    # LINE WebhookのCloud Tasksキュー処理設定。
    # 有効時はLINE Webhookを即座に200応答し、回答処理をCloud Tasks経由の
    # ワーカーエンドポイントへ移す。Cloud Runのリクエストベース課金では
    # 応答後にCPUが制限されるため、処理中はHTTPリクエストを維持する。
    # Falseのときは従来どおりFastAPI BackgroundTasksで処理する。
    line_tasks_enabled: bool = False
    # Cloud Tasksキューのリージョンとキュー名（Cloud Runと同一プロジェクト）。
    line_tasks_queue_location: str = "asia-northeast1"
    line_tasks_queue_name: str = "line-webhook-events"
    # タスク発行先プロジェクトID（空ならFirestoreと同じプロジェクト）。
    line_tasks_project_id: str = ""
    # OIDCトークン署名用サービスアカウントと、ワーカー呼び出しのaudience
    # （本番はCloud RunサービスURL）。subjectはサービスアカウントのuniqueId。
    # 空の項目がある場合は無効扱いでインライン処理へフォールバックし、
    # ワーカーは認証設定不備として要求を拒否する。
    line_tasks_invoker_service_account: str = ""
    line_tasks_invoker_subject: str = ""
    line_tasks_audience: str = ""
    # 同一イベント重複排除用claimの有効期間（秒）。この時間を過ぎた
    # processing状態のclaimは再取得できる（ワーカークラッシュ時の自己回復用）。
    line_tasks_claim_ttl_seconds: int = 900

    # JWT認証設定（カンマ区切りの文字列で指定）
    jwt_secret_keys: str = "your-secret-key-here"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 15
    # LINE Bot利用者が登録導線で頻繁に再ログインしないためのローリング期間。
    jwt_refresh_token_expire_days: int = 30
    jwt_key_rotation_days: int = 90
    # セッション検証用の既定issuer/audience（JWTへ埋め込み、検証時に一致確認）。
    jwt_issuer: str = "chabot"
    jwt_audience: str = "chabot"
    # Refresh Tokenの残存期間がこの日数未満のときだけローテーションする。
    # 通常アクセスは検証のみでトークンを消費せず、並行アクセスでの
    # 更新競合と不必要な再ログインを防ぐ。
    jwt_refresh_rotate_days: int = 15

    # LINE Messaging API設定
    line_channel_secret: str = ""
    line_channel_access_token: str = ""
    line_api_base_url: str = "https://api.line.me"

    # LINE Login（OIDC）設定
    line_login_channel_id: str = ""
    line_login_channel_secret: str = ""
    line_login_callback_url: str = ""

    # Stripe設定
    # [Phase 2] Phase 1（現在）ではプレースホルダー値のまま起動（Stripe/DB 未接続で動作）。
    #   Phase 2 で本番値を Secret Manager から注入（todo.txt [C5][E5]）。
    stripe_secret_key: str = "sk_test_your-stripe-secret-key"
    stripe_webhook_secret: str = "whsec_your-webhook-secret"
    stripe_publishable_key: str = "pk_test_your-stripe-publishable-key"

    # サブスクリプション設定
    # メッセージ制限到達時に案内するサブスクリプション登録URL
    subscription_basic_url: str = "https://your-service.com/subscription/basic"
    subscription_pro_url: str = "https://your-service.com/subscription/pro"
    subscription_plan_selection_url: str = "https://your-service.com/subscription/select"

    # 公開Botの外部公開ベースURL（無料登録URLの組み立てに使用）。
    public_base_url: str = ""

    # Google Cloud Vertex AI設定
    # RAG Engine の GA リージョンは us-central1 / europe-west3 のみ（asia-northeast1 非対応）。
    # Cloud Run（asia-northeast1）からクロスリージョン呼び出しを行う。
    google_project_id: str = "your-project-id"
    google_location: str = "us-central1"
    # 回答生成のみGemini 3系エンドポイント（global）へ、RAGコーパスと分類はus-central1を維持する。
    google_generation_location: str = "global"
    # 重要: google_corpus_idがfree用、google_corpus_id_plan1が有料（basic/pro）用
    google_corpus_id: str = "your-free-corpus-id"  # freeプラン用コーパスID
    google_corpus_id_plan1: str = "your-paid-corpus-id"  # 有料プラン用コーパスID
    # グラウンディング応答生成モデル（Phase 2 でプラン別切替を想定）
    # gemini-3.5-flash-lite は global エンドポイント経由（2026-09-21実API確認済み）。
    google_model_name: str = "gemini-3.5-flash-lite"

    # Qwenモデル設定（Vertex AI Model Garden）
    # Qwen 2.5 72B Instructモデル
    qwen_model_name: str = "qwen-2.5-72b-instruct"
    # Qwenモデルのロケーション（通常 us-central1）
    qwen_location: str = "us-central1"

    # Jev System One（前段クエリ分類）。キー未設定時は分類を行わずRAG回答を続行する。
    jev_api_key: str = ""
    jev_api_url: str = "https://api.typesafe.ai/v1/systemone"
    jev_model_name: str = "jev-1.13.0"
    jev_timeout_seconds: float = 5.0
    jev_choice_confidence_threshold: float = 0.45
    jev_aspect_probability_threshold: float = 0.60
    # 入力ゲート（挨拶・お礼・対象外を質問以外と判定する）の信頼度しきい値。
    # 質問を誤って除外しないよう、質問タイプ判定より高い値を既定とする。
    jev_message_kind_confidence_threshold: float = 0.80
    # カテゴリ分類（Basic/Proでカテゴリ別RAGコーパスを選択する）の信頼度しきい値。
    # 低信頼・分類不能はNoneへフォールバックし、プラン既定コーパスで検索する。
    jev_category_confidence_threshold: float = 0.60
    # Basic/Pro用カテゴリ別コーパスID。"category:corpus_id" をカンマ区切りで指定する。
    # 例: "shoulder:1495705249682292736,knee:1172699519767281664"
    # カテゴリ名は rag_source/source のディレクトリ名と一致させる。
    google_corpus_ids_by_category: str = ""

    # CORS設定（カンマ区切りの文字列またはリスト）
    cors_allowed_origins: List[str] = ["http://localhost:3000", "http://localhost:8000"]

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        """CORS許可オリジンをパースします"""
        if isinstance(v, str):
            # JSON形式またはカンマ区切りの文字列に対応
            if v.startswith("["):
                import json
                try:
                    return json.loads(v)
                except json.JSONDecodeError:
                    pass
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    @field_validator("jwt_access_token_expire_minutes")
    @classmethod
    def validate_access_token_expiry(cls, value: int) -> int:
        """ログアウト後の残存セッションを最大15分に制限する。"""
        if not 1 <= value <= 15:
            raise ValueError("JWT access token expiry must be between 1 and 15 minutes")
        return value

    @property
    def cors_allowed_origins_list(self) -> List[str]:
        """CORS許可オリジンのリストを返します"""
        if isinstance(self.cors_allowed_origins, str):
            return [origin.strip() for origin in self.cors_allowed_origins.split(";") if origin.strip()]
        return self.cors_allowed_origins

    @property
    def corpus_ids_by_category_map(self) -> Dict[str, str]:
        """カテゴリ別コーパスIDのマッピングを返します"""
        mapping: Dict[str, str] = {}
        for item in self.google_corpus_ids_by_category.split(","):
            if ":" not in item:
                continue
            category, corpus_id = item.split(":", 1)
            category = category.strip().lower()
            corpus_id = corpus_id.strip()
            if category and corpus_id:
                mapping[category] = corpus_id
        return mapping

    @property
    def jwt_secret_keys_list(self) -> List[str]:
        """JWTシークレットキーのリストを返します"""
        if isinstance(self.jwt_secret_keys, str):
            return [key.strip() for key in self.jwt_secret_keys.split(",") if key.strip()]
        return self.jwt_secret_keys


settings = Settings()

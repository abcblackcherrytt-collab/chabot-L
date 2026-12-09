# プロジェクト管理ログ

## 未実施・進行中

### #004 未実施 — Vertex AI RAGコーパスの重複解消
- 登録日時: 2026-10-20 15:15 JST
- 内容: chabot_ankleコーパス（2267637179171733504）内の重複文書（ankle_journal.md 2件）を1件へ削減する。後から作成されたchabot_insoleコーパス（8413080345695485952）を削除し、正本（3097425410514747392）へ統一する。
- 対象: Vertex AI RAG Corpus（Google Cloudプロジェクト takahashi-451312 / us-central1）
- 備考: いずれも削除を伴うため、ユーザー承認を得てから実行する。

### #003 未実施 — カテゴリ別コーパスIDの環境変数設定とデプロイ
- 登録日時: 2026-10-20 15:15 JST
- 内容: Cloud Run（chabot-service / chabot-admin）の環境変数 GOOGLE_CORPUS_IDS_BY_CATEGORY に Basic/Pro用のカテゴリ別コーパスID（例: shoulder:1495705249682292736,knee:1172699519767281664,hip:1140048422468845568,ankle:2267637179171733504,elbow:8569298957769900032,gait:7748236450704916480,insole:3097425410514747392,physics:9077079815755923456,physiology:3675293537701724160,secure:380347460326785024,spine:1665843678964350976）を設定し、カテゴリ分類を本番へ反映する。
- 対象: Cloud Run 環境変数、デプロイ設定
- 備考: 未設定でもエラーにならず、従来のプラン別コーパスで動作する。

## 実施済み(新しい順)

### #010 実施済み — 共通回答プロンプトの口調を控えめユーモアへ変更
- 登録日時: 2026-12-10 08:15 JST
- 実施日時: 2026-12-10 08:15 JST
- 変更内容: DEFAULT_SYSTEM_INSTRUCTIONの「少し毒舌で辛口」・辛口例文3件を廃止し、丁寧で落ち着いた口調（臨床を一緒に考える先輩）と1回答最大1か所の控えめなユーモアへ変更する。不足指摘には理由と次の確認事項を添え、ユーザーの知識・能力や患者の症状を笑いの対象にしない。knowledge/evidenceは「ユーモアや軽い言い回しは使わない」、assessmentは「指摘の言葉だけで終えず」へ文言を統一する。文字数・段落構成は変更しない。
- 対象: app/clients/vertex_ai.py, tests/unit/test_clients/test_vertex_ai.py, docs/wording-memory/corrections.md, PROJECT_PLAN.md
- 検証: 該当テスト40件合格、全unit 306件合格。
- 本番反映: コミット 4e3282b・run 48428378064 成功、chabot-service-00063-hxl へ100%トラフィック反映（/health 200・デプロイ後ERRORログ0件）。

### #009 実施済み — Cloud Tasks claim Transaction呼び出し修正
- 登録日時: 2026-12-08 07:20 JST
- 実施日時: 2026-12-08 07:22 JST
- 変更内容: Cloud Tasks実配送でFirestore AsyncTransactionを直接呼び出したことに起因する500を修正する。`@firestore.async_transactional` 修飾関数へtransactionを渡し、回帰テストを追加して再デプロイする。
- 対象: app/repositories/firestore_webhook_claim_repository.py, tests/unit/test_repositories/test_firestore_webhook_claim_repository.py, PROJECT_PLAN.md, docs/security-review-muse-2026-12-07.md
- 検証: 対象22件合格、全unit 306件合格、compileall合格。修正デプロイ後にCloud Tasksタスクの成功を確認する。
- 本番反映: コミット 68f04bd・run 47932755477 成功、chabot-service-00062-982 へ反映。テストタスクはOIDC検証・claim・完了で200、タスク削除を確認。

### #008 実施済み — Cloud Tasksワーカー認証と専用IAMの本番投入
- 登録日時: 2026-12-07 21:25 JST
- 実施日時: 2026-12-08 07:22 JST
- 変更内容: Cloud Tasksワーカーを設定欠損時拒否・専用SAのemail/uniqueId完全一致・email_verified=True必須へ強化する。自己TokenCreator付与をworkflowから削除し、専用SA・キュー・Enqueuer/actAs権限・APIを本番プロジェクトへ設定する。main push後のGitHub ActionsでCloud Runへ反映する。
- 対象: app/core/tasks_security.py, app/core/tasks_queue.py, app/core/config.py, app/server.py, .github/workflows/deploy.yml, .env.example, tests/unit/test_webhooks/test_line_tasks_security.py, tests/unit/test_build_security.py, docs/security-review-muse-2026-12-07.md
- 検証: 全unit 304件合格、compileall合格、git diff --check合格。Cloud Tasks実配送・実LINE返信はデプロイ後確認。
- 本番反映: コミット 8e7f416・run 47820266966 成功、chabot-service-00061-d4p へ反映。未認証ワーカー401とCloud Tasks OIDC検証を確認。実配送で#009の不具合を発見した。

### #007 実施済み — Refresh Token unitテストの現行スキーマ準拠化
- 実施日時: 2026-11-16 10:42 JST
- 変更内容: 初期コミット由来の旧スキーマ（jti/token_typeカラム）を前提とした tests/unit/test_repositories/test_refresh_token.py を全て書き換え、現行モデル（idがJTIを兼用、is_revoked + revoked_atで失効管理）と現行リポジトリAPI（rotate_token(old_token_id, new_token_data)、cleanup_revoked_tokens(days_old)）へ準拠させた。SQLiteがタイムゾーン付きdatetimeのオフセットを保持しないことに起因するaware/naive比較エラーはテスト側で調整。app本体・モデル・リポジトリのコード変更は行っていない（本番Firestore経路への影響なし）。デプロイ品質ゲートへ当該テストを追加し、回帰防止を図った。
- 対象: tests/unit/test_repositories/test_refresh_token.py, .github/workflows/deploy.yml
- 検証: 当該テスト10件合格、全unit 291件合格（従来の既知9失敗を解消し全緑化）、git diff --check合格。
- 本番反映: 不要（テスト・CI設定のみ。次回デプロイCIから品質ゲート対象）。

### #006 実施済み — LINE WebhookのCloud Tasks経由処理への移行
- 実施日時: 2026-11-16 10:32 JST
- 変更内容: LINE Webhook受信時にCloud Tasksへイベント単位でタスク登録し即座に200を返す方式へ変更。OIDC認証ワーカー `/api/v1/webhooks/line-worker` がLINE返信完了までHTTPリクエストを維持し、Cloud Runリクエストベース課金の応答後CPU制限を回避する。webhookEventId単位のFirestore claim（`line_webhook_event_claims`）で二重返信・二重回数加算を防止し、タスク登録失敗時は従来のインライン処理へフォールバック。Cloud Runタイムアウトを60秒→300秒へ延長し、デプロイワークフローへキュー作成・SA自己TokenCreator付与・LINE_TASKS_* 環境変数を追加。`min-instances=0`・リクエストベース課金・`max-instances=3`は維持（無課金方針）。
- 対象: app/api/v1/webhooks/line.py, app/core/tasks_queue.py, app/core/tasks_security.py, app/core/config.py, app/repositories/firestore_webhook_claim_repository.py, app/server.py, requirements.txt, .env.example, .github/workflows/deploy.yml, tests/unit/test_webhooks/test_line_tasks.py
- 検証: 新規unit 8件を含む対象テスト40件合格、全unit 281件合格（既知のRefresh Token 9件は本変更と無関係の既存失敗）、app配下のcompileall合格、deploy.ymlのYAML検証合格。
- 本番反映: 未実施（次回main push時のGitHub Actionsでキュー・IAM・新環境変数とともに反映予定）。反映後に実端末で初回・2回目の返信時間を再計測する。

### #005 実施済み — 管理統計の廃止とユーザー検索限定化
- 実施日時: 2026-10-23 12:56 JST
- 変更内容: LINE質問成功・上限拒否・クーポン成否・要望受付に伴う `admin_daily_stats` 書き込みを停止し、統計リポジトリ・管理API・管理画面の集計タブを削除。ユーザー画面は初期表示時にFirestoreを読まず、表示名前方一致・LINE user ID完全一致・内部ユーザーID完全一致の検索実行後だけ最大20件を表示する方式へ変更。既存の統計データは削除していない。
- 対象: app/api/v1/webhooks/line.py, app/services/line_service.py, app/admin_api.py, app/services/admin_service.py, app/repositories/firestore_admin_user_repository.py, app/admin_server.py, app/static/admin/admin.js, docs/admin-console-design.md, tests/unit
- 検証: 関連52件・全unit 273件（既知PostgreSQL Refresh Token除外）が合格。compileall、node --check、git diff --check成功。本番未反映。
- 本番反映: コミット 3f12a47（セッション強化・カテゴリ別コーパス選択とあわせてデプロイ）、GitHub Actions run 39898007438 成功で chabot-service へ100%反映（/health 200・デプロイ後ERRORログ0件）。同一コミットのCI構築イメージで chabot-admin-00020-sxp へ100%トラフィック反映（ready=True・未認証 /health 403でIAM保護確認）。

### #002 実施済み — Jevカテゴリ分類とカテゴリ別RAGコーパス選択の実装
- 実施日時: 2026-10-20 15:15 JST
- 変更内容: Jev入力ゲート（挨拶・お礼・対象外）通過後の質問を、rag_source/source の11カテゴリ（shoulder/knee/hip/ankle/elbow/gait/insole/physics/physiology/secure/spine）へ分類する classify_category を追加。Freeは常にfree用コーパス、Basic/Proは新環境変数 GOOGLE_CORPUS_IDS_BY_CATEGORY（"category:corpus_id" カンマ区切り）に対応するカテゴリ別コーパスへ検索を切替える。分類の信頼度しきい値は jev_category_confidence_threshold（既定0.60）で、低信頼・unknown・Jev未設定・障害時はプラン既定コーパスへフォールバック。LINE経路とWeb API（/message）の両方に適用し、LINE結果ペイロードへ category を追加。
- 対象: app/clients/vertex_ai.py, app/core/config.py, app/services/rag_service.py, app/services/line_service.py, app/api/v1/chat.py, tests/unit/test_clients/test_vertex_ai.py
- 検証: 追加テスト6件を含む関連テスト77件が合格。tests/unit 全体は、本変更と無関係な作業ツリー既存の状態（app/repositories/firestore_conversation_repository.py の削除済み・未コミット）によりchat.pyのインポートで失敗する。

### #001 実施済み — クーポン表示簡素化と旧Price互換判定の実装
- 実施日時: 2026-10-09 09:05 JST
- 変更内容: 管理UIクーポン発行フォームの見出しと説明文を削除。値上げ時のグランドファザーリング対応として get_plan_from_price_id が legacy Price ID 環境変数（STRIPE_BASIC_LEGACY_PRICE_IDS / STRIPE_PRO_LEGACY_PRICE_IDS）も判定対象に含めるよう修正。Checkout新規作成は現行Price IDのみ使用。
- 対象: app/static/admin/admin.js, app/core/pricing.py, .env.example, tests/unit/test_pricing.py
- 本番反映: コミット 46f3f5c、GitHub Actions run 37862710138 成功、chabot-service-00054-rkj（/health 200）・chabot-admin-00017-d5k（イメージdigest照合済み）へ100%トラフィック反映、ERRORログ0件確認

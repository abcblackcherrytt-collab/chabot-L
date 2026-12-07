# Muse共有前セキュリティ確認・修正と提案

確認日: 2026-12-07 JST。高優先度は修正済み。中優先度は認証実装・専用IAM構成・Cloud Tasks準備を実施し、本番へ反映した。初回実配送で発見したclaim Transaction不具合も修正済み。修正デプロイ後、Cloud Tasks OIDC認証・Firestore claim・ワーカー完了までの実配送が200で成功した。実LINE端末E2Eは今後確認する。

## 高優先度: デプロイコマンドの途中終了

対象: `.github/workflows/deploy.yml` の `Deploy to Cloud Run`。

継続行の途中にあるコメントによって、`gcloud run deploy` が `--min-instances=0` で終了していた。後続のtimeout、service account、環境変数、Secret参照が渡らず、次の `--timeout=300s` がコマンドとして実行される。サブエージェント（利用可能なLunaのモデルIDは `gpt-5.6-luna`）がコメントをコマンドより前へ移動し、`tests/unit/test_build_security.py` に外部コマンドをスタブ化した回帰テストを追加した。

親側で差分を確認し、既存venvからbuild・worker・公開API・管理アプリの関連23テスト合格を確認。回帰テストは修正前の継続行を戻した一時コピーでは失敗することも確認した。実際のCloudコマンドをテストから実行していない。

これはコマンド構造の修正であり、Cloud Tasksを本番投入できることの証明ではない。下記のAPI・IAM準備が別途必要。

## 再評価: Git履歴の固定DBパスワード（未使用ダミーと確認）

`17e5d04` の `scripts/seed_test_data.py:14` にパスワード入りlocalhost接続URLが残っている。現在のファイルには存在せず、現在の `.env` の秘密値との一致もない。値は本書・ログへ記載しない。

本番Cloud Runは `DATABASE_BACKEND=firestore` で、確認した環境変数に `DATABASE_URL` はない。加えて、2026-12-07にユーザーがこの値は「ダミーで、実際には使用していない」と確認した。これに基づき実認証情報漏えいの高優先度判定を取り下げる。秘密値のローテーション、共有済み履歴の強制置換は不要。

確認前に隔離コピーで履歴から除去する準備をサブエージェントへ依頼していたが、ユーザー確認後は追加作業を停止した。元の作業ツリー・Git履歴・リモートは書き換えない。値が過去のソースに残る事実と、利用可能な認証情報の漏えいであるかを区別する。

## 中優先度: 自己TokenCreatorの必要性

### 確認したサービスと経路

| 経路 | 認証・認可の位置 | 必要性の判断 |
| --- | --- | --- |
| LINE → 公開Bot | `line.py` が本文のHMAC署名を検証 | 公開サービスとして維持する必要がある |
| Bot → Cloud Tasks | `tasks_queue.py` がADCを使って `create_task`。タスクにOIDCのサービスアカウントとaudienceを指定 | タスク作成権限と対象SAへの `actAs` が必要。Bot自身はIDトークンの署名処理を呼ばない |
| Cloud Tasks → 同じBotのline-worker | Google署名JWTの検証後にFirestore claim・LINE/RAG処理 | 現状は公開サービスなのでアプリ側の認可が不可欠。Cloud Run Invokerだけではパス単位の保護にならない |
| Bot → Firestore / Vertex AI | Google SDKのADC | この経路で自己TokenCreatorを要求するコードは見つからない |
| ローカル管理プロキシ → 管理サービス | `scripts/admin_proxy.py` が管理者のADCで `generateIdToken` を呼び、管理アプリはGoogle JWTとallowlistを検証 | 管理者がSAとしてIDトークンを発行する権限は必要。SA自身への付与とは異なる |
| GitHub Actions → Cloud Run | WIF経由でデプロイSAを使用 | ワーカー実行主体やCloud Tasksサービスエージェントとは区別する |

### 本番の読み取り結果

- 公開Bot: `chabot-service-00060-bj8`。`roles/run.invoker` に `allUsers` があり、実行SAは `chabot-sa`。
- 管理サービス: `chabot-admin-00020-sxp`。実行SAは同じ `chabot-sa`。管理アプリの入口とルーターは公開Botから分離されている。
- `chabot-sa` のSAリソースIAMで確認できたTokenCreator付与先は管理者ユーザーのみ。SA自身への付与はない。
- プロジェクトIAMで `chabot-sa` に確認できたロールはVertex AI User、Datastore User、Logging Log Writer。Cloud Tasks EnqueuerとService Account Userはこのポリシーにはない。
- デプロイSAのプロジェクトIAMにCloud Tasks管理権限・SAポリシー変更権限は確認できない。上位組織・フォルダからの継承や全リソースの個別IAMを網羅した有効権限判定ではない。
- Cloud Tasks APIの読み取りは `SERVICE_DISABLED`。API有効化は行っていない。キューが存在しないとまでは断定しない。
- 公開Botの環境変数に `LINE_TASKS_*` はない。新しいキュー経路は本番反映されていない。

### 結論と推奨構成

**現在のCloud Tasks実装のために、実行SAへ自己 `roles/iam.serviceAccountTokenCreator` を追加する必要はない。未反映のworkflowからこの追加処理を削除した。** TokenCreatorはIDトークン以外にアクセストークン発行・署名も許すため、今回の要求より広い。

管理者→SAの既存権限を一括削除してはならない。管理プロキシはIDトークン発行を必要とする。プロキシだけに絞るなら `roles/iam.serviceAccountOpenIdTokenCreator` への縮小を別途検討できるが、他の管理用途と継承権限を調べた上で判断する。

Cloud Tasks呼び出し専用のSA `line-webhook-invoker@takahashi-451312.iam.gserviceaccount.com`（uniqueId `100779174446637291070`）を作成した。Botと管理機能の実行SAを呼び出しidentityとして流用しない。

| 主体 | 必要な権限・範囲 |
| --- | --- |
| Bot実行SA | 対象キューに `roles/cloudtasks.enqueuer` |
| Bot実行SA | 呼び出し専用SAに限定した `roles/iam.serviceAccountUser`（`iam.serviceAccounts.actAs`） |
| Cloud Tasksサービスエージェント | プロジェクトの `roles/cloudtasks.serviceAgent`。公式手順に従い呼び出しSAへのService Account Userも確認する |
| 初期構築を行う管理主体 | API有効化、キュー・専用SA作成、必要なIAM設定。2026-12-07に実施済み。通常のアプリCIへ広いIAM管理権限を追加しない |
| 通常のデプロイCI | 既存のアプリデプロイ権限を維持。キュー・IAMの作成更新は行わない |

2026-12-07に実施した本番構成:

- Cloud Tasks APIを有効化した。
- `line-webhook-invoker` 専用SAを作成した。
- Cloud Tasksサービスエージェントへ専用SA上の `roles/iam.serviceAccountUser` を付与した。
- Cloud Run実行SA `chabot-sa` へ専用SA上の `roles/iam.serviceAccountUser` とプロジェクトの `roles/cloudtasks.enqueuer` を付与した。
- `line-webhook-events` キューを作成した（最大試行5、再試行合計1時間、backoff 10〜300秒）。
- workflowから自己TokenCreator付与とキュー/IAM作成を削除し、専用SAとuniqueIdを環境変数へ渡す。

将来ワーカーを別の非公開Cloud Runサービスへ分離する場合は、呼び出し専用SAへそのサービス限定のRun Invokerを付与する。現在の公開Botをそのまま非公開化するとLINE等の到達性が変わるため、今回の修正案には含めない。

根拠: [Cloud Tasks OIDCのactAs要件](https://docs.cloud.google.com/tasks/docs/reference/rest/v2/OidcToken)、[Cloud Tasksの認証構成](https://docs.cloud.google.com/tasks/docs/creating-http-target-tasks)、[IAMロールと権限](https://docs.cloud.google.com/iam/docs/roles-permissions/iam)。

## 中優先度: 想定外アカウントのトークンを拒否する修正案

### 現状の再評価

`tasks_security.py` は署名、audience、時刻、issuerを検証する。サービスアカウント設定がある通常の構成では、異なるemailを拒否する。**常に別アカウントが通るわけではない。**

問題は `if expected_email and ...` により設定欠損でemail検証が省略されること。キュー送信側が設定不足でインライン処理に戻っても、`/line-worker` 自体は登録されたままで、受信側は `LINE_TASKS_ENABLED` を確認しない。audienceだけ残った構成では、同じaudienceの別SAトークンが受理され得る。Google署名のトークンでもaudienceだけでは呼び出し主体を認可できない。

### 実装した変更

1. `LINE_TASKS_ENABLED=False` ならワーカーへの処理依頼を拒否する。
2. 有効時はaudience、呼び出しSA email、SAの固有IDを必須にする。新設定 `LINE_TASKS_INVOKER_SUBJECT` に専用SAの `uniqueId` を設定する。リクエストのクレームから期待値を決めない。
3. 署名、時刻、issuer、audienceの既存検証を維持した後、`email` と `sub` を設定値へ完全一致させ、`email_verified is True` を要求する。文字列 `"true"` や欠落を通さない。
4. Cloud Tasks有効時の設定不足は起動時にも検出する。認証設定不備をインライン処理で隠す挙動と、一時的なキュー通信障害へのfallbackを区別する。
5. 認証拒否は本文解析、Firestore claim取得、RAG、LINE送信より前に行う。資格情報や本文は拒否ログへ出さない。

```python
# 公開鍵取得・JWT検証の前
expected_email = settings.line_tasks_invoker_service_account.strip()
expected_subject = settings.line_tasks_invoker_subject.strip()
if not settings.line_tasks_enabled:
    raise LineWorkerAuthError("worker_disabled")
if not settings.line_tasks_audience.strip() or not expected_email or not expected_subject:
    raise LineWorkerAuthError("worker_identity_not_configured")

# 既存の署名・時刻・audience・issuer検証の後
if payload.get("email") != expected_email:
    raise LineWorkerAuthError("unexpected_token_email")
if payload.get("email_verified") is not True:
    raise LineWorkerAuthError("email_not_verified")
if payload.get("sub") != expected_subject:
    raise LineWorkerAuthError("unexpected_token_subject")
```

`sub` はサービスアカウントの固有ID。emailだけでなくIDも固定し、同名SAの再作成も自動では許可しない。[GoogleのIDトークン仕様](https://docs.cloud.google.com/docs/authentication/token-types)

この方式が証明するのは許可SAのidentityであり、「必ずCloud Tasksから来た」という配送元そのものではない。許可SAのトークンを発行できる主体や、盗まれた同一SAの有効トークンは区別できない。専用SAへのactAs・トークン発行権限を限定する必要がある。`X-CloudTasks-*` ヘッダーだけを認証根拠にしない。

### 実装の検証

アプリへ実装し、ローカルRSA鍵を使う回帰テストを `tests/unit/test_webhooks/test_line_tasks_security.py` に追加した。Google公開鍵取得だけをローカル鍵へ置換し、JWTの署名・期限・audience検証は実ライブラリで実行する。Google実発行トークンや本番へのリクエストは使用していない。

- 想定email/sub・正常署名の1ケースは受理。
- 別アカウント、email設定欠損、無効ワーカー、audience設定欠損、sub設定欠損、sub不一致・欠落、email_verifiedのfalse・欠落・文字列、audience不一致、issuer不一致、期限切れ、Bearerなし、署名不正の15ケースは拒否。
- 16/16ケースで提案どおりの判定を確認。現行コードでも正常設定の別アカウントは拒否することを比較確認。
- `tests/unit/test_webhooks/test_line_tasks_security.py` で主体不一致・設定欠損・`email_verified` 型不一致・起動検査を検証する。
- `tests/unit/test_build_security.py` でdeployコマンドの引数集約と、専用SA使用・自己TokenCreator不在を検証する。
- 全unit 306件合格、`compileall` 合格、`git diff --check` 合格。Cloud Tasks実配送は成功し、実LINE返信のE2Eは今後確認する。

### Cloud Tasks実配送で発見した不具合と修正

初回デプロイ後、未認証ワーカーは401で拒否、Cloud TasksからはGoogle公開鍵取得とOIDC検証まで成功した。続くFirestore claim取得で `TypeError: 'AsyncTransaction' object is not callable` が発生し、ワーカーが500を返した。原因は `firestore_webhook_claim_repository.py` が `AsyncTransaction` オブジェクトを直接呼び出していたこと。

`@firestore.async_transactional` で修飾した関数へtransactionを渡す方式へ修正し、Transaction呼び出し・新鮮なprocessing claimの拒否を回帰テスト化した。

修正コミット `68f04bd`・GitHub Actions run `47932755477` が成功し、Cloud Run `chabot-service-00062-982` へ反映した。`/health` は200。テストタスク `smoke-20261208-line-worker` はCloud Tasksから配信され、OIDC検証・Firestore claim・未対応イベントのskip処理・完了記録を経てワーカーが200を返し、タスクは削除された。修正後のERRORログは確認していない。

## 共有・本番反映の残条件

- 履歴内の固定値はユーザー確認により未使用ダミー。これを理由に共有済み履歴を書き換える必要はない。
- Cloud TasksのAPI/IAM準備、自己TokenCreator付与の削除、認証修正、claim Transaction修正、本番反映と安全な実配送検証は完了。実LINE返信・返信時間の再計測が残る。
- `.claude/settings.local.json` は未追跡のローカル設定のまま。今回の高・中の対応で共有対象へ追加していない。

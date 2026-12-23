# Chabot（LINE版）プロジェクト計画・進捗

> **更新日**: 2026-12-23（Stripe実課金への移行計画・P1-2a）
> **対象GCP**: `takahashi-451312`
> **Cloud Runリージョン**: `asia-northeast1`
> **進捗表記**: `[x]` 完了 / `[ ]` 未完了 / `[保留]` 現在は実施しない
> **注意**: シークレットの実値は本ファイルへ記載しない。

---

## 0. 現在の結論

**2026-12-23 Stripe契約保存と登録情報変更のコード修正（本番反映済み）**: 契約作成時刻 stripe_subscription_created_at の保存拒否を修正し、invoice.paidで支払い回復後の有料プラン復元、遅着した支払い失敗の抑止、契約IDのない請求失敗での契約ID保持、checkout.session.completed の本人照合つき反映、未知Priceの非再送扱い、テスト/本番モード不一致イベントの拒否、/status の未払い・解約予約・新形式請求期間対応、プラン選択画面の契約管理リンク独立表示、Portal対象から終了済み契約の除外を実装した。全unit 340件合格・compileall合格。LINEブロック後もStripe請求を継続する仕様をユーザーが2026-12-23に確認したため、ブロックと解約の連動は行わない。ローカル参照画像 ref/ をGit管理対象から除外した。コミット 5bc9710、GitHub Actions run 51279508708 成功、Cloud Run chabot-service-00070-rcp へ反映し /health 200・デプロイ後ERRORログ0件を確認。実課金切替前の残作業はP1-2a参照。Stripe設定・実データの確認とE2Eは未実施。

**2026-12-10 共通回答プロンプトの口調変更（本番反映済み）**: DEFAULT_SYSTEM_INSTRUCTIONの「少し毒舌で辛口」と例文3件を廃止し、丁寧な「です・ます」調で落ち着きと親しみやすさを持つ「臨床を一緒に考える先輩」の口調へ変更した。不足の指摘は何が不足しているか・理由・次に確認することまで添え、ユーモアは1回答最大1か所で説明をやわらげる短い比喩や軽い言い回しに限る。ユーザーの知識・能力、患者の症状・苦痛を笑いの対象にせず、危険兆候・深刻な状況ではユーモアを控える。knowledge/evidenceは「ユーモアや軽い言い回しは使わない」へ、assessmentの「『雑です』などの評価語だけで終えず」は「指摘の言葉だけで終えず」へ文言を合わせた。文字数・段落構成・安全上の条件は変更していない。全unit 306件合格。コミット `4e3282b`、GitHub Actions run `48428378064` 成功でCloud Run `chabot-service-00063-hxl` へ100%トラフィック反映、`/health` 200・デプロイ後ERRORログ0件を確認。実LINE端末での口調確認は未実施。

**2026-12-07 Muse共有前のセキュリティ対応（本番反映済み・Cloud Tasks実配送確認済み）**: Lunaサブエージェント（利用可能モデル `gpt-5.6-luna`）でdeploy.ymlの継続行を切っていたコメントを移動し、実Cloudコマンドを呼ばない回帰テストを追加。履歴内DBパスワードはユーザーが未使用ダミーと確認したため、秘密漏えいの高優先度判定を取り下げ、履歴強制置換・資格情報変更は不要とした。Cloud Tasks目的のSA自己TokenCreatorは不要と判断し、workflowから削除。専用SA `line-webhook-invoker`（uniqueId固定）・キュー・Enqueuer/actAs権限・Cloud Tasks APIを本番プロジェクトへ設定した。ワーカーは設定欠損時拒否、email/sub完全一致、`email_verified is True` を必須化し、起動時設定検査を追加した。初回実配送でFirestore claimのTransaction呼び出し不具合を発見し、修正・回帰テスト追加・再デプロイを行った。コミット `68f04bd`・run `47932755477` でCloud Run `chabot-service-00062-982` へ反映し、`/health` 200、未認証ワーカー401、Cloud Tasks OIDC認証→claim→ワーカー完了の実配送200を確認。全unit 306件・compileall・diff check合格。詳細は [セキュリティ再評価と実装記録](docs/security-review-muse-2026-12-07.md)。実LINE返信と返信時間の再計測が残課題。

**2026-11-02 添削メモの共有**: `docs/wording-memory/corrections.md` にassessmentの用語・表現添削を出所・確認状態・適用範囲付きで保存。共通スキル `~/.codex/skills/clinical-wording-memory` とChabot／rag_source両方のAGENTS.mdから参照する。新規添削は同じ正本へ追記し、文献的事実と表現の好みを区別する。ローカル設定のみでコーパス同期・本番反映は行わない。

**2026-11-16 assessment質問のself.md優先検索（本番反映済み）**: Jev前段分類で question_type=assessment のときだけ、対象関節コーパス内の {関節名}_self.md をRAGファイル特定（5分キャッシュ）してファイル限定検索を行い、同じコーパス全体の検索結果と区別して回答生成LLMへ渡す。LLMにはself.mdの評価方針・判断順序を回答の軸とし、他資料で根拠・適用条件・矛盾を確認する専用指示を追加した。self.md未検出・関連chunkなし・検索失敗時は従来のRAGツール経路へフォールバックする。実コーパス（shoulder）でファイル特定とファイル限定検索（関連4件）を確認、全unit 293件が合格。コミット 0a0234d、GitHub Actions run 43789837766 成功により Cloud Run chabot-service-00060-bj8 へ反映し、/health 200・デプロイ後ERRORログ0件を確認。実LINE端末でのassessment出力確認は未実施。

**2026-11-13 assessment回答の学習継続性（本番反映済み）**: assessment専用指示を、学生・新卒を含む専門職が評価から判断まで追える構成へ更新した。評価項目は最大3項目だが説明が浅くなる場合は2項目に絞り、各項目で評価の目的と所見から考える候補をつなげる。第3段落では最重要の判断を「所見→考えられる状態→次に確認すること」で説明し、不足の指摘は次に確認する項目まで具体化する。ローカルとGitHub ActionsのCI品質ゲート相当256件、compileall、diff checkに成功。コミット `eb6a99e`、GitHub Actions run `43350605833` 成功により Cloud Run `chabot-service-00059-59l` へ100%トラフィックで反映し、`/health` 200、デプロイ後15分のERRORログ0件を確認した。実LINE端末でのassessment出力確認は未実施。

**2026-10-23の最新決定（本番反映済み）**: Firestore無料枠を節約するため、管理用日次統計の書き込みと集計画面・APIを廃止した。既存の `admin_daily_stats` データは削除しない。ユーザー画面は初期表示でFirestoreを読まず、表示名前方一致・LINE user ID完全一致・内部ユーザーID完全一致の検索実行後だけ最大20件を表示する。プラン・状態の絞り込みは検索候補内へ適用する。本番反映: コミット 3f12a47、GitHub Actions run 39898007438 成功で chabot-service へ反映（/health 200・デプロイ後ERRORログ0件）、同一イメージで chabot-admin-00020-sxp へ100%トラフィック反映（ready=True・未認証 /health 403でIAM保護確認）。

**2026-10-20の決定（ローカル実装済み・本番未反映）**: 1対1トーク限定、Access Tokenを含む即時セッション失効、Refresh Token更新の原子化、RAG権限未確定時の検索停止を実装した。会話アーカイブは質問・回答・JST日付の3項目だけとし、ユーザーID・ユーザー情報・プラン・分類・時刻等を除去した。通常の自動ログイン・30日ローリング更新は維持する。具体的な手順・受入条件は [実装引き継ぎ計画](docs/security-hardening-handoff-2026-10-20.md) を参照。既存データ移行と本番反映、実E2Eは未実施。

現在は、次の2つを分けて管理する。

1. **本番版**: LINE Bot + Vertex AI RAG + FirestoreのPhase 2版がCloud Runで稼働中
2. **次の検証**: 実LINEユーザーで回数制限・プラン別コーパス・follow/message/unfollowをE2E確認する

**2026-11-16 LINE WebhookのCloud Tasks経由処理（2026-12-07本番反映済み・実端末未確認）**: 実端末で初回・2回目とも約90秒の返信遅延が報告され、本番ログ（同日10:13〜10:15 JST）でインスタンス起動約9秒に対し、RAG処理全体88秒・返信API完了まで約130秒を確認した。FastAPI BackgroundTasksによる「200応答後のバックグラウンド処理」が、Cloud Runリクエストベース課金の応答後CPU制限と重なって遅延を増幅している可能性が高い。対策として、LINE Webhook受信時にCloud Tasksへイベント単位でタスク登録して即座に200を返し、OIDC認証されたワーカーエンドポイント（`/api/v1/webhooks/line-worker`）がLINE返信完了までHTTPリクエストを維持する構成へ変更した。webhookEventId単位のFirestore claimで二重返信・二重回数加算を排除し、タスク登録失敗時は従来のインライン処理へフォールバックする。Cloud Runタイムアウトを60秒→300秒へ延長した。`min-instances=0`・リクエストベース課金・`max-instances=3`は維持する。2026-12-07に専用SA・キュー・IAM構成と認証強化を含めて本番反映し、安全なCloud Tasks実配送で200を確認した。実端末での返信時間再計測は未実施。

**2026-11-16 Refresh Token unitテストの現行スキーマ準拠化（全unit緑化）**: 旧スキーマ（jti/token_typeカラム）を前提とした初期コミット由来のRefresh Token unit 9件失敗を解消した。原因はコード不具合ではなく、セッション強化コミット（2d14eff）でモデルがid=JTI兼用・is_revoked管理へ変更された後にテストが未更新だったため。テストを現行APIへ書き換え（10件）、デプロイ品質ゲートへ追加した。全unit 291件が合格し、本番（Firestore）への影響なし。PostgreSQLバックエンド復帰時に備えたリポジトリ契約のCoverageを維持するため、テスト・モデル・リポジトリの削除は行っていない。

2026-08-31 現状確認:
- **実DB確認**: Firestore Nativeデータベース `chabotline`（`nam5`）の存在を確認
- **根本原因修正**: コードが誤って `(default)` を参照していたため、`FIRESTORE_DATABASE_ID=chabotline` を全実行経路へ追加
- **非同期修正**: 3つのFirestoreリポジトリを `AsyncClient` に統一し、Transaction呼び出しを修正
- **初期データ**: `chabotline/rag_permissions` にfree/basic/proの3件を投入し、`3/100/500` を読み戻し確認済み
- **テスト**: ローカル品質ゲート111件、全unitは既知のPostgreSQL Refresh Token 9件を除く126件が成功。PostgreSQL認証のunit / integration / E2Eは現在の品質ゲート対象外
- **本番状態**: Cloud Run `chabot-service-00028-cvl`（`GIT_SHA=a89ac52`）へプラン別生成プロンプト、free用Secretフォールバック、LINE Login callback修正をデプロイし、Ready・100%トラフィックを確認
- **本番最適化**: Firestore共有AsyncClient、ユーザー重複読取削減、RAG権限60秒キャッシュ、分類クライアント再利用、区間別レイテンシログを反映
- **本番認証**: 既存Firestoreユーザー再利用、Refresh Token保存・ローテーション、HttpOnly Cookie自動更新、S256 PKCE、LINE公式APIでのID Token検証、再フォロー時の再有効化、unfollow時の全セッション失効を反映
- **検証**: ローカル品質ゲート111件・対象unit 126件、GitHub Actions run `33367481704` に成功。公開 `/health` はHTTP 200、Basic登録URLは認証導線へHTTP 303、最新リビジョンのERRORログ0件。LINE Login callbackとfree質問の実端末再確認が必要
- **Stripe登録導線（テストPrice本番反映済み）**: 現行Stripeテスト鍵（アカウント `acct_1TC6dqPHtxCsCwzY`）で、Basic商品・月額499円PriceとPro商品・月額999円Priceが有効・テストモード・継続課金であることを確認。Price IDをSecret Manager経由でCloud Runへ反映し、準備中HTTP 503から認証導線HTTP 303へ切り替わったことを確認。実LINE Checkout E2Eは未確認
- **Stripe導線診断（2026-09-21）**: 「登録URLをクリックしてもStripeへ飛ばない」報告を受け調査。本番ではURL→LINE Login開始（303）→LINE authorize URLへの遷移と環境変数・Secret参照を確認。直近30日の本番ログに実端末からの該当リクエストは記録されておらず（8/31 smoke testと調査用リクエストのみ）、クリックが本番へ到達していない可能性が残る。認証後のStripe Checkout作成失敗時に生のHTTP 500となっていた問題と、callback復帰先Cookie喪失時にAccessToken入りJSONを画面表示していた問題を修正（品質ゲート126件成功）。実端末での再クリックとログ確認が残課題
- **Checkout開始時500障害（2026-09-22修正）**: プラン選択画面経由で初めて認証済み導線が実行され、Stripe SDKのCustomerオブジェクトをdict扱いしたAttributeErrorでHTTP 500となる問題を確認。StripeClientの全API戻り値をplain dictへ正規化し、属性アクセスしていた箇所も辞書アクセスへ統一して修正した
- **2026-09-21本番反映**: 上記Checkout導線修正に加え、9/4ローカル実装のJWT関連対策（JWTからemail/LINE user ID除去、予約クレーム・PII追加クレーム拒否、Access Token有効期限の設定上限15分、refresh時のline_user_idクレーム廃止とユーザー文書参照化）をCloud Run `chabot-service-00029-fbh`（`GIT_SHA=ca780e8`）へデプロイ。GitHub Actions run `35591533319` 成功、/health 200・Basic/Pro 303・success/cancel 200を確認
- **CI失敗対応（2026-09-21）**: 初回push `dd1f9e5`で9/4実装のテスト（test_auth_session.py）のみをコミットし実装（app/core/security.py・app/core/config.py・app/services/firestore_auth_service.py）が漏れ、品質ゲート3件が失敗。ローカルでPython 3.11・最新依存関係のコミットツリー再現により特定し、実装と追従テストを`47d05fa`〜`ca780e8`で順に追加して解消
- **実端末報告（2026-09-21）**: ユーザーは「LINEメッセージ内の登録URLをクリックしたらエラー画面・文字列が出た」と回答。直近30日の本番ログに該当リクエストは確認できず、8/31以前のcallback HTTP 500（bcrypt 72バイト制約、当時修正済み）または本日修正済み経路の可能性。新リビジョンでの再試行と、再発時の画面の正確な内容確認が残課題
- **既存友だち対応（本番反映済み・実端末E2E待ち）**: Phase 2導入前から友だちでFirestoreユーザーがない場合、最初のテキストメッセージでLINEプロフィールと署名検証済みuserIdからfreeアカウントを自動作成し、そのメッセージをfree枠として継続処理する。プロフィール取得失敗時もuserIdから登録し、同一LINE IDには安定したドキュメントIDを使って重複作成を抑止する
- **プラン別生成指示（本番反映済み・実端末E2E待ち）**: 共通のです・ます調、控えめなユーモア（最大1か所）、回答＋要約、500字程度を維持し、freeはfreeコーパスを根拠としてユーザーの質問へ直接答える「結論→基礎的根拠→確認点」、basic/proはpaidコーパスの複数資料を統合する「結論→根拠・機序→評価・介入への適用→限界」に分岐する。freeで取得情報が不足する場合は一般知識・推測で補完せず、不足範囲を明示する
- **freeコーパス既定値（本番反映済み）**: 通常はFirestoreのfree権限設定からコーパスIDを渡す。ID省略時も有料用へ誤接続しないよう、Vertex AIクライアントの既定値をSecret `GOOGLE_CORPUS_ID`（free用）へ修正した
- **LINE Login callback障害（本番修正済み・実端末再確認待ち）**: 実端末callbackで、長いRefresh Tokenをpasslib/bcryptへ渡した際の72バイト制限によりHTTP 500を確認。高エントロピーのRefresh Token保存をSHA-256ダイジェスト＋定時間比較へ変更し、旧bcryptハッシュの検証互換を維持した
- **対策本番反映済み**: Stripe WebhookのFirestore Transactionによる永続冪等性、失敗時HTTP 500、created/updated/deleted/paid/payment_failedの状態保存、公開Checkout/status APIの実ユーザー認証、Refresh Cookieの30日ローリング更新、1MiB Webhook上限を反映
- **Vertex AI**: 生成経路を廃止済み `vertexai.generative_models` からGoogle Gen AI SDKへ移行し、本番同等の `us-central1` と実RAGコーパスで分類・検索・回答生成に成功。ローカル個人用 `.env` の `GOOGLE_LOCATION=asia-northeast1` は古く、修正が必要
- **回答生成モデル移行（2026-09-21本番反映）**: `gemini-2.5-flash`（2026-10-16退役予定）から `gemini-3.5-flash-lite` へ移行。Gemini 3系は `us-central1` ではモデル一覧に表示されても生成APIが404となるため、生成クライアントのみ `global`（新設定 `GOOGLE_GENERATION_LOCATION`・既定値global）へ分離し、RAGコーパス参照とFirestore設定は `us-central1` を維持。実APIで grounded contexts 2件・confidence 0.85・約5〜6秒を確認し、Firestore free/basic/pro の model_name を更新・読み戻し確認済み。精度・費用の定量比較と実LINE端末E2Eは残課題
- **Jev前段分類（本番反映済み・実端末E2E待ち）**: GeminiにJSONを生成させる分類経路を、TypeSafe Jev（jev-1.13.0）の1回の型付き判定へ置換。質問主目的はChoice（知識・評価・所見解釈・介入・術後・根拠・other）、回答観点は可動域・筋力など7項目の独立Noul確率として評価し、閾値（主目的confidence 0.45、観点確率0.60）を超える上位3項目だけを回答生成へ渡す。Secret Manager `JEV_API_KEY`（version 1有効）を作成し、deploy.ymlへSecret参照を追加。実API検証では代表臨床質問7問の主目的が全問正答（confidence 0.77〜1.0）、「疼痛と筋力低下の評価」問で疼痛0.61が旧閾値0.65直下だったため観点閾値を0.60へ調整した。コミット `1c1dd20`（run `35593479479` 成功）として導入し、Gemini 3.5 Flash-Lite移行 `3e475e6` を含む現行リビジョン `chabot-service-00031-v5z`（run `35593692368` 成功、100%トラフィック、`JEV_API_KEY` Secret参照・`/health` 200・ERRORログ0件確認済み）で稼働中。キー未設定/障害時は分類なしでRAG回答を継続する設計。LINE実端末での質問→分類→回答導線のE2E確認が残課題
- **残存リスク**: Cloud Runは `min-instances=0` / `max-instances=3` で、scale-to-zero後の5件同時疎通では3件のコールドスタート中に2件が「利用可能インスタンスなし」HTTP 500となった。常時起動は継続費用が発生するため、明示承認まで有効化しない
- **次ステップ**:
  1. LINE実端末でfollow/message/unfollowとLINE Login復帰をE2E確認
  2. 実Stripe Webhook署名・再送をE2E確認
  3. free 3件 / basic 100件 / pro 500件、コーパス切替、回答構成の差を確認
  4. Cloud Runのコールドスタート対策（min instanceまたは起動処理軽量化）を費用と比較して決定（2026-11-16: 返信遅延の主因はコールドスタートではなく応答後処理と判明。Cloud Tasks経由処理をコード実装済み、本番反映・実端末再計測後に判断）
  5. 管理UIの本番実装は完了（単体テスト済み）。管理サービスのIAP・IAM・デプロイは別作業として保留する
- **freeプラン上限超過メッセージ（本番反映済み・実端末未確認）**: 絵文字と個別プランURLの案内を廃止し、Basic/Pro選択画面URL（SUBSCRIPTION_PLAN_SELECTION_URL）、翌日まで待つ案内、継続課金中の料金据え置き案内を表示する文面へ変更した。コミット 248c7ed、Cloud Run chabot-service-00035-drg、GitHub Actions run 35690378112 成功、品質ゲート139件成功、/health・選択画面・select.css・Basic導線303を確認済み
- **回答出力構成変更（2026-09-22本番反映済み・実端末表示未確認）**: RAG回答の「回答：／要約：」ラベル付き2ブロックを廃止し、最重要点をまとめた要約1文を最初に置き、2行の空行を挟んで回答本文を続ける構成へ変更した。free/basic/pro別の本文構成指示（結論→理由→確認点／結論→根拠→適用→限界）と文字数制限（全体は原則500字以内）は維持。ローカルでデプロイ品質ゲート133件成功。初回pushはHEADのdocs [skip ci]で起動しなかったため、空コミット b8401f5 で再起動した。GitHub Actions run 35698220400 成功（2m43s）、Cloud Run chabot-service-00036-g8v（GIT_SHA=b8401f5）へ100%トラフィックで反映、/health 200、デプロイ後ERRORログ0件を確認。実LINE端末での新形式表示と保存本文の形式確認が残課題
- **回答プロンプト再構成（2026-10-02本番反映・2026-11-02ローカル調整・2026-11-13本番反映）**: 上限「500字以内」を「500字程度（目安450〜550字）」へ変更。既定構成は「要約1文→空行1行→直接的回答」の2段落とし、Jev前段分類で question_type=assessment のときだけ専用指示を追加して「要約→①②③の評価方法→選ぶ理由」の3段落へ差し替える設計にした。assessment指示は資料の reasoning_steps・priority_order・decision_thresholds・evidence_boundary を活用し、学生・新卒を含む専門職が「何を評価するか、なぜ評価するか、所見で考えをどう変えるか」を追えるようにする。評価は最大3項目だが説明が浅くなる場合は2項目に絞り、目的・候補の変化を一続きで示す。第3段落では最重要の判断を所見から次の確認へつなげる。症状の種類・再現性・発症の時期や経緯、症状の全体像・病期、損傷部位・侵襲による症状の確認を明示する。網羅列挙、検査名列挙、患者肢位の固定、確定診断的表現を禁止する。関連unit 38件、CI品質ゲート256件、compileall、diff checkに成功。コミット `eb6a99e`、run `43350605833`、Cloud Run `chabot-service-00059-59l` へ100%トラフィックで反映し、`/health` 200・直近15分ERRORログ0件を確認。実LINE端末でのassessment出力確認は未実施。
- **knowledge/evidence専用プロンプト（2026-10-02本番反映・コミット 7537aaa・run 36969278415・chabot-service 00041-gfh）**: Jev分類が knowledge または evidence のときだけ、事実回答専用の簡潔指示へ差し替え。要約文・前置き・見出し・辛口表現を廃止し、筋の起始・停止・支配神経・筋形状、参考可動域、専門用語の定義、効果量・感度・特異度・推奨度などの問いには項目改行の「・」箇条書きで数値・単位・分類名を資料表記どおり提示。コーパス由来の事実と確立した既知の事実のみとし、装飾・背景展開・臨床助言を禁止、不足時は確認不能範囲の明示と推測禁止、全体50〜250字程度・1項目なら1文。品質ゲート199件成功、デプロイ後ERRORログ0件・/health 200確認済み。実端末での出力確認は未実施。
- **interpretation専用プロンプト（2026-10-02本番反映・コミット e9dd9e9・run 36971411926・chabot-service 00042-qwc）**: Jev前段分類で question_type=interpretation のときだけ専用指示を追加し、既定2段落を「要約1文（最も妥当な所見解釈）→具体的指標（①②③最大3項目・肢位/反応/仮説の重み変化）→専門職向け推論ガイド（資料の判断の流れ・優先順位・経験則・例外条件に沿う重みづけ）→根拠と理由の解説（文献との整合・衝突、根拠の境界、個人経験則の境界を優先）」の4段落へ差し替える設計にした。md_for_rag資料の核となる立場・重要な変数・判断基準・根拠の境界を優先利用し、資料にない数値・判定基準の作成禁止、単一所見での病態/組織確定禁止、文献事実と症例推論・経験則の混同禁止、フローチャート形式禁止を明記。Jevキー未設定・分類失敗時は従来の汎用2段落構成を維持。関連unit 2件追加を含む全体unit 225件成功、compileall成功、CIデプロイ成功（2m57s）。リビジョン 00042-qwc へ100%トラフィック、/health 200確認済み。実端末での4段落出力とJev interpretation分類との組み合わせ確認は未実施。
- **管理UI IP直接アクセスの完全撤去（2026-10-02ユーザー指示・本番反映）**: ipモード実装（d65c321）と反映記録（03b7223）をrevertし、元のrun_iam＋Cloud Run IAM保護＋ローカルプロキシ構成へ戻した。revertコミット 7e1af74（GitHub Actions run 36978316003 成功）でコード・テスト・.env.example・計画記録を復帰し、全体unit 225件成功。chabot-adminをイメージ 7e1af74・run_iamモードでリビジョン00009-glqへ再デプロイし、IAMポリシーからallUsersを除去、未認証の/health・/adminは403、プロキシと同じ権限借用IDトークンで/health・/sessionが200・セッション発行を確認。スマホからの直接アクセスは不可。
- **管理UIコーパス参照エラー修正（2026-10-03本番反映）**: 管理UIコーパスタブでfree/basic/pro全プランに「Vertex AIコーパス参照に失敗しました（RuntimeError）」が表示される障害を修正。原因は chabot-admin にVertex AI用Secret参照（GOOGLE_PROJECT_ID/GOOGLE_LOCATION/GOOGLE_CORPUS_ID/GOOGLE_CORPUS_ID_PLAN1）が無く、corpus名がプレースホルダ `projects/your-project-id/...` で組み立てられNotFound→vertexai SDKのRuntimeError wrapとなること（chabot-sa権限借用・実コーパス参照はローカル再現で正常を確認）。修正は（1）同一イメージ7e1af74＋4 Secret参照で chabot-admin 00010-5bm へ再デプロイ、（2）防御として vertex_ai_rag へプロジェクトプレースホルダ検査（unconfigured_project→status=unconfigured扱い・API不呼出）とRuntimeErrorの`__cause__`原因ラベル化（NotFound/PermissionDenied等をUI・ログへ表示）を追加（コミット 7c18b8e・run 37076706781・品質ゲート201件成功・chabot-serviceへCI反映、chabot-admin 00011-5gnへ手動反映）。
- **管理UIユーザー一覧・詳細フォーム修正（2026-10-05実装・テスト済み・本番反映）**: ユーザー一覧のプラン列とプラン絞り込みを `resolve_effective_plan()` 基準へ統一し、`plan_override` を含む実効プランを表示。未選択時の「ユーザー詳細」説明カードを削除し、詳細ボタン押下時だけ単一の詳細フォームを表示するよう変更。詳細フォームに閉じるボタンを追加し、複数回の詳細操作でカードが増殖する問題を修正。プラン変更欄は `free/basic/pro/service` のプラン名だけを表示し、「pro相当」文言を削除。管理リポジトリunit 2件を追加、関連33件・全unit 240件成功（既知PostgreSQL Refresh Token 9件除外）、JavaScript構文確認・compileall成功。chabot-admin Cloud Runへデプロイ後、管理ページHTTP 200とプロキシ経由の表示を確認。
- **行動指針質問clinical_decision分類（2026-10-04本番反映・コミット 8889048・run 37161838425・chabot-service 00046-d7z）**: Jev前段分類のChoiceへ clinical_decision（行動指針・優先順位・次に何をすべきかの判断）を追加。clinical_decisionのときだけ、推論役割6種（next_action/missing_assessment/overlooked_factors/premise_check/known_guidance/uncertainty_boundary）を独立Noulで判定し、閾値0.60以上の上位3役割を回答生成プロンプトへ渡す。回答は「要約1文→行動ガイド①②③最大3項目（実施と保留の区別付き）→不足評価・見落とし・前提修正（最大3項目）→理由と変更条件」の4段落構成。assessment（評価方法を聞く質問）は従来どおり3段落の知識回答を維持し、clinical_decisionと明確に分離。conversationsへreasoning_rolesを保存。unit 229件成功、CI 2m58s成功、リビジョン00046-d7zへ100%トラフィック、/health 200、ERRORログ0件確認済み。実端末でのclinical_decision分類・4段落出力確認は未実施。
- **Jev入力ゲート（2026-10-13本番反映・コミット e3a9093・run 38350076315・chabot-service 00057-7z6）**: 質問分類の前にJevのmessage_kind判定（in_scope_question / social_message / out_of_scope_question・信頼度しきい値0.80、設定名JEV_MESSAGE_KIND_CONFIDENCE_THRESHOLD）を追加。挨拶・お礼は「挨拶やお礼は省いていただいて大丈夫です。このBotは肩のリハビリテーションに関する評価・解釈・介入を支援する専門Botです。知りたいことをそのまま入力してください。」、対象外質問は対応範囲案内を定型応答で返し、日次回数を消費せずRAG検索・回答生成・会話保存を行わない（処理順はクーポン・要望の後、プラン解決・回数加算の前）。明確な挨拶・お礼（こんにちは・ありがとう・お願いします等）は完全一致でローカル判定し、Jev未設定・障害・低信頼・未知判定値は従来どおり質問処理へフォールバック。公開チャットAPIへも同一ゲートを適用。CI品質ゲート・全unit 262件成功、デプロイ後 /health 200・ERRORログ0件確認済み。実端末での定型応答と回数不消費のE2E確認は未実施
- **Stripe Checkout 503障害（2026-10-05修正・本番反映・コミット 18a0ece・run 37263755263・chabot-service 00048-8p2）**: 実端末の登録URLクリックでStripe決済ページへ遷移せず「決済ページを準備中です」（503）となる障害。本番ログでLINE Login成功後のcheckout/basicが503、Stripe APIが「payment_method_types parameter is no longer supported」（Checkout Session作成の400 invalid_request_error）を返していることを確認。Stripe側の仕様変更であり、当日の旧リビジョン（00046-d7z・12:47 JST）でも同一エラーが発生済みだったため今日のセキュリティ対応デプロイ（00047-kj8）は無関係。修正は create_checkout_session から payment_method_types を削除（支払い方法はStripe Dashboard設定で管理）、送信パラメータの回帰unitテストを追加し、CI品質ゲートへ tests/unit/test_clients/test_stripe.py を新規追加（225件成功）。リビジョン00048-8p2で/health 200・Cookieなしcheckout 303・デプロイ後ERRORログ0件を確認。実端末でのStripe遷移E2Eは再試行待ち。Stripe Dashboardの支払い方法設定（カード等）の確認も残課題。
- **Stripe決済・カード登録の実データ確認とWebhook未到達の修正（2026-10-05コード修正・本番反映・E2E確認済み・コミット 32eb689）**: 管理UI・Firestore・Stripe APIを読み取り専用で点検（識別子はマスク表示）した結果、Stripeの送信先がプレースホルダーURLで、本番 `/api/v1/webhooks/stripe` に決済イベントが届いていないことを確認。Stripe現行イベントでは `invoice.parent.subscription_details.subscription` とSubscription Item内の請求期間を使うため、`app/services/stripe_service.py` に新旧イベント形式のフォールバックを追加し、Basic契約のFirestore反映に対応。現行形式のinvoice.paid / subscription.createdを含むWebhook関連21件、全unit 242件成功（既知PostgreSQL Refresh Token 9件除外）、JavaScript構文確認・compileall成功。Cloud Build `4686f63d-a7d4-4ba5-befe-bca0644814e2` 成功、Cloud Run `chabot-service-00049-9t7` へ100%反映、`/health` 200を確認済み。続く修正工程として、(1) Stripe Webhook Endpoint `we_1TDaaxPHtxC…` のURLを `https://chabot-service-oiqefsrguq-an.a.run.app/api/v1/webhooks/stripe` へ変更し、enabled_eventsをcheckout.session.completed・subscription created/updated/deleted・invoice.paid/payment_failedの6種へ拡張（既存Secret Manager `stripe-webhook-secret` が当該エンドポイントの署名と一致していたため署名シークレットのローテーションは不要、Cloud Run側の変更も不要）、(2) コミット32eb689をmainへプッシュしGitHub Actions run `37305333525` 成功、Cloud Run `chabot-service-00050-ppc` へ100%トラフィックで反映（`/health` 200）、(3) デプロイ後に `customer.subscription.updated` を2回発火して本番Webhook HTTP 200・ERRORログ0件を確認し、Firestore `users` 文書へ subscription_plan=basic・subscription_status=active・stripe_subscription_id・current_period_start/end（新形式対応の請求期間）・cancel_at_period_end=false が同期されること、`stripe_events` コレクションへ2件保存されることを確認。カード（Visa ••••4466・2029/06有効）とBasic ¥499/月のactive契約はアプリ側にカードデータを保存せずStripe参照のみで、公開API・管理UIにもカード情報は含まれない。次回の実invoice.paid（テストモードの月次更新時）でinvoice系ハンドラの実データ確認が残る
- **管理者プラン変更の実効プラン即時反映（2026-10-05ユーザー指示・実装・テスト済み）**: 管理UIのユーザー一覧でプランを変更しても、Stripe契約があるユーザーには反映されない問題（Stripe契約 > overrideの旧優先順位が原因）を修正。`app/core/pricing.py` の `resolve_effective_plan` を **管理者override（source=admin）> Stripe契約 > free** の優先順位へ変更し、`line_service.py`・`admin_service.py` の優先度コメントも追従。coupon / service_invite由来のoverrideは従来どおり契約free時のみ適用し、有料契約者がクーポンでdowngradeされる事象を防止。旧優先順位を固定していた `test_stripe_plan_wins_over_override` を `test_admin_override_wins_over_stripe_plan`（契約pro＋管理者basic override→basic）へ置換し、`test_coupon_override_keeps_paid_contract`（契約pro＋coupon override→pro維持）、管理リポジトリ表示2件を追加。CI品質ゲート236件・全unit 245件成功（既知PostgreSQL Refresh Token 9件除外）。実端末・管理UI実操作でのプラン変更反映確認はデプロイ後に実施
- **管理者プラン変更の本番反映とE2E確認（2026-10-05デプロイ済み・コミット a279dea）**: 上記修正をmainへプッシュしGitHub Actions run `37310043453` 成功、Cloud Run `chabot-service-00051-fvt` へ100%反映（Bot側のプラン解決・日次上限・コーパス選択へ反映）。管理UI側は別サービスのため、コミットa279deaのイメージをCloud Build `44a23852-9cdf-4e98-a294-ee39d85a7dd9` でビルドし `chabot-admin-00013-hml` へ手動反映。本番確認として、契約basic＋管理者service overrideのユーザーが管理API・管理UI一覧ともに実効プラン「pro」と表示されること（旧コードでは「basic」表示）を確認し、`/health` 200・デプロイ後ERRORログ0件を確認。管理UIからの実プラン変更操作のE2Eは未実施（unit と表示確認で動作担保）
- **管理UI不要な説明文の削除（2026-10-09ユーザー指示・本番反映・コミット 102a502）**: 管理UIの集計・ユーザー画面から説明文3箇所（「admin_daily_stats の範囲集計です。」「一覧ではLINE IDをマスク表示します。」「テスト・移行用。Messaging APIで実在確認します。」）を削除（`app/static/admin/admin.js`・node --check成功）。mainへプッシュしGitHub Actions run `37861194065` 成功、CI構築イメージで `chabot-admin-00014-xhj` へデプロイ。プロキシ経由の管理UIで集計・ユーザー・コーパス各画面の `.sub` 説明文が消えたことをDOM・スクリーンショットで確認済み。
- **管理UIコーパスタブのカードレイアウト改善（2026-10-09ユーザー指示・本番反映・コミット a8d6f34）**: 提案承認に基づき、コーパスカードを1列（<720px）→2列（720px以上）→3列（1180px以上）のレスポンシブグリッド化し、カード折りたたみ時の高さを約234pxへ統一。「公開中 N 回/日（未設定）」行を削除し、日次上限エディタ内に下書きと公開値が乖離しているときだけ「未反映の変更あり」バッジを表示。−/＋ボタン・数値入力（64px）・反映ボタンをすべて高さ44pxへ揃え、反映ボタンは入力値が公開値と一致する間は無効化。「設定更新日時」を「更新日時」へ短縮。コーパス名トグルに開閉矢印（▾・開時180度回転）を追加し、展開中カードはグリッド全幅へ拡大してファイル一覧を2列表示（720px以上）。検証: node --check成功、test_admin_ui/test_admin_api 18件成功。mainへプッシュしGitHub Actions run `37862452239` 成功、後続コミット46f3f5cのCI構築イメージで `chabot-admin-00018-pf5` へデプロイし、プロキシ経由で1列/3列・全幅展開・44px統一・反映初期無効をDOM・スクリーンショットで確認済み。
- **クーポン表示簡素化と旧Price互換判定（2026-10-09ユーザー指示・実装・本番反映・コミット 46f3f5c）**: 管理UIクーポン画面の発行フォームから見出し「クーポン発行」と説明「コード平文は発行時のみ表示されます。」を削除（`app/static/admin/admin.js`）。値上げ時のグランドファザーリング（既存契約者は旧Priceのまま課金継続）に備え、`app/core/pricing.py` の `get_plan_from_price_id` が `STRIPE_BASIC_LEGACY_PRICE_IDS` / `STRIPE_PRO_LEGACY_PRICE_IDS`（カンマ区切り・任意・未設定時は従来動作）の旧Price IDも basic/pro 判定対象に含めるよう修正。Checkout新規作成は引き続き現行Price IDのみを使用し旧Priceでの新規契約は不可。値上げ時にenvを新Priceへ差し替えた際、旧Price契約者のWebhook（customer.subscription.updated）・整合性チェック・status APIが unknown_price / invalid_price となり同期が壊れる問題を解消。`tests/unit/test_pricing.py` 4件を追加し品質ゲート220件・全unit 249件成功（既知PostgreSQL Refresh Token 9件除外）。mainへプッシュしGitHub Actions run `37862710138` 成功（2分54秒）、Cloud Run `chabot-service-00054-rkj`（GIT_SHA=46f3f5c・100%トラフィック・/health 200・ERRORログ0件）へ反映。管理UI側はCI構築イメージ（digest sha256:64767cba… を照合）で `chabot-admin-00017-d5k` へ手動デプロイし、プロキシ経由の /health 200・/admin.js から旧文字列消滅・アプリERRORログ0件を確認。実際の値上げ時に legacy 変数（Secret Manager 経由）と Stripe 側の新Price作成・旧Priceアーカイブを行う運用手順はこの確定方針どおり。
- **外部閲覧・取得経路の包括セキュリティ監査（2026-10-09読み取り専用・修正案のみ提示・実装未実施）**: 登録データ（ユーザー1件・会話5件・決済情報）への外部経路を全数点検。**閉塞確認**: (1) Firestore `chabotline` のセキュリティルールを実ルールセット（ruleset a3f6a99b…・2026-08-23適用）で確認し `allow read, write: if false`（全拒否）であるため、仮に無制限APIキーが漏れてもクライアントSDK経由の直接読取は不可能、(2) GCSバケット14個（rag_source/backup/aipodcast/creq系等）はいずれもallUsersバインディングなし、(3) chabot-adminは両URL（-742113528510 と -oiqefsrguq-an）とも未認証403・IAM invokerはchabot-saのみ、(4) メインサービスに管理APIは未マウント（404）、(5) chat/checkout/status APIは要認証、(6) docs/OpenAPI無効、(7) LINE/Stripe Webhook署名検証、(8) return_toホワイトリストでオープンリダイレクト対策、(9) CORS既定localhost、(10) 質問・回答本文はログへ出力されずFirestoreのみ、(11) Dockerfile非root、(12) 管理プロキシ127.0.0.1のみ、(13) カード情報は非保存（Stripe参照のみ）。**残リスクと無料対策案**: [高] 無制限APIキー`aipodcast`（f0a9deb7…）+ APIキー対応の課金API6種有効（generativelanguage/speech/texttospeech/translate/vision/visionai）→ キー漏洩時に費用悪用可（Chabotデータ自体は読めない）。対策: キーをaipodcastが実際に使うAPIのみへ制限、または未使用なら削除（無料）。[低] chabot-saがプロジェクト全体へ `roles/secretmanager.secretAccessor` を持ち全シークレット（他アプリのANTHROPIC_API_KEY等を含む）を読める + cloudsql.client/connectors.invokerは未使用 → Secret単位のIAMへ縮退し未使用ロール削除（無料）。[低] 管理APIユーザー詳細レスポンスが全文書（stripe_customer_id等を含む）を返す → 表示フィールドへホワイトリスト化（無料・コード修正）。[低] 認証・招待claim系へレート制限なし → in-app簡易レートリミッタ提案（無料・コード修正）。[中低] Firestore deleteProtection DISABLED → 有効化で誤削除防御（無料）。これらの実施要否はユーザー判断待ち
- **監査対策の実施（2026-10-09ユーザー承認・2/4/5実行・3コード修正デプロイ済み・1保留）**: 監査で挙げた対策のうちユーザー指示により1（無制限APIキー制限）を保留し、2/4/5を実行、3はコード修正で実施。**[2権限縮退]** chabot-saを利用するのはchabot-admin/chabot-serviceのみを確認の上、Chabot用15シークレット（line・stripe・JWT・GOOGLE_CORPUS系・JEV）へ個別secretAccessorを付与→なりすましアクセスで動作確認→プロジェクト全体のsecretAccessor・未使用のcloudsql.client/connectors.invokerを削除。chabot-saの残ロールはaiplatform.user/datastore.user/logging.logWriterのみ。[5削除保護] Firestore `chabotline` の deleteProtection を ENABLED へ変更。[3管理API絞り込み] `FirestoreAdminUserRepository.get_user_detail` を管理UI表示用9フィールド＋id＋サーバー計算effective_planのホワイトリストへ変更し stripe_customer_id/admin_invite_id/registration_source/role を応答から除外。`admin.js` 詳細パネルをサーバー側effective_planへ統一しクライアント側旧優先順位ロジックの不整合も解消。[4レート制限] `app/core/rate_limit.py` にメモリ内スライディングウィンドウ型IPレートリミッタ（キー数上限・期限切れ清掃付き）を新設し、LINE Login開始/コールバックと招待session/completeへ 10回/60秒/インスタンスで適用。テスト: レートリミッタ5件・管理リポジトリ詳細絞り込み1件を追加、全unit 251件成功（既知PostgreSQL Refresh Token 9件除外）、compileall・node --check成功。デプロイ: コミット23371e8をmainへプッシュしGitHub Actions run `37894326467` 成功で `chabot-service-00056-dkf`（100%）へ反映、同一コミットのCloud Buildイメージで `chabot-admin-00019-vh7`（100%）へ手動反映。本番検証: 管理API詳細応答から stripe_customer_id 消滅・effective_plan=pro・LINE login開始を12連続アクセスで10回303→2回429・両サービス/health正常・デプロイ後ERRORログ0件。[1保留] 無制限APIキー`aipodcast`の制限はaipodcast側利用APIの確認後に実施
- **プラン選択画面の現在プラン表示（2026-10-05実装・本番反映済み・実端末表示未確認）**: 登録URL・リッチメニューから遷移する /api/v1/subscription/select が、保存済みLINE Loginセッション（Refresh Cookie）から実効プラン（Stripe契約 > plan_override > free、service は pro 相当）を解決して「現在のプラン」バナーを表示し、登録中の同一プランカードをリンクなしの選択不可カード（破線枠・緑色の「ご利用中のプラン」バッジ）へ切り替えるようにした。セッションがない・無効な場合は従来どおり両プランを選択できる。Refresh Tokenローテーション後の新Cookieを選択画面応答にも載せ替え。プラン解決ロジックを LineService._resolve_effective_plan から app/core/pricing.py の resolve_effective_plan へ共有化（Bot側は同名メソッドから委譲）。unit テストを4件追加し選択画面関連13件成功、全体unit 238件成功（既知のPostgreSQL Refresh Token 9件を除く）。ヘッドレスブラウザでモバイル390px・デスクトップ800pxの目視確認済み。コミット b3985da は 32eb689 とともにmainへプッシュされ、Cloud Run `chabot-service-00050-ppc` へ本番反映済み。実端末でのバナー表示確認は未実施
- **会話保存の実データ確認（2026-09-22）**: 本番Firestore `chabotline` の `conversations` を読み取り専用で点検した。2026-09-22 15:51 JSTの実LINE質問1件が保存され、`user_id` で `users` 文書（free・アクティブ・LINE ID紐付）へ正しく関連付けられていた。質問・回答・プラン・分類（question_type）・PII検知falseも保存済みで、ユーザーごとのQ&A保存が本番で動作している。保存済み回答本文は旧「回答：」形式のまま（出力構成変更 `fc8c360` は本番未反映）。現状は users 1件・conversations 1件

### 0.1 フェーズ一覧

| Phase | ゴール | データストア | Stripe | 状況 |
|---|---|---|---|---|
| Phase 1 | 友だち追加後にLINEでRAG回答 | なし | なし | **本番稼働中** |
| Phase 2 | ユーザー管理、日次回数制限、プラン別コーパス | **Firestore** | テストAPIのみ | **本番デプロイ済み・LINE E2E未確認** |
| Phase 2.5 | パフォーマンス最適化 | Firestore | - | **本番反映済み・実測比較待ち** |
| Phase 2.7 | 管理UI、動的プロンプト・上限設定、1回限り登録URL、ユーザー参照 | Firestore | - | **本番実装完了（単体テスト済み）・管理サービスのIAP/デプロイは保留** |
| Phase 3 | Stripeテストモードで登録・更新・解約を検証 | Firestore | テストモード | **過去に一部疎通済み。現行コードの保存不具合解消・再検証待ち** |
| Phase 4 | Stripe本番決済と運用監視 | Firestore | 本番モード | **未着手** |
| 将来 | PostgreSQL / Cloud SQLへの移行 | PostgreSQL | 継続 | **保留** |

### 0.2 確定した方針

- [x] 初期運用のデータストアはFirestoreとする。
- [x] FastAPI起動時のPostgreSQL接続確認を一時停止する。
- [保留] Cloud SQL、VPC Connector、Alembic本番適用は当面実施しない。
- [x] 既存のサブスクリプションPOST/status APIから固定 `test_user_id` を除去し、保存済みLINE Loginセッションによる実ユーザー認証を必須化する。
- [x] 1日あたりの回数上限は次の値に統一する。
  - free: 3件
  - basic: 100件
  - pro: 500件
- [ ] 管理UI導入時は、公開済みFirestore設定を回数上限の運用上の正とし、`app/core/pricing.py` の `3/100/500` は設定欠損・不正時の安全な既定値へ役割を変更する。
- [保留] FirestoreとRAGの直接並列化は、回数上限超過時の不要なVertex AI課金とプラン別コーパス誤選択を招くため採用しない。
- [x] LINE Loginは、通常利用中はセッションを自動更新し、利用者へログイン画面を繰り返し表示しない。明示的ログアウト、LINE unfollow、またはセッションを更新できない場合のみ再ログインを求める。
- [ ] 2026-10-20承認済み・実装予定: 上記の通常ログイン維持を保ち、失効をAccess Tokenへも即時適用する。LINEアプリ自体のログアウト通知は現行構成にないため、Chabotログアウト/unfollowと区別する。Cookie消失・長期未使用等はLINE自動ログインによる復帰を利用し、永久無操作ログインとは表現しない。
- [ ] 2026-10-20承認済み・実装予定: 会話保存は `question_text` / `answer_text` / `date` のみ。ユーザー情報やそのハッシュ、関連付け用IDは保存しない。Firestoreのランダム文書キーは内部操作用のみ。本文自体の個人情報除去は今回追加せず、完全匿名化とは呼ばない。認証・課金・回数管理のユーザーIDは維持する。
- [x] Stripe Basic / Proの商品・Price IDとCloud RunのStripe API鍵を同じアカウント・テストモードへ統一し、商品・継続課金・金額・通貨をAPIで確認する。
- [x] 無期限serviceアカウントをStripeへ追加せず、招待URL消費時と管理UIプラン変更で`plan_override.plan=service`を付与する方式を実装。Bot側プラン解決はserviceをpro相当へ変換し、同一コーパス・pro日次上限を適用。優先度は2026-10-05ユーザー指示により **管理者override（source=admin）> Stripe契約 > free** へ変更。coupon / service_invite由来は従来どおり契約free時のみ適用し有料契約をdowngradeしない。招待・管理・LINEフローの単体テスト43件成功。
- [ ] Stripe本番キーへの切替は、テストモードE2E完了後に判断する。

---

## 1. 本番稼働状況

### 1.1 2026-08-31確認結果と進捗

**本番環境**:
- [x] Cloud Runサービス `chabot-service` はReady。
- [x] PR #2 が正常にマージ完了（コミット: `a5359b3`）。
- [x] GitHub Actions run `32701466958` が品質ゲート・ビルド・Cloud Runデプロイまで成功。
- [x] 安全なRAG処理順を含むPhase 2をCloud Runリビジョン `chabot-service-00018-jrs`（`GIT_SHA=f031631`）へデプロイし、100%トラフィックを確認。
- [x] Cloud Runサービスアカウント `chabot-sa@takahashi-451312.iam.gserviceaccount.com` へFirestore権限付与完了。
- [x] 最新リビジョンのReady状態と公開`/health` HTTP 200を確認。
- [x] 認証永続化・性能改善をCloud Run `chabot-service-00019-dx5`（`GIT_SHA=2d14eff`）へデプロイし、100%トラフィックを確認。
- [x] 公開LINE Login開始endpointで303、Secure / HttpOnly短期Cookie、S256 PKCEを確認。
- [x] `chabot-service-00019-dx5` のデプロイ後ERRORログ0件を確認。
- [x] Stripe登録導線をCloud Run `chabot-service-00020-w2r`（`GIT_SHA=23aceae`）へデプロイし、GitHub Actions run `33150433985` の成功と100%トラフィックを確認。
- [x] Price ID未設定を維持したまま、公開Basic / Pro登録URLのHTTP 503準備中画面と、成功・キャンセル画面のHTTP 200を確認。
- [x] 認証・Stripe Webhook・Vertex AI SDK対策を `chabot-service-00022-2vv`（`GIT_SHA=e8315e1`）へデプロイし、GitHub Actions run `33347377056` の成功と100%トラフィックを確認。
- [x] 新リビジョンでRefresh Token 30日、free/paidコーパスSecret参照、Price ID未設定を確認。freeコーパス3ファイル・paidコーパス16ファイルの存在も読み取り確認。
- [x] 新リビジョンで `/health` 200、Basic/Pro 503、成功/キャンセル200、未認証status/POST Checkout 401を確認。意図した503リクエストログを除くアプリ内部ERRORログ0件。
- [x] StripeテストPrice IDを `chabot-service-00023-tqm`（`GIT_SHA=fd9ecd7`）へ反映し、GitHub Actions run `33363660659` の成功、100%トラフィック、Price Secret参照、`/health` 200、Basic/Pro 303、未認証status 401、ERRORログ0件を確認。
- [x] 既存友だちの初回トークfree自動登録を `chabot-service-00024-fb2`（`GIT_SHA=afa7960`）へ反映し、GitHub Actions run `33364734465` の品質ゲート107件成功、100%トラフィック、`/health` 200、ERRORログ0件を確認。
- [x] プラン別生成プロンプトとfreeコーパス根拠の回答方針を `chabot-service-00026-r62`（`GIT_SHA=548619f`）へ反映し、GitHub Actions run `33366459914` の成功、100%トラフィック、`/health` 200、Basic 303、ERRORログ0件を確認。
- [x] free用Secret `GOOGLE_CORPUS_ID` への既定フォールバックと長いRefresh Tokenのcallback修正を `chabot-service-00028-cvl`（`GIT_SHA=a89ac52`）へ反映し、GitHub Actions run `33367481704` の品質ゲート111件成功、100%トラフィック、`/health` 200、Basic 303、デプロイ後ERRORログ0件を確認。
- [x] Checkout導線の耐障害性修正（Stripeエラー時503案内、callback復帰先喪失時の再案内HTML）とJWT PII対策を `chabot-service-00029-fbh`（`GIT_SHA=ca780e8`）へ反映し、GitHub Actions run `35591533319` の成功、100%トラフィック、`/health` 200、Basic/Pro 303、success/cancel 200を確認（2026-09-21）。
- [x] Jev前段分類と回答生成モデルgemini-3.5-flash-lite移行を `chabot-service-00030-fxh` / `chabot-service-00031-v5z`（`GIT_SHA=3e475e6`）へ反映し、GitHub Actions run `35593479479` / `35593692368` の成功、100%トラフィック、`/health` 200を確認（2026-09-21）。
- [ ] `min-instances=0` のコールドスタート時に発生した一時的な「利用可能インスタンスなし」HTTP 500への対策を決定する（ウォーム後の全endpointは正常）。
- [x] Firestore `chabotline` へ初期データ3件を投入し、読み戻し確認（2026-08-24）。
- [ ] LINEの実端末で「友だち追加 → 質問 → RAG回答」を今回の更新後に再確認する。

**開発環境進捗（2026-08-17作業完了）**:
- [x] Python 3.14でgoogle-cloud-firestoreインストール完了
- [x] PostgreSQL依存分離完了（deps.py、webhooks/line.py、chat.py修正）
- [x] Firestore単独起動確認（/healthエンドポイント正常動作）
- [x] Firestore回数制御Transaction化実装（increment_with_limit_check）
- [x] Stripe解約フロー矛盾解消（Stripe解約→free継続、LINE unfollow→無効化）
- [x] Cloud Run環境変数Firestore版更新（.env.example、deploy.yml修正）
- [x] Cloud Runへ `JWT_REFRESH_TOKEN_EXPIRE_DAYS=30` とfree/paidコーパスSecret参照を反映
- [x] CI品質ゲート更新（Firestore / LINE / Vertex AI / Webhook処理順の62件がローカル・GitHub Actionsともに成功）
- [x] Secret Managerシークレット登録済み確認（google-corpus-id関連）

### 1.2 本番とローカルの差

- Phase 2実装（Firestore、日次回数制限、Stripe Checkout、Firestore連携Webhook）がmainブランチにマージ完了。
- Cloud Runはプラン別生成プロンプト、free用Secretフォールバック、長いRefresh Tokenのcallback修正、既存友だちの初回トークfree自動登録、StripeテストPrice ID、認証・Webhook・Vertex AI SDK対策を含むリビジョン `chabot-service-00028-cvl`（`GIT_SHA=a89ac52`）が100%稼働中。
- Phase 2コード、Firestore修正、Phase 2.5性能改善、LINE Loginセッション永続化・認証強化、Stripe登録URL導線、Webhook信頼性対策はmainへコミット・本番反映済み。
- `phase2/local-mock-plan` ブランチはマージ後削除済み。
- 現在はmainブランチで作業進行中。

---

## 2. 実装済みの機能

### 2.1 Phase 1: LINE Bot + RAG

- [x] LINE Webhook署名検証
- [x] followイベントのウェルカムメッセージ
- [x] textメッセージのRAG回答
- [x] Vertex AI RAG実API統合
- [x] プラン別に `corpus_id` / `model_name` をRAGへ渡せる構造
- [x] LINE向けの短文回答・マークダウン除去
- [x] `/health` エンドポイント
- [x] Cloud Run / Artifact Registry / Workload Identityによるデプロイ

### 2.2 Phase 2: Firestoreユーザー・プラン管理

- [x] `DATABASE_BACKEND=firestore` を既定値として追加
- [x] Firestoreユーザーリポジトリ
- [x] Firestore RAG権限リポジトリ
- [x] Firestore日次使用回数リポジトリ
- [x] follow時のユーザー作成
- [x] Phase 2導入前からの既存友だちを最初のトークでfreeアカウントとして遅延作成（本番反映済み・実端末E2E未確認）
- [x] `free/basic/pro` のプラン取得
- [x] プラン別コーパス切替
- [x] 共通の文体・文字数を維持したプラン別生成プロンプト（freeはfreeコーパスを根拠に質問へ直接回答、basic/proはpaidコーパスを統合）を本番反映（実端末E2E未確認）
- [x] コーパスID省略時の既定値をfree用Secret `GOOGLE_CORPUS_ID` に修正し、有料用コーパスへの誤フォールバックを防止（本番反映済み）
- [x] 全プランの日次回数判定
- [x] 上限超過時にRAGを実行せず案内を返信
- [x] 回数上限のコード上の基準値を `3/100/500` に一元化
- [x] Firestore初期データ投入スクリプト
- [x] Firestore `chabotline` へ初期データが正しく投入されていることを確認
- [ ] Firestore Security Rules、IAM、必要な複合インデックスを確認
- [ ] 実LINEユーザーでfree/basic/proそれぞれの上限とコーパス切替をE2E確認

### 2.3 Phase 3: Stripeテスト実装

#### LINEリッチメニュー素材

- [x] キャラクターシートを参照した白背景・800×270pxバナー3枚（「登録はこちら」「要望」「仮」）を `ref/` に追加（画像生成後に寸法確認済み）

- [x] Stripeクライアントの非同期呼び出し
- [x] Checkout Session作成処理
- [x] プランとStripe Price IDの対応
- [x] サブスクリプションAPIルーター
- [x] FirestoreへのStripe Customer ID保存
- [x] `customer.subscription.created` のFirestoreプラン更新・LINE通知
- [x] `customer.subscription.deleted` のfreeプラン更新・LINE通知
- [x] `invoice.payment_failed` のLINE通知
- [x] Stripe / Firestore整合性チェックサービスの土台
- [x] LINE登録URL → セッション確認 → LINE Login復帰 → Stripe Checkoutリダイレクト導線（本番反映済み、Price ID未設定の準備中画面まで公開確認済み）
- [x] リッチメニュー用のbasic/proプラン選択画面 /api/v1/subscription/select を追加。各カードから従来のCheckout導線（/checkout/basic・/checkout/pro）へ遷移する（2026-09-22実装、テスト追加、Cloud Run chabot-service-00032-sgh・GIT_SHA=1a16196・run 35673952459 成功で本番反映し、HTTP 200と両導線を含む本文を確認済み）
- [x] プラン選択画面のレイアウトをスマホ優先のカードUIへ刷新。Clean/Premium/Spaciousスキルの指針（限定色、8pt余白、明確な階層、可視フォーカス、44px以上の操作性）を反映し、料金・1日上限・用途・Stripe遷移を整理。Basic/Proの導線回帰テストを追加（2026-09-22、c4bff0eとして本番反映済み）
- [x] 実ブラウザ確認で default-src 'self' のCSPによりインラインスタイルが無効化される問題を発見。スタイルを同一オリジン /api/v1/subscription/select.css から配信する方式へ修正し、デスクトップ・390pxモバイル・キーボードフォーカス・タップ領域（358×220px）・コンソールエラーなしを視覚検証（2026-09-22、対象テスト9件成功、c4bff0eとして本番反映済み）
- [x] Checkout成功・キャンセル後の案内ページ（本番反映・HTTP 200確認済み）
- [x] プラン選択画面で保存済みLINE Loginセッションから現在の実効プラン（Stripe契約 > plan_override > free、service は pro 相当）を表示し、登録中の同一プランを選択不可カード化。プラン解決を app/core/pricing.py の resolve_effective_plan へ共有化（2026-10-05、unitテスト・ヘッドレス目視確認済み・本番未反映）
- [x] `customer.subscription.updated` のFirestore状態更新
- [x] `invoice.paid` のFirestore状態・請求期間更新
- [x] Webhook冪等性をインメモリからFirestore Transactionへ移行
- [x] Stripeテスト商品・Price IDを現行API鍵で取得確認（Basic商品 `prod_VAjwEIYvRCJ5GI` / Price `price_1UAOSwPHtxCsCwzYT0x5dBz7`、月額499円。Pro商品 `prod_VAjxOn83it8eaA` / Price `price_1UAOT8PHtxCsCwzY1tU862Dy`、月額999円。いずれもJPY・有効・テストモード）
- [x] 整合性確認済みのPrice IDをSecret Managerへ登録し、deploy.ymlからCloud Runへ反映（本番リビジョンのSecret参照とBasic/Pro HTTP 303を確認済み）
- [x] Checkout開始endpointでStripe APIエラー発生時に生のHTTP 500ではなく準備中案内画面（HTTP 503）を返すよう修正（2026-09-21、品質ゲート126件成功・本番反映はデプロイ後に確認）
- [x] StripeClientの全メソッド（Customer/Subscription/Checkout Session/Price/List）の戻り値をSDKオブジェクトから再帰的なplain dictへ正規化し、subscription_service/stripe_service両方の辞書アクセス契約へ統一。SDK実オブジェクト（construct_from）を使った回帰テストを追加（2026-09-22、テスト41件成功、Cloud Run chabot-service-00033-w2j・run 35687035947 成功で本番反映、/select 200・未認証Checkout 303・反映後ERRORログ0件確認）
- [ ] Stripeテストモードで登録・更新・支払い失敗・解約をE2E確認

### 2.4 サブスクリプションAPIの扱い

旧テストAPIも本番公開を前提に認証必須へ統一した。

- [x] Checkout作成とstatus取得から固定の `test_user_id` を除去
- [x] 保存済みRefresh Cookieを検証・ローテーションし、実ユーザーIDだけをサービスへ渡す
- [x] Stripe公式 `checkout.stripe.com` 以外のCheckout URLを拒否
- [ ] APIレスポンスの `monthly_limit` という名前を、実態に合わせて `daily_message_limit` へ移行

### 2.5 PROJECT_PLAN進捗管理スキル

- [x] Codex用 `.agents/skills/project-plan-manager/SKILL.md` を作成
- [x] Claude用 `.claude/skills/project-plan-manager/SKILL.md` へ同一内容を複製
- [x] スキルは各配置の `SKILL.md` だけで構成し、追加のagents設定ファイルは使用しない
- [x] デザイン修正時に自動発現する `chabot-design-system` を `.agents/skills/design-system/` に追加。`take/.claude/skills` のスタイル群を子ディレクトリへ整理し、親スキルが用途別に参照する階層構造を構築（2026-09-22、quick_validate成功）
- [x] ルートの `AGENTS.md` / `CLAUDE.md` はスキル登録のために変更しない
- [x] Codex版・Claude版のSKILL.md検証と同一性確認に成功
- [ ] スキルを変更する場合は両配置を同時更新し、差分がないことを再確認

### 2.6 Phase 2.7: Cloud Run管理UI（安全基盤をローカル実装中・本番未反映）

**2026-09-21: 機能設計を docs/admin-console-design.md に確定した（設計のみ・実装未着手）。** 対象は、クーポン発行（plan_grant / bonus_messages、Crockford Base32コード・SHA-256保存・Bot側「クーポン CODE」引き換れ）、無料アカウント作成（1回限り登録URL + LINE user ID直指定）、free/basic/pro日次回数設定（下書き→反映→ロールバック、60秒キャッシュ反映）、登録ユーザー一覧・プラン変更（plan_override、Stripe競合警告）。追加設計として監査ログ閲覧・日次ダッシュボード・設定ロールバック・引き換れレート制限を含む。管理サービスは chabot-admin として別Cloud Run URL（IAP + HTTPS LB、--no-allow-unauthenticated）とし、デプロイは専用workflowへ分離する。プラン解決優先度は Stripe契約 > plan_override > free と定義。未決定事項は設計書10節（Stripeプロモーションコード連携可否、bonus_messagesの初回含否、管理者候補、最小IAM）。

**2026-09-22: 管理コンソール設計を更新した（ユーザー指示）。** ダッシュボードは作らず、個別の集計・管理項目の中にアクティブユーザー数とメッセージ数を提示する方式へ変更。全ユーザーの質問・回答ペアを conversations コレクションへ保管する設計を追加（回答成功後に非同期保存・保存失敗で回答を止めない、患者情報検知フラグ、初期版は本文非表示・件数メタデータのみ、保持期間は未決定）。LINE側の要望受付（クイックリプライ「要望を送る」→次の1通を要望として記録、TTL10分・1日5通制限）と、管理画面での要望一覧・対応ステータス管理を追加。これに伴いFirestore新規コレクションへ conversations / feedback / feedback_pending を追加し、集計は admin_daily_stats を流用する。

#### 個人情報公開リスクレビュー（2026-09-04）

結論: 現状の計画のまま管理UIを本番公開してはならない。以下のP0対策と否定系E2Eが完了するまで `chabot-admin` は未デプロイまたはトラフィック0とする。

- **[Critical] 公開デプロイの誤流用**: 現行 `chabot-service` はLINE Webhook等のため `allUsers` Invoker・ingress `all` で稼働し、deploy workflowにも `--allow-unauthenticated` がある。管理サービスは完全に別workflowとし、`--no-allow-unauthenticated` + IAPを明示する。デプロイ後に未認証HTTP拒否、IAP有効、IAMに `allUsers` / `allAuthenticatedUsers` がないことを機械確認し、満たさなければ失敗させる。
- **[Critical] 公開Botへの管理ルート混入**: `app.server` へ管理routerを登録しない。公開claim用endpointと管理endpointを別router・別ASGI entrypointにし、BotのOpenAPI/ルート一覧に `/admin` とユーザー一覧APIが存在しないことをCIで固定する。
- **[Critical] Firestore権限境界の誤認**: Python server clientはFirestore Security Rulesを迂回してIAMで動作する。`roles/datastore.user` はデータベース内データへの広いread/write権限で、コレクション単位の制限とはみなさない。管理専用サービスアカウントと必要操作だけのcustom roleを検討し、データベース単位以上の分離が必要なら別Firestore database/projectを使用する。汎用ドキュメントパスを受け取るAPIは作らない。
- **[High] 招待トークンのURL・ログ漏えい**: 生トークンをpath/queryへ置くとブラウザ履歴、共有、Cloud Run request log、Referer等へ残り得る。URL fragmentでブラウザへ渡し、専用landing pageが同一originのPOST bodyへ移した直後に履歴から消去する。claimレスポンスは `Referrer-Policy: no-referrer` / `Cache-Control: no-store` とし、アクセスログ・監査ログ・例外へトークンを出さない。短い有効期限、十分なエントロピー、rate limit、単回消費、管理者失効を必須にする。
- **[High] 認可漏れ・IDOR**: 画面の非表示ではなく、ユーザー一覧・詳細・検索・設定変更・URL発行の全APIでIAP identityと管理者allowlistをサーバー側検証する。URLやrequest bodyで渡されたuser IDだけを信用せず、許可された操作・フィールドを固定する。書込みはCSRF tokenとOrigin検証を要求する。
- **[High] 保存型XSS**: LINE表示名、ステータスメッセージ、プロンプト、監査表示値は外部入力として扱う。Jinja2 autoescapeを無効化せず、`safe` / `innerHTML` を使用しない。inline scriptを避けたCSP、`X-Frame-Options: DENY`、MIME sniffing防止を管理サービスにも適用する。
- **[High] 現行ログへの相談内容・識別子露出**: 現行 `RAGService` は質問先頭50文字、回答先頭100文字、内部user IDをINFOログへ出す。Cloud Logging閲覧権限者から医療相談内容を閲覧できるため、質問・回答本文を直ちにログ対象外とし、user IDは不可逆ハッシュまたは短い相関IDへ置換する。例外文字列、Stripe/LINE応答、監査ログもallowlist形式にし、既存ログの保持期間・閲覧IAM・sinkを確認する。
- **[High] 国外保存・外部事業者での処理**: Cloud Runは東京だが、現行Firestore `chabotline` は米国multi-region `nam5`、Vertex AI/RAGも `us-central1` である。LINEプロフィール・アカウント情報は米国Firestoreへ保存され、質問文は米国Vertex AIで処理される。これは一般公開ではないが外部クラウド事業者・国外処理の論点になるため、追加収集前にデータフロー、契約、通知、保持、Vertex AIのabuse monitoring/retention設定を確認する。日本リージョン保存が必須なら新databaseへの移行を別途計画する。
- **[High] 患者情報の混入**: 医療専門職が質問へ患者氏名、施設名、日付等を入力すると、ログ・Vertex AI処理・障害調査経路へ第三者の情報が流れる。入力前に患者を特定できる情報を送らない旨を案内し、可能ならDLP/パターン検知で送信前警告またはマスキングを行う。管理UIへ会話本文を表示する機能は初期版に含めない。
- **[High] 過剰収集・長期保持**: 初期画面に必要なのは表示名、プラン、状態、登録日、利用回数に限定する。LINE user ID・email・画像は詳細画面で必要時だけ表示し、status message・languageは明確な運用目的が決まるまで保存しない。検索語、閲覧履歴、招待失敗情報も保存期間を定め、退会・同意撤回時の削除または匿名化手順を用意する。
- **[Medium] ブラウザ・中間キャッシュと画面共有**: 全管理HTML/APIへ `Cache-Control: no-store`、機密レスポンスへ適切な `Vary` を設定し、公開CDNへ載せない。Swagger/ReDoc/OpenAPIは無効化またはIAP内に限定し、一覧の初期HTMLへ全件データを埋め込まない。LINE画像を表示する場合は `referrerpolicy=no-referrer` とする。
- **[Medium] 権限の内部不正利用**: IAPは個人別アカウントをallowlist登録し、共有アカウントを使わない。閲覧・設定変更・招待発行の分離要否を決め、アクセス権を定期棚卸しする。監査記録自体には表示名、email、LINE user ID、トークン、プロンプト本文を保存せず、内部対象ID・操作種別・revision・結果だけを残す。
- **[Medium] バックアップ・エクスポート経由の漏えい**: ユーザーCSV一括出力は初期版へ含めない。Firestore backup、ログsink、ローカル検証データ、スクリーンショットを個人情報の複製として扱い、保存先IAM・暗号化・保持期間・削除方法を確認する。本番データを開発環境へコピーしない。

P0公開ゲート:

- [保留] 管理サービスのIAP・IAM・ingressをコード化し、未認証、許可外アカウント、失効済み管理者がすべて拒否されるE2Eを行う。IAP作業はユーザー指示により別作業とし、完了するまで本番公開しない。
- [x] 公開Botに管理routeがなく、管理サービスにLINE/Stripe Webhookなど不要な公開routeがないことを自動テストする。別ASGI entrypointとOpenAPI/route回帰テストを追加し、CI品質ゲートへ組み込んだ（ローカル成功、GitHub Actions未確認）。
- [ ] 招待トークンがURL、Cloud Run request log、application log、Referer、ブラウザ履歴へ残らないことをブラウザE2Eとログ確認で証明する。
- [ ] ユーザーA/BのID差替え、ページ番号・検索条件改ざん、CSRF、保存型XSS、クリックジャッキング、キャッシュ再表示を否定系テストする。
- [ ] Cloud Logging、Firestore、Secret Manager、backup、CI/CDのIAMメンバーを棚卸しし、個人情報を閲覧できる主体を台帳化する。
- [ ] 質問・回答本文、生の識別子、外部例外本文を出すapplication logはローカル修正・回帰テスト済み。修正後の本番ログに本文・email・LINE user ID・招待トークンがないことの確認、および既存Cloud Loggingエントリの削除・保持設定確認は本番反映後に行う。
- [ ] 収集項目ごとの利用目的、取得元、表示範囲、保持期間、削除条件をデータ台帳として確定し、プライバシー通知とLINE User Data Policy適合を確認する。
- [ ] LINE、Google Cloud（Firestore/Logging/Vertex AI/RAG）、Stripe間のデータフローと保存リージョンを台帳化し、`nam5` / `us-central1` の利用継続可否とVertex AIの保持条件を本番公開前に承認する。

#### 推奨アーキテクチャ

- [ ] 既存の公開Botサービス `chabot-service` と分離するため、管理専用ASGI entrypointを実装済み。本番の `chabot-admin` 起動・デプロイは未実施。
- [ ] 管理サービスは `app/admin_server.py` を入口として実装済み。2026-09-23にローカル開発用モックUI（8セクション・同一origin配信のCSS/JS・CSP準拠）を実装し、デザインQAと挙動チェック6項目に成功。2026-09-28に本番実装へ置換済み（下記2026-09-28ブロック参照）。
- [ ] Botと管理UIはFirestore `chabotline` を共有する。管理サービスは専用サービスアカウントを使い、IAMで許される最小のAPI操作へ絞るが、Firestore IAMをコレクション単位の境界とはみなさない。より強い分離が必要なら別database/projectを採用する。
- [保留] 管理者認証とIAPの作業は別途行う。それまでは `ADMIN_UI_ENABLED=False` を既定とし、本番の管理サービスを公開しない。
- [ ] 管理APIはブラウザから直接Firestoreへ接続させず、すべてFastAPI経由にする。書込みには認可、CSRF対策、入力検証、監査記録を必須とする。
- [ ] 招待URLの利用者はIAP管理画面へ入れないため、URL発行は `chabot-admin`、claim landing/session/LINE callbackは公開Bot側の限定routerへ分離する。公開側から設定・ユーザー一覧・監査データを参照できる汎用APIは作らない。

#### 設定データと反映方式

- [ ] `prompt_configs` に `common` / `free` / `paid` の下書き・公開本文、revision、更新者、更新日時を保存する。画面ではfreeとpaidの実効プロンプトを読み込み・編集・プレビューできるようにする。
- [ ] basic/proは現在と同じpaidプロンプトを共有する。共通プロンプトの編集は誤変更を避けるため詳細設定として分離する。
- [ ] `plan_settings` にfree/basic/proそれぞれの公開済み `daily_message_limit` とrevisionを保存する。有料上限をbasic/pro別に維持するか共通化するかは実装前に決定する。
- [ ] 「下書き保存」と「反映」を分け、反映時はFirestore Transactionで公開revisionを原子的に切り替える。公開履歴から直前revisionへロールバックできるようにする。
- [ ] Botは公開済み設定だけを読み、短時間キャッシュする。管理サービスとはプロセスが別なので、反映保証は即時ではなく最大60秒を初期仕様とし、画面へ表示する。
- [ ] Firestore設定が欠損・不正・読取不能の場合は、コード内の現行プロンプトと `3/100/500` を安全な既定値として使い、Botの停止や無制限化を防ぐ。
- [ ] プロンプトの空文字、最大長、許可プラン、上限値の範囲をサーバー側で検証し、更新競合はrevision不一致として再読込を求める。

#### 1回限りの無料登録URL

- [ ] 管理画面から有効期限付きの暗号学的ランダムURLを1件ずつ発行する。Firestoreにはトークン平文ではなくSHA-256ハッシュ、状態、有効期限、作成者、使用者、使用日時だけを保存し、発行画面でも平文は初回だけ表示する。
- [ ] 生トークンはURL fragmentで受け渡し、専用landing pageから同一origin POSTでHttpOnly Cookieの短期claim sessionへ移した直後に履歴から削除してLINE Loginを開始する。リンクプレビューや誤タップで失効しないよう、「1回のHTTPアクセス」ではなく「1回のLINE Login成功・登録完了」を消費条件とする。
- [ ] LINE Login callbackでID Token、state、nonceを検証後、Firestore Transactionで `unused -> consumed` とfreeユーザー作成または既存ユーザー紐付けを一体で確定し、同時利用でも1人だけ成功させる。
- [ ] 作成・再利用したユーザーには `registration_source=admin_invite` と使用した招待IDを記録し、通常のfollow/message自動登録と区別できるようにする。既存ユーザーを重複作成しない。
- [ ] 使用済み、期限切れ、改ざん、認証中断を個別に扱い、失敗したLINE LoginではURLを消費しない。管理画面から未使用URLを失効できるようにする。
- [ ] LINE LoginチャネルとMessaging APIチャネルが同一LINE Provider配下か確認する。異なる場合は同一人物でもuser IDが一致しないため、Botユーザーとの自動統合を行わない。
- [ ] 同一ProviderでLINE公式アカウントをLINE Loginへリンクし、登録導線に友だち追加オプションを表示する。登録完了と友だち状態は別項目として保存・表示する。

#### 登録ユーザー参照

- [x] `users` は全件一覧を廃止し、表示名前方一致・LINE user ID完全一致・内部ユーザーID完全一致の検索実行後だけ最大20件を表示する。初期表示は読取ゼロとする（2026-10-23ローカル実装・本番未反映）。
- [ ] 詳細画面でLINE user ID（一覧ではマスク）、プロフィール画像、取得日時を必要な範囲だけ表示する。status message・languageは明確な利用目的が承認されるまで収集・保存しない。既存データには画像等がないため、登録時保存と明示的なプロフィール再取得を追加する。
- [ ] Messaging APIで取得できるのは原則として友だちまたはメッセージ送信者の表示名・画像・ステータスメッセージ・言語で、ブロック後などは再取得できない前提で最終取得スナップショットを扱う。
- [ ] メールはLINE Loginのemail権限が承認され、本人が同意した場合だけ実値として保存・表示する。現在の `line_<userId>@chabot.local` は識別用プレースホルダーと明示し、実メールとして扱わない。
- [ ] 個人情報の利用目的、閲覧権限、保持期間、削除手順を本番公開前に決め、プロンプト本文・招待トークン・個人情報をアプリログへ出さない。

#### 画面構成

1. [ ] 設定: free/paidプロンプト、free/basic/pro上限、下書き保存、差分確認、反映、履歴、ロールバック
2. [ ] 無料登録URL: 発行、有効期限、コピー、未使用/使用済み/期限切れ、失効
3. [ ] ユーザー: 検索・絞込み・詳細、当日利用回数、LINEプロフィール最終取得状態
4. [ ] 監査: 設定反映、ロールバック、URL発行/失効/使用、プロフィール再取得の操作履歴

#### 実装順序と完了条件

1. [x] 仕様確定: 有料上限はbasic/pro別、招待URL既定有効期限72時間、既存ユーザーのURL使用は紐付けのみに決定（2026-09-28）。管理者認証/IAPは別作業として保留
2. [x] 基盤: 管理サービスの別ASGI entrypoint、既定無効、docs無効、no-store/no-referrer/CSP等のヘッダー、公開Botとのroute分離テストに加え、Firestore管理スキーマ、監査ログ、IAP/dev認証境界、CSRFを実装（単体テスト済み）
3. [x] 設定管理: 読込、下書き、差分、反映、Bot側動的読込（60秒キャッシュ）、安全なfallback、ロールバックを実装（E2E未確認）
4. [x] 無料登録URL: 発行、LINE Login連携、単回消費、期限切れ・失効を実装（競合テストは単体テストレベル）
5. [x] ユーザー参照: 一覧、前方一致検索、詳細（監査記録付き）、当日利用回数、plan_override、無効化、LINE ID直指定free作成を実装
6. [ ] 検証: unit、Firestore Emulatorまたはモック、ローカルブラウザE2E、認証済みステージング、LINE実端末E2Eを順に行う
7. [ ] 本番反映: 管理者認証を有効化した後だけ `chabot-admin` をデプロイし、Bot側の設定反映、監査記録、ロールバックを確認する

#### ローカル実装状況（2026-09-04）

**2026-09-23: 管理UIローカルモック実装（デザインQA・挙動チェック完了・本番未反映）**

- [x] `app/admin_server.py` にローカル開発用管理コンソールを実装。集計・ユーザー・回数上限設定・クーポン・無料登録URL・会話保管・要望・監査ログの8セクションを、依存追加なしの同一origin配信HTML/CSS/JSで提供した（既存プラン選択画面と同じ方式）。
- [x] データはすべて架空のローカルモック。本番Firestore・管理API・IAP・CSRF・監査保存には未接続。画面ヘッダーに「モックデータ（本番・Firestore未接続）」を常時表示する。
- [x] chabot-design-systemスキルのclean + spacious方向と既存ブランドトークン（アクセント#536bd0・8ptリズム・44px以上ターゲット・focus-visible・prefers-reduced-motion・overflow-wrap）で実装し、デスクトップ1440pxとモバイル390pxのスクリーンショットでデザインQAを実施した。
- [x] UI挙動チェック6項目（ユーザー詳細表示・表示名前方一致検索・プラン変更理由必須・上限1〜999範囲検証・要望対応済み更新・監査ログへの操作反映）をヘッドレスChrome CDPで実行して全成功（`scripts/check_admin_ui_behavior.mjs`）。
- [x] CSP準拠（インラインscript/styleなし・innerHTML不使用・外部通信なし）と既定無効（/admin・/admin.css・/admin.jsが503、/healthのみ200）を回帰テスト化し、deploy.yml品質ゲートへ追加した。ローカルで品質ゲート137件成功。
- [ ] 本番向け管理API（/api/v1/admin/*）、Firestore読み書き、IAP認証、CSRF、監査ログ保存、ページネーションは未実装。UIの書き込み操作はモック状態でしか動かない。

**2026-09-28: 管理UI本番実装（単体テスト済み・管理サービスのIAP/デプロイは保留）**

- [x] 2026-10-23（ユーザー指示）: 管理統計を廃止。LINE質問成功・上限拒否・クーポン成否・要望受付時の `admin_daily_stats` 書き込み、統計リポジトリ、`GET /api/v1/admin/stats`、管理UI「集計」タブを削除した。ユーザー画面は検索フォームだけを初期表示し、明示的な詳細検索後だけ結果を表示する。既存統計データは削除しない。関連52件・全unit 273件（既知PostgreSQL Refresh Token除外）成功、compileall・node構文・diff検査成功。コミット 3f12a47・run 39898007438 成功で本番反映済み（chabot-service /health 200・ERRORログ0件、chabot-admin-00020-sxp 100%・未認証403）。

- [x] 管理API `/api/v1/admin/*` を `app/admin_api.py` として実装し、`app.admin_server` へだけ登録（公開Botへの混入はroute分離テストで固定）。session / users一覧・詳細・プラン変更・無効化・free作成 / plan-settings下書き・反映・ロールバック / coupons発行・一覧・失効 / invites発行・一覧・失効 / conversations / feedback / audit-logs / stats のエンドポイント群。
- [x] Firestore管理リポジトリを実装: plan_settings（下書き保存・Transaction反映・ロールバック・履歴・Bot側60秒キャッシュ）、admin_invites（SHA-256保存・期限・失効・Transaction単回消費）、coupons/coupon_redemptions（Crockford Base32・チェックディジット・ユーザーごと1回・全体上限・ボーナス回数付与）、admin_audit_logs、feedback/feedback_pending（TTL10分・1日5通）、admin_daily_stats（Increment・active_usersサブコレクション）、users管理参照（一覧・前方一致検索・詳細・plan_override・無効化）。
- [x] 管理認証基盤 `app/core/admin_security.py`: IAPアサーションJWT検証（google.auth・公開鍵キャッシュ）+ Firestore `admin_admins/{email}` allowlist（60秒キャッシュ）+ 署名付き短命セッションCookie（HttpOnly / Secure / SameSite=Strict）+ CSRFトークン・Origin検証。devモード（debug=True限定・許可リストメール）はローカル開発用。IAP実環境での検証は未実施。
- [x] 管理UI（admin.js）を本番API接続版へ書き換え。全8セクションが `/api/v1/admin/*` 経由で実データを表示し、書込みはCSRFトークン付き。クーポンコード・招待URL平文は発行時のみ画面表示。外部originへの通信なし・innerHTML不使用をテストで固定。
- [x] Bot側連携（公開Botへデプロイされる変更）: 日次上限を plan_settings 公開値（60秒キャッシュ・欠損/不正/読取失敗時は3/100/500へフォールバック）へ変更、プラン解決優先度（Stripe契約 > plan_override > free）を実装、クーポン「クーポン CODE」引き換え（日次回数を消費しない・試行10回/日制限・bonus_messagesは当日上限に加算）、要望受付（quick reply「要望を送る」+ postback action=feedback_start・次の1通を要望として記録・「やめる」で取消）、admin_daily_stats をBot処理と同じタイミングで加算。公開チャットAPIも同じ上限解決へ統一。
- [x] 無料登録URL引き換え導線（公開Bot側 `/api/v1/invite`）: URL fragmentのトークンをlanding JSから同一origin POSTへ移行し履歴から消去 → 署名付きクレームCookie（10分）→ LINE Login（return_to=/api/v1/invite/complete）→ Refresh Cookie認証後にTransactionで unused→consumed を確定し registration_source=admin_invite を記録。既存ユーザーは紐付けのみ（プラン変更・重複作成なし）。
- [x] 検証: 品質ゲート178件・全unit（PostgreSQL Refresh Token除外）202件成功、compileall成功。管理API認証・CSRF否定系・route分離、クーポンコードと引き換れ、招待トークンと消費、要望・プラン上書き・上限フォールバックの単体テストを追加。
- [x] 設計書10節の未決定事項を決定: 有料上限はbasic/pro別、招待URL既定有効期限72時間（1〜720時間で指定可）、既存ユーザーのURL使用は紐付けのみ、クーポンはapp内プラン付与のみ（Stripeプロモコード連携なし）、bonus_messagesを初回から含める、要望入口はquick reply＋postback併用、conversations保持期間は未決定維持（本文閲覧は初期版非表示）。
- [x] 2026-09-28: `chabot-admin` を初回デプロイ（リビジョン `chabot-admin-00001-6hv`・イメージ `chabot-repo/chabot:admin-b1d4959`）。管理エントポイント `app.admin_server:app` で起動し、`ADMIN_UI_ENABLED=True, ADMIN_AUTH_MODE=iap`、ingress `internal-and-cloud-load-balancing`（run.app URLへの直接アクセス遮断を404で確認）、IAMバインディングなし（プライベート）、Secret参照は JWT_SECRET_KEYS / LINE_CHANNEL_SECRET / LINE_CHANNEL_ACCESS_TOKEN。必要API（iap・compute・cloudbuild・run・artifactregistry）はすべて有効だった。公開Bot側の `ADMIN_UI_ENABLED=False` 既定は維持。
- [x] 2026-09-28（費用方針変更）: ドメイン取得とLB費用（月$20前後）を避けるためIAP＋HTTPS LB構成を不採用とし、Cloud Run IAM認証（`run_iam` モード）＋cloud-run-proxy に切り替えた。
- [x] `run_iam` 認証モードを実装: Authorization Bearer のGoogle IDトークンをGoogle OAuth公開鍵で検証（署名・exp・iss・aud・email_verified）し、既存の admin_admins allowlist・監査・CSRFをそのまま利用。audienceは `ADMIN_RUN_IAM_AUDIENCES`（カンマ区切り）で指定。ローカルプロキシ経由のhttp://localhostを想定し、このモードのセッションCookieはSecure属性を付けない。単体テスト3件追加（全unit 205件成功）。
- [x] 管理コンソールプロキシ起動スキル `chabot-admin-proxy` を `.agents/skills/` と `.claude/skills/` の両方へ作成。「管理画面を開いて」等の自然言語指示から `scripts/start_admin_proxy.sh`（npx cloud-run-proxy）を起動する。プロジェクトの両配置同一性ルールに従う。
- [x] 2026-09-28: `chabot-admin` を run_iam モードへ再デプロイ（リビジョン `chabot-admin-00002-x6r`・イメージ `admin-264fff7`・ingress `all`）。未認証アクセスは403で拒否。IAM権限として ユーザーアカウントへ chabot-sa の `iam.serviceAccountTokenCreator`、chabot-sa へ `run.invoker` を付与（いずれも取り消し可能）。Firestore `admin_admins` へ ユーザーメールと `chabot-sa@...` を登録。
- [x] 2026-09-28: cloud-run-proxy はnpm/リリースバイナリが提供されていないため、同梱のローカルプロキシ `scripts/admin_proxy.py`（chabot-sa権限借用のgenerateIdToken・トークンキャッシュ・Set-Cookie中継対応）を実装し `scripts/start_admin_proxy.sh` から起動する方式へ確定。実E2Eで プロキシ経由 /health 200・/api/v1/admin/session 200（email+csrf発行）・/admin 200 を確認。管理コンソールはブラウザで http://localhost:8080/admin から利用可能。
- [ ] 運用メモ: gcloudの `print-identity-token --audiences` はユーザーアカウントでは使えない（サービスアカウント専用）。ユーザートークンはaudがgcloudクライアントIDになるためアプリ側で拒否される仕様（Cloud RunのIAMは受理する）。トークン発行の429レート制限が発生した場合は数分待って再試行する（プロキシは約1時間キャッシュするため通常発生しない）。
- [x] 2026-09-30: 実UI利用で無料登録URL発行が `origin_mismatch`（403）になる問題を修正。原因は2つで、（1）プロキシがブラウザのOrigin（http://localhost:8080）をそのまま転送していた、（2）アプリがコンテナ転送のHTTPを基にオリジンを http スキームで計算していた。プロキシはOriginを転送先オリジンへ書き換え、アプリは `X-Forwarded-Proto`（Cloud Runが設定）で外部スキームを復元して比較するようにした。書込み経路E2E（招待URL発行→失効）で確認済み。
- [x] 2026-09-30: 修正を `chabot-admin-00003-f4p`（`admin-ff76d7b`）へ本番反映。テスト用に発行した招待URL（inv_d656e9aa21b9）は検証直後に失効済み。併せて発行レスポンスへ保存用 `token_sha256` が含まれていた問題をコード修正（応答から除去・コミット済み・次回デプロイで反映）。
- [x] 2026-09-30（ユーザー指示）: プラン変更UI/APIを簡素化。選択肢はfree/basic/proのみ（free選択でoverride解除）、変更理由の入力必須と期間指定を廃止。監査はbefore/afterのみ記録。設計書6.4節・7節も更新。
- [x] 2026-09-30（ユーザー指示）: 全タブの見出し（h2）と説明文を削除し、ヘッダーの「ログイン中: サービスアカウント」バッジ表示も削除。各カード・テーブルの内容は従来どおり。
- [x] 2026-09-30: 管理UIへ「コーパス」タブを追加（ローカル実装・単体テストと実データ表示を確認済み・本番未反映）。読み取り専用 endpoint `GET /api/v1/admin/corpora`（`_require_admin_session` のみ・CSRF不要）が free/basic/pro ごとに、Firestore `rag_permissions` の実行時値（`get_by_plan` と同一解決）と設定fallback・有効ソース判定を返す。コーパスIDを重複排除してVertex AI RAG API（`app/clients/vertex_ai_rag.py`・`asyncio.to_thread`+20秒タイムアウト+1コーパス単位のエラー捕捉）から display_name/description/ファイル一覧を取得し、Vertex側障害時は status=error を載せてHTTP 200で降格表示（要望タブ500の再発防止設計）。検証: 新規unit 7件（プラン順序・Vertex重複排除・fallback・Vertex障害降格・Firestore読取失敗・プレースホルダID・API認証/透過）を含む全unit 214件成功（既知PostgreSQL Refresh Token 9件除外）。ローカル実ブラウザE2E（devモード+実Firestore/実Vertex・GRPC_DNS_RESOLVER=native必須はローカル既知の制約）で free=chabot_free 3ファイル・basic/pro=chabot_shoulder 16ファイルの表示、ファイル一覧展開、コンソールエラー0、Vertex無効プロジェクト指定時は「Vertex参照エラー」バッジ+エラー注記で設定表示継続を確認。デスクトップ1440px・モバイル390pxのスクリーンショットでレイアウト確認済み。副次知見: `vertexai.rag` は非推奨警告が出ており将来 `agentplatform` クライアントへの移行検討が必要。
- [x] 2026-09-30（ユーザー指示）: コーパスタブの表示を簡素化。ロケーション説明文・Firestore設定/実体取得済み等の状態バッジ・コーパスID・ファイル件数表記を削除し、プラン名バッジ＋モデル/日次上限/設定更新日時＋コーパス名のみのファイル一覧トグルへ変更。障害時のerror-note表示と降格設計（HTTP 200継続）は維持。管理unit 21件成功、実ブラウザで修正後表示を再確認済み（本番未反映）。
- [x] 2026-09-30（ユーザー指示）: 回数上限設定タブを廃止し、コーパスタブの各プランカードへ日次上限の変更・反映機能を統合。plan-settings API（下書きPUT/反映POST・監査・ロールバック）は維持し、nav/sectionTitles/renderSettingsを削除（#settingsハッシュは集計へフォールバック）。エディタは半分サイズの−/入力欄/＋/反映ボタン構成で数値直接入力可（1〜999整数バリデーション・blurで正規化）、「Botへの適用は最大60秒です」表記は削除。管理unit 21件成功、実ブラウザでnav更新・直接入力＋ステッパー動作・0入力の正規化を確認（本番値は変更せず・本番未反映）。
- [x] 2026-10-02（ユーザー指示）: ユーザー詳細の「判定経路」行を廃止し、「プラン」へ実効プラン（Stripe契約 > 有効なplan_override（basic/pro/service） > free）を表示。プラン変更セレクトの初期値も実効プランへ同期（service選択肢付き）。管理unit 16件成功、ローカルdevサーバー（port 8000・dev-login）で動作確認。本番未反映。
- [ ] 2026-09-30: 管理UI要望タブがHTTP 500になる障害を本番ログで確認（9/29 22:57・23:25、9/30 04:22 UTC）。原因は `FirestoreFeedbackRepository.list()` が `where(status == open)` + `order_by(created_at DESC)` を発行し、Firestore `chabotline` に複合インデックス `(status ASC, created_at DESC)` が存在しないため FailedPrecondition（index required）となること。「すべて」タブはstatusフィルタなしのため自動単一フィールドインデックスで動作。修正案は（A）複合インデックス作成（コード変更不要・推奨）、（B）リポジトリでwhereのみ+Python側ソート、（C）`list_feedback` エンドポイントの `_run_service` 化とFailedPrecondition時の読み取り可能エラー返却。Bot側要望受付 `count_today_feedback` の `(user_id, created_at)` 複合インデックスも未作成で、実ユーザーが「要望を送る」を押した初回に同種エラーになる潜在リスク。ユーザー指示により分析・提案のみでスクリプト修正は未実施。
- [ ] IAP＋HTTPS LBはドメイン取得時に再検討する（現時点で保留）。deploy-admin.yml も作成しない。
- [ ] 2026-10-02: service招待URLのはずが登録後もfreeのまま、という報告を精査。実データでは `inv_be4d9ca9db48`（created_by=chabot-sa・本番管理UI経由で発行）に `invite_type` フィールドが無くfree招待として消費済み（消費ユーザー `1bb770d9`・plan_override無し・registration_source=admin_invite）。原因はservice招待の発行UI/API・消費時override書込み・serviceプラン解決のすべてが未コミット・未デプロイで、本番（chabot-service 00039-ts2 / chabot-admin）には旧コードのみ存在すること。修正は（1）該当ユーザーへ管理UIからservice override設定、（2）bot・admin両方へデプロイ、（3）新規service招待でE2E再検証。修正実施はユーザー指示待ち。
- [x] 2026-10-02: 上記service招待の修正コード一式（招待invite_type・消費時override書込み・service→pro解決・管理UI実効プラン表示）を含む変更をmainへ反映（コミット 349a013・4aa5530、GitHub Actions run 36966949723 成功）。chabot-service 00040-hhl・chabot-admin 00006-8qd（CI構築イメージ 4aa5530）へ100%トラフィック反映し、/health 200・管理UI直接403/プロキシ経由200を確認。残課題: 消費済み招待 inv_be4d9ca9db48 は使い切りのため、該当ユーザー 1bb770d9 へ管理UIからservice override設定（または新規service招待の再消費）が必要。
- [x] 2026-10-02: 管理UI会話保管へ質問抽出と代表回答入力を実装・本番反映。GET /admin/conversations/{id}/question は質問本文のみ返し（answer_text不含）、POST /admin/conversations/{id}/representative-answer はCSRF付きで representative_answers コレクションへ1会話1件のupsert（監査付き）。会話保管タブに行ごとの「質問」ボタン・代表回答入力フォーム・保存済み一覧を追加。プロキシ経由で実データ1件（assessment分類「初回評価は何やる？」）の抽出と空一覧応答を確認。
- [x] 2026-10-02: RAGソース整備。shoulder YAML 14件の構文検証で 2026-05-12 炎症評価ファイル19行目の未エスケープ引用符を発見し、question_interpretation をブロックスカラー（>-）化して全14件パース可能に修正。scripts/upload_shoulder_corpus.py の固定13件リストを md_for_rag/*.md 全件自動列挙へ変更し、未登録だった 2026-08-03 3rd回旋資料を本番コーパス（1495705249682292736・ragFiles/5799928585885215237）へ追記（1回目はVertex AI内部のインデックス化403で失敗、再試行で成功。既存13件はdisplay_name重複でSKIP）。
- [ ] 管理者のFirestore `admin_admins/{email}` 初期登録、`ADMIN_IAP_AUDIENCE` / `PUBLIC_BASE_URL` 等の本番環境変数設定、IAP経由の実E2Eは未実施。Firestore複合インデックスは 2026-09-30 に要望タブ500の原因として実在が確認済み（上記）。
- [ ] 設計との差異: 招待消費とfreeユーザー作成を同一Transactionにできず、ユーザー作成はLINE Login callback・消費は /invite/complete のTransactionで確定。同時利用でも1人だけ成功する保証は消費Transactionで維持する。

- [x] `app/admin_server.py` を公開Botと分離し、管理機能を既定無効、OpenAPI/Swagger/ReDocを無効にした。
- [x] 共通セキュリティヘッダーミドルウェアを切り出し、管理レスポンスへ `Cache-Control: no-store`、`Pragma: no-cache`、`Referrer-Policy: no-referrer`、CSP、frame拒否、MIME sniffing防止を適用した。
- [x] 公開Botと管理サービスのroute混入回帰テストを追加し、既存のデプロイ品質ゲートへ組み込んだ。現行workflowは公開Botだけをデプロイし、管理サービスのデプロイ処理は追加していない。
- [x] RAGの質問・回答本文、LINEメッセージ、LINE/Stripe/内部user ID等を主要なapplication logから除去し、機密値がログへ出ないことを回帰テストした。
- [x] 公開チャットAPIへLINE経路と同じ日次上限を適用し、RAG context metadataの外部返却を拒否した。
- [x] JWTからemail/LINE user IDを除去し、Stripe Customer/Checkout metadataからLINE user IDを除去した。（JWT分は2026-09-21本番反映済み、metadata分は未コミット）
- [x] GitHub Actions一時認証ファイル `gha-creds-*.json` をGitとDocker build contextから除外し、回帰テストを追加した。
- [x] ログアウト時はRefresh Tokenを即時失効・Cookieを削除し、発行済みAccess Tokenは最大15分で失効後、LINE Loginを再要求する設定とテストを固定した。環境変数でも15分超へ延長できない。（2026-09-21本番反映済み）
- [x] JWTの追加クレーム経由でemail、LINE user ID、予約クレームを再注入できないよう共通生成関数で拒否した。（2026-09-21本番反映済み）
- [x] デプロイ品質ゲート相当124件、既知のPostgreSQL Refresh Tokenテストを除くunit 139件、Python compileallにローカル成功した。
- [x] 外部クライアント、同期処理、休眠中のPostgreSQLリポジトリを含む例外ログを例外型中心のallowlist形式へ変更した。
- [x] 会話保管をPostgreSQL構造からFirestore構造へ完全移行した。PostgreSQL用Conversationモデル・Userリレーション・Alembic envインポート・seedスクリプト登録を削除し、FirestoreConversationRepository（conversationsコレクション）を追加。LINE返信成功後とチャットAPI応答後に質問・回答・プラン・分類・否認・PII検知フラグを1ドキュメント保存し、日次上限拒否は本文なしメタデータのみ記録する。保存失敗は回答導線を止めない（2026-09-22、対象unit 38件成功、c4bff0e / chabot-service-00034-wfq / run 35689868959 で本番反映済み。2026-09-22 15:51 JSTの実LINE質問1件がuser_id付きでusers文書へ正しく紐付いて保存されていることを本番Firestoreの読み取りで確認済み）
- [ ] Cloud Loggingの既存ログ削除・保持期間・閲覧IAM・sink確認は未実施（IAM/IAPはユーザー指示により別作業）。
- [保留] IAP、管理サービス用IAM/ingress、管理者allowlist、認証E2E、`chabot-admin` のデプロイは別作業とする。

完了条件:

- [ ] 未認証者が画面・管理API・個人情報へアクセスできず、管理UI障害がLINE Webhook処理へ波及しない。
- [ ] 下書き保存ではBot挙動が変わらず、反映後60秒以内に新しいプロンプトと上限が適用され、直前revisionへ戻せる。
- [ ] 同じ登録URLへの同時アクセスでも登録完了は1件だけで、期限切れ・失効済みURLは利用できない。
- [ ] LINEから取得できない項目を「未取得」と区別し、プレースホルダーメールを実メールとして表示しない。
- [ ] 全管理操作に操作者、対象、時刻、結果、revisionが残り、機密本文・トークン平文・不要な個人情報はログへ残らない。

---

## 3. 次回デプロイ前の必須対策（P0）

### P0-10. 個人情報保護・認証強化（2026-10-20承認・次担当向け）

- [x] コードを調査し、[実装引き継ぎ計画](docs/security-hardening-handoff-2026-10-20.md) に対象ファイル・実装順・競合/移行設計・受入条件を記載した（文書のみ。アプリテスト未実行）。
- [x] S1: LINE message/follow/unfollow/postbackを1対1の有効sourceへ限定（2026-10-20実装・コード実装済み・ローカルunit検証済み・E2E未確認・本番未反映）。group/room/不正sourceは処理前にskipし、登録・個人情報処理・RAG・保存を行わない。
- [x] S2/S3: 永続session（auth_sessions）とユーザー認証世代（users.auth_version）で即時失効、Refresh Tokenの単回消費をTransaction化（2026-10-20実装・コード実装済み・ローカルunit検証済み・E2E未確認・本番未反映）。authenticate_refreshで通常アクセスはトークンを消費せず、残存15日未満のときだけローテーション。旧形式Cookieは受付時に一度だけ新セッションへ移行し、再ログイン不要の通常導線を維持。logoutはトークン+セッション失効、全失効は世代更新+トークン・セッション失効。Firestore Emulatorでの実同時競合検証は未実施。
- [x] S4: LINE/APIの実効プラン解決を統一し、有効RAG権限がない場合は検索と回数消費を停止（2026-10-20実装・コード実装済み・ローカルunit検証済み・E2E未確認・本番未反映）。RAGService・VertexAIClientでも明示corpus_id必須化。同時期に実装されたカテゴリ別コーパス分類（Jev category→GOOGLE_CORPUS_IDS_BY_CATEGORY）と統合し、解決後コーパスも同じfail closed検証を通す。
- [x] S5: 会話保存を質問・回答・JST日付だけに変更（2026-10-20実装・コード実装済み・ローカルunit検証済み・E2E未確認・本番未反映）。ユーザーID・プラン・分類・時刻・PIIフラグを保存しない。代表回答は会話ランダムキーを文書IDとする3フィールド構成。管理UI/API・上限拒否記録廃止へ追従。移行スクリプト `scripts/migrate_conversation_privacy.py`（既定dry-run・件数とフィールド名のみ出力）を追加。実Firestoreデータでのdry-run/本適用は未実施。
- [x] 全unit 272件（既知PostgreSQL Refresh Token除外）・compileall・node --check・git diff --check成功（2026-10-20・ローカル検証済み）。GitHub Actions CI実行は未実施。
- [ ] Firestore競合の実検証（Emulator）、管理UI実表示確認、実端末E2E（旧Cookieからの自動更新・1対1質問・Checkout復帰・明示ログアウト・unfollow・グループ無処理）を検証する。
- [ ] Bot/admin本番反映と既存会話データ移行を別々に検証・記録する（今回いずれも未実施）。

### P0-1. 依存関係の再インストール

ローカル環境はPython 3.14で、`google-cloud-firestore` を含む必要パッケージをvenvへ導入済み。

- [x] Python 3.14でのSQLAlchemy/FastAPI互換性を確認
- [x] `google-cloud-firestore` をvenvへインストール
- [x] 現行品質ゲート対象の自動テスト111件に成功。全unitは既知のPostgreSQL Refresh Token 9件を除く126件が成功
- [保留] PostgreSQL認証のunit / integration / E2Eテスト（現在のFirestore運用とCI品質ゲートの対象外）
- [x] Firestore非同期I/O・Transaction・障害時案内の自動テストを追加
- [x] 2026-08-24のテスト結果を本ファイルへ記録

### P0-2. CIを正式な品質ゲートにする

- [ ] CIのPythonバージョン方針を確定（deploy.ymlは3.11、ローカルは3.14）
- [x] Firestore-only app startupテストをCIに追加
- [x] テスト環境変数にDATABASE_BACKEND=firestoreを追加
- [x] CI必須ゲートをFirestore / LINE / Vertex AIに限定し、PostgreSQL認証テストと `continue-on-error` ステップを除外
- [x] Vertex AIテストを現行Google Gen AI SDK、プラン別生成プロンプト、Markdown除去仕様へ追従
- [x] デプロイ後smoke testへBasic / Pro準備中画面または認証リダイレクトと成功・キャンセル画面を追加
- [x] checkout / setup-python / Google認証 / Buildx / github-scriptをNode.js 24対応版へ更新
- [ ] FirestoreエミュレーターまたはモックをCIへ導入（将来対応）

### P0-3. Cloud Run環境変数をFirestore版へ更新

Firestore版に必要な設定をデプロイ設定へ追加し、本番リビジョンへの反映を確認した。

- [x] `DATABASE_BACKEND=firestore` (.env.exampleとdeploy.ymlに追加済み)
- [x] `FIRESTORE_PROJECT_ID=takahashi-451312` (.env.example更新済み)
- [x] `FIRESTORE_DATABASE_ID=chabotline` を設定・deploy.yml・全Firestoreクライアントへ追加
- [x] free用コーパスIDを `.env.example` とFirestore `rag_permissions` に設定し、実ドキュメントに値があることを読み取り確認
- [x] deploy.ymlへ直接 `GOOGLE_CORPUS_ID` のSecret参照を追加し、新リビジョンで反映確認して設定ドリフトを解消
- [x] 有料用 `GOOGLE_CORPUS_ID_PLAN1=1495705249682292736` (.env.example更新済み)
- [x] GitHub Actionsのdeploy.ymlにFirestore用環境変数を追加
- [x] Secret Managerにシークレット登録済み（実在名を2026-08-31に再確認）:
  - `GOOGLE_CORPUS_ID` ✅
  - `GOOGLE_CORPUS_ID_PLAN1` ✅
- [x] Cloud RunサービスアカウントへFirestoreアクセス権を付与・確認
  - サービスアカウント: `chabot-sa@takahashi-451312.iam.gserviceaccount.com`
  - 権限: `roles/datastore.user` 付与済み ✅

### P0-4. Firestore回数制御を安全にする

旧実装は「現在値を読み取り、その後setする」方式だったため、2026-08-24に非同期Transactionへ統一した。

- [x] Firestore Transactionで「上限確認 + 加算」を原子的に実行
- [x] Transactionの採用を決定（`increment_with_limit_check`実装）
- [x] 同期Clientと非同期Transactionの混在を解消し、`AsyncClient` に統一
- [x] Firestore障害と上限到達を区別し、障害時は一時エラーを案内
- [x] 日付境界をUTCではなくAsia/Tokyo基準に変更
- [x] Transaction内の上限到達・加算・例外テストを追加（実Firestore同時実行E2Eは未確認）

### P0-5. Stripe解約フローの矛盾を解消

現在の `subscription.deleted` は、ユーザーをfreeプランへ戻した直後に `is_active=False` にしている。このままではfreeプランとして利用できない。

- [x] 「有料解約後もfreeで継続」か「アカウント全体を停止」かを決定
- [x] 推奨: Stripe解約はfreeへ戻すだけにし、LINE unfollowや明示的退会時のみ無効化
- [x] Stripe解約: freeプラン戻しのみ実装（ユーザーは無効化しない）
- [x] LINE unfollow: アカウント全体を停止を実装
- [x] Firestore更新、LINE通知、テストを統合

### P0-6. Firestore経路からPostgreSQL依存を分離

起動時の `init_db()` / `close_db()` は停止済みだが、LINE Webhookや認証DependsにはSQLAlchemyセッション生成が残っている。

- [x] Firestore使用時は `async_session_maker` を生成・使用しない構造に変更
- [x] Firestore用とPostgreSQL用の依存性注入を明確に分離
- [x] Firestoreだけでアプリを起動できるテストを実施
- [ ] PostgreSQL専用auth/chatエンドポイントを維持するか、一時停止するか決定

### P0-7. パフォーマンス最適化（安全性再設計）

FirestoreアクセスとRAG処理の直接並列化案は採用しない。ユーザー情報・プラン・回数上限が確定する前にRAGを開始すると、次の回帰が発生するためである。

- 上限超過ユーザーでもVertex AIを実行し、不要なコストが発生する
- basic/proユーザーへfree用コーパスで回答する可能性がある
- 既存の入力サニタイズとエラー応答経路を迂回する

- [x] 安全な処理順へ修正（ユーザー・プラン・上限確認 → RAG → LINE返信）
- [x] 上限到達時にRAGを呼ばない回帰テストを追加
- [x] 確定済み `corpus_id` / `model_name` / `user_id` をRAGへ渡す回帰テストを追加
- [x] `RAGService.query()` のプラン別引数不整合を修正し、実サービス契約テストを追加（本番反映済み）
- [x] Firestore `AsyncClient` をプロセス内で共有し、起動・終了時にライフサイクル管理（本番反映済み）
- [x] LINEメッセージ処理で取得済みユーザーデータを再利用し、同一ユーザーの直列再読込2回を削減
- [x] RAG権限をプラン別に60秒キャッシュし、更新・削除時に無効化
- [x] Vertex AI分類クライアントを遅延生成後に再利用し、ADC・クライアント生成の繰り返しを削減
- [x] Vertex AI生成クライアントも遅延生成・再利用し、Cloud Run起動時のグローバルSDK初期化を除去
- [x] ユーザー検索・権限・使用回数・分類・RAG生成の区間別レイテンシログを追加
- [ ] Cloud Runへ反映後、実測レイテンシとエラー率を比較して次の最適化を判断

### P0-8. Cloud Runのコールドスタート耐性

2026-08-31のscale-to-zero状態への5件同時疎通では、`max-instances=3` の3インスタンスが起動する間に2件が「利用可能インスタンスなし」でHTTP 500となった。起動後は全endpointが期待どおり応答した。

- [x] LINE Webhook受信をCloud Tasks登録→即200応答へ変更し、OIDC認証ワーカー（`/api/v1/webhooks/line-worker`）が返信完了までリクエストを維持する実装（2026-12-07本番反映済み）
- [x] webhookEventId単位のFirestore claimによる二重返信・二重回数加算の排除と、タスク登録失敗時のインラインフォールバック（2026-12-07本番反映済み）
- [x] Cloud Runタイムアウト300秒・LINE_TASKS_* 環境変数の本番反映。キュー・IAMはインフラ管理として事前設定し、workflowは自己TokenCreator付与を行わない（2026-12-07本番反映済み）
- [x] 2026-12-07: deployコマンドの継続行途中コメントを修正し、timeout・SA・環境変数・Secret参照が同一呼び出しに渡る回帰テストを追加。関連23テスト合格、修正前の不具合検出も確認（ローカル検証済み・本番未反映）。
- [x] 2026-12-07: Cloud Tasks用SA自己TokenCreatorをworkflowから削除。管理者が管理プロキシでSAのIDトークンを発行する既存権限と区別した。
- [x] 2026-12-07: 呼び出し専用SA `line-webhook-invoker`（uniqueId `100779174446637291070`）を作成し、Cloud TasksサービスエージェントとBot実行SAへ必要最小限のService Account User、Bot実行SAへCloud Tasks Enqueuerを付与した。Cloud Tasks APIと `line-webhook-events` キューを作成した。
- [x] 2026-12-07: ワーカー無効時・認証設定欠損時の拒否、許可SAのemail/sub完全一致、email_verified=True必須、起動時設定検査と否定系テストを実装した（[実装記録](docs/security-review-muse-2026-12-07.md)）。
- [x] 2026-12-07: 初回Cloud Tasks実配送で `AsyncTransaction` 直接呼び出しによる500を発見し、decorated transaction関数へ渡す修正と回帰テストを追加した。
- [x] デプロイ後にCloud Tasks実配送と未認証ワーカー拒否を確認した（ワーカー未認証401、Cloud Tasks OIDC→claim→完了で200）。
- [ ] 実LINE端末で初回・2回目の返信時間を再計測する。
- [ ] 本番デプロイ後、実端末で初回・2回目の返信時間を再計測する（Cloud Tasks経由の効果検証）
- [ ] `min-instances=1` の費用と、RAG / LINE初期化の遅延・遅延初期化による起動軽量化を比較する
- [ ] `max-instances=3` の妥当性とGCP上限を確認する
- [ ] デプロイ後に直列疎通だけでなく、scale-to-zeroからの小規模burst testを追加する
- [ ] LINE Webhookの再送を前提に、コールドスタート時のユーザー影響を実端末で確認する

常時起動は継続費用が発生するため、今回のデプロイでは `min-instances=0` を維持した。SDK・Firestoreクライアントを遅延/共有化する無償範囲の軽量化は反映済み。2026-11-16時点で、実端末の約90秒遅延はコールドスタートではなく応答後処理時間が支配的と判明しており、Cloud Tasks経由処理（本番未反映）で応答後CPU制限を回避した上で、RAG分類・生成の処理時間最適化を再計測後に判断する。

### P0-9. Vertex AIモデル・SDKの移行

本番とFirestore `rag_permissions` は `gemini-2.5-flash` を使用している。Google Cloud公式ライフサイクルでは2026-10-16が退役日で、`Gemini 3.5 Flash-Lite` または `Gemini 3.1 Flash-Lite` が移行候補とされている。また現行テストでは `vertexai.rag` の非推奨警告が出ている。

- [x] 移行候補モデルの利用可否を実APIで確認し `gemini-3.5-flash-lite` を選定（2026-09-21）。3系はus-central1生成で404、globalエンドポイントでは3.5/3.1とも生成可。RAG精度・応答時間・費用の定量比較は未実施で、実利用での観察が残課題
- [x] 選定モデルへコード既定値（`settings.google_model_name`）とFirestore free/basic/pro設定を同時更新し、回帰テストと実グラウンディング生成（contexts 2件・confidence 0.85）で確認（2026-09-21）
- [x] 2026-10-16より十分前にCloud Run `chabot-service-00031-v5z` へ反映し、旧モデル既定値依存がないことを確認（Firestore読み戻しで3プランとも新モデル）
- [ ] 代表的な実質問で旧モデル（2.5-flash）との回答品質・レイテンシ・費用を比較し、問題あれば調整する
- [x] 回答生成を `vertexai.generative_models` / `vertexai.rag` からGoogle Gen AI SDKの `VertexRagStore` へ移行し、実コーパスで応答確認
- [x] 分類モデルの旧 `gemini-1.5-flash` 既定値を現行 `gemini-2.5-flash` へ統一
- [ ] RAGコーパス管理スクリプトの `vertexai.rag` をAgent Platformクライアントへ移行する

補足: ローカル個人用 `.env` の `GOOGLE_LOCATION` は2026-09-21に `us-central1` へ修正した。本番Secretも `us-central1` で、RAGコーパス参照・分類はこの地域を維持する。
Gemini 3系（3.5/3.1 flash-lite）は `us-central1` のモデル一覧に表示されるが生成APIは404となり、`global` エンドポイント（enterprise/v1）でのみ生成可能。このため生成クライアントだけ `GOOGLE_GENERATION_LOCATION=global`（既定値）へ分離した。分類はJev前段分類へ置換済み。

---

## 4. 本番決済前の対策（P1）

### P1-1. 認証・アカウント連携

- [x] LINE Login callbackでFirestoreユーザーを検索・作成（コード実装・ローカルテスト済み、本番E2E未確認）
- [x] 仮UUIDの都度発行を廃止し、既存ユーザーIDを再利用（コード実装・ローカルテスト済み、本番E2E未確認）
- [x] LINE Login Refresh TokenをFirestoreへ保存し、更新時にローテーション（コード実装・ローカルテスト済み、本番E2E未確認）
- [x] Refresh TokenをHttpOnly / Secure Cookieで保持し、CookieによるAccess Token自動更新APIを実装（本番反映済み・実LINE E2E未確認）
- [x] LINE LoginのS256 PKCEを正しく実装し、Refresh TokenをJSONへ露出しない（本番開始endpoint確認済み）
- [x] 再フォロー時に既存Firestoreユーザーを再有効化し、unfollow時に全Refresh Tokenを失効（本番反映済み・実LINE E2E未確認）
- [x] Stripe登録リンクでは保存済みRefresh Tokenを自動更新し、未認証時だけLINE Login後に元のプラン登録URLへ戻す（Price IDを本番反映し、未認証HTTP 303を確認済み・実LINE復帰E2Eは未確認）
- [x] Refresh Token / Cookieを7日から30日のローリング期間へ延長し、登録URL・Checkout/status APIアクセス時に更新する
- [ ] ログアウト時のCookie削除・対象Refresh Token即時失効、Access Token最大15分、失効後LINE Login再要求はコード・unit test済み。LINE unfollow時の全Refresh Token失効を含む実端末E2Eは未確認
- [ ] LINE ID → Firestore user ID → Stripe customer IDの一意性を検証
- [x] 公開POST `/subscription/checkout/create` とGET `/subscription/status` の固定 `test_user_id` を実認証へ置換
- [x] 既存友だちにfollowイベントが再発しない場合、最初のトークでfreeユーザーを自動作成してLINE Login・Stripe登録へ引き継げるよう修正（本番反映済み・実端末E2E未確認）
- [x] LINE Login callbackで復帰先Cookieが失われた場合、AccessToken等を含むJSONを画面へ返さず登録リンク再案内HTMLへ変更（Refresh Cookieは設定維持）。2026-09-21修正

### P1-2. Stripe Webhookの信頼性

- [ ] Webhook署名検証をテストモードで実確認
- [x] ビジネス処理失敗時にHTTP 500を返し、Stripeが再送できるレスポンスへ修正
- [ ] `subscription.created/updated/deleted` の保存を修正し再検証（P1-2a）
- [ ] `invoice.paid/payment_failed` の保存を修正し再検証（P1-2a）
- [x] イベントIDをFirestore Transactionで確保し、Cloud Runの複数インスタンス・再起動をまたぐ重複処理を防止
- [x] ハンドラ例外時はfailed状態へ戻し、5分超過したprocessingイベントも再確保可能にする
- [ ] LINE通知失敗をイベント全体の再試行対象にするか、通知outboxへ分離するか決定する
- [ ] Stripe再送時のE2Eテスト
- [ ] ログへStripe payloadや個人情報を過剰出力しないことを確認
- [ ] Checkout完了の即時復旧経路を接続する（2026-10-09レビュー発見）: success_urlはsession_idなしの静的HTMLで、`SubscriptionService.handle_checkout_success`は未接続。Webhook遅延・欠落時はStripe再送（最大3日）待ちとなり、支払い済みユーザーがfree扱いになる窓がある。success_urlへのsession_id付与と完了時の同期、または定期reconciliationを追加する
- [x] 未知Price IDでWebhookが恒久失敗する経路を解消（2026-12-23コード実装・ローカル検証済み・本番反映済み）: subscription系更新・invoice.paid・checkout完了で `get_plan_from_price_id` のValueErrorを警告記録して完了扱いにし、Stripe再送を繰り返さない。

### P1-2a. Stripe実課金への移行計画（2026-12-23）

#### 1. 契約情報の保存を復旧する（最優先）

- [x] `app/services/stripe_service.py` の `_subscription_updates` が必ず出力する `stripe_subscription_created_at` を、`app/repositories/firestore_user_repository.py` の `update_subscription_data` で許可する（2026-12-23コード実装・ローカル検証済み・本番反映済み）。旧契約の遅延イベント判定にも使う。保存許可と書き込み内容のunitテストを追加。
- [ ] 既存テストは保存処理を AsyncMock に置換している。上記イベントで実リポジトリの検証を通し、Firestoreエミュレータでユーザー文書とイベント処理結果を読み戻す。失敗からの再送、同時実行、通知重複も検証する。CIへ `tests/unit/test_services/test_subscription_service.py` を追加済み（2026-12-23）。
- [ ] 稼働版の差分と失敗イベントを読み取り確認し、影響があればStripeの最新状態と照合して復旧対象を確定する。再処理後に未反映・二重通知がないことを確認する。

#### 2. 決済と利用権のずれを防ぐ

- [x] 請求成功・失敗時のプラン解決を見直す（2026-12-23コード実装・ローカル検証済み・本番反映済み）。invoice.paidで最新契約のPriceから有料プランを復元し、支払い成功より古い失敗イベントは無視、契約IDのない請求失敗で既存契約IDを上書きしない。未知Priceは失敗再送にせず完了記録する。
- [x] `checkout.session.completed` ハンドラを追加し、Customer保有ユーザーとmetadata user_idの照合後に `_subscription_updates` で反映する（2026-12-23コード実装・ローカル検証済み・本番反映済み）。成功画面は反映待ちと確認先を案内する文言へ修正。
- [x] `/status` を終了済み以外の最新契約へ拡張し、past_due等の状態・解約予約・新旧請求期間形式を返す（2026-12-23コード実装・ローカル検証済み・本番反映済み）。実効プランとStripe契約の区分表示・定期照合は未実装。

#### 3. 契約管理と登録情報変更を検証する

- [x] 現行の新規Checkoutと既存契約のCustomer Portal経由を維持し、プラン選択画面に「お支払い方法・解約の管理」を独立表示する（2026-12-23コード実装・ローカル検証済み・本番反映済み）。未払い契約もPortal対象とし、`incomplete_expired` を新規登録・Portal双方の終了扱いへ統一した。
- [ ] Stripe側でBasic⇄Proの対象商品・Price、日割り差額、変更の適用日、解約時期、支払い再試行と利用停止の条件を確定する。カード・請求先・メール変更の可否を確認する。LINEブロック後も請求継続はユーザー確認済みの仕様とし、ブロック・再フォローと契約状態の連動は行わない。
- [ ] テストモードで新規2プラン、連打・別タブ・途中離脱、変更両方向、更新失敗→カード変更→再決済、解約予約→撤回、期間満了→再登録を実行する。各段階で請求額・請求回数・契約数・適用日・Firestore・LINE通知・利用上限とコーパスが期待値に一致すること。別ユーザーの契約は参照・変更できないこと。

#### 4. テストデータを分離して段階移行する

- [ ] 現状のユーザー文書はStripe顧客・契約IDをモード別に分けていない。テスト由来のID・権限・未完了Checkout・イベントを棚卸しし、退避と移行を予行する。LINE本人情報、管理者付与、招待、クーポンは保持する。本番でテスト契約を有料判定せず、本人の新規決済で契約できること。
- [x] 異なるモードのStripeイベントを保存前に拒否する（2026-12-23コード実装・ローカル検証済み・本番反映済み）。API鍵のlive/test接頭辞とイベント `livemode` を照合する。
- [ ] `.github/workflows/deploy.yml` のSecret参照を環境別に分離し、切替時の版を固定する。鍵・現行と旧Price・金額・通貨・Portal設定・Webhook送信先と署名を同一アカウント／モードで検証する。
- [ ] 上記合格後に限定公開する。Webhook失敗、反映遅延、契約差異、重複請求を監視し、異常時は新規申込とプラン変更を停止する。既存契約の解約・支払い方法更新・本番Webhook受信を維持し、復旧後の再照合まで予行してから全面公開する。

Stripe公式資料は[環境と鍵](https://docs.stripe.com/keys)、[Portal設定](https://docs.stripe.com/customer-management/configure-portal)、[Webhookの再送・順序](https://docs.stripe.com/webhooks)を参照。

### P1-3. セキュリティ

- [x] サブスクリプション本番展開可否セキュリティレビュー（2026-10-09）: LINE署名検証、LINE Login OIDC（state/nonce/PKCE/公式ID Token検証）、Refresh Token SHA-256保存+ローテーション、Stripe Webhook署名+Firestore冪等性Transaction、使用回数上限のTransaction、Cookie HttpOnly/Secure/SameSite、管理UI IAM+CSRF、秘密情報のGit混入なしを確認。下記の新規指摘4件を追加
- [x] データアクセス周りのセキュリティレビュー（2026-10-05）: usersコレクションへのアクセス経路（LINE Webhook・LINE Login・チャットAPI・管理UI・デプロイ構成）を確認し、未認証での登録ユーザー情報の露呈経路なしを確認。ただしHigh 2件（下記2項目）を指摘
- [x] /api/v1/chat/health/deep の未認証・一般ユーザーアクセス遮断と例外文字列の応答返却廃止（2026-10-05本番反映済み）: get_current_admin依存を追加し、未認証は401・role=userは403でハンドラ以前に拒否されるため外部APIは呼ばれない。例外発生時の応答は固定文字列（RAG/LINE service unavailable）のみで、詳細はログへerror_type記録。追加unit 4件を含む品質ゲート210件成功。Cloud Run chabot-service-00047-kj8（GIT_SHA=515cfe3・GitHub Actions run 37262875869成功）で本番確認済み: /health 200、deep health未認証401、/openapi.json・/docs 404、POST /auth/login 404、デプロイ後ERRORログ0件。管理者（users.role=admin）での200確認は未実施（レビュー指摘H-1）
- [x] 公開BotのOpenAPI（/docs・/redoc・/openapi.json）を本番（APP_ENV=production）で無効化（2026-10-05本番反映済み）: server.pyをcreate_app()へ整理し、production構成でdocs_url/redoc_url/openapi_urlをNoneへ設定。管理アプリと同じ方針。chabot-service-00047-kj8で本番の/docs・/openapi.json 404を確認済み（レビュー指摘H-2）
- [x] Firestore構成でEmail/Passwordログイン（POST /api/v1/auth/login）を404へ隠蔽（2026-10-05本番反映済み）: 依存をget_db→get_optional_dbへ変更しFirestore構成ではPostgreSQLセッション自体を作らないゲートを追加。chabot-service-00047-kj8で本番のPOST /auth/login 404を確認済み
- [x] LINE Login ID TokenをLINE公式検証APIで署名・audience・nonce検証（本番反映済み・実LINE callback E2E未確認）
- [x] state / nonceをインメモリからHttpOnly / Secure短期Cookieへ移行し、Cloud Runインスタンス間の不整合を解消（本番開始endpoint確認済み）
- [ ] LINE Webhookと認証APIへレート制限を追加
- [x] Stripe Webhookへ1MiBのリクエストボディサイズ上限を追加
- [x] 公開チャットAPIへ日次上限を適用し、RAG context metadataの返却を禁止
- [x] JWTとStripe metadataの不要なLINE/email識別子を削除
- [x] JWT追加クレームのPII・予約クレーム上書きを拒否し、Access Token有効期限を設定上も最大15分に制限
- [x] GitHub Actions一時認証JSONをGit/Docker build contextから除外
- [ ] TrustedHostMiddlewareを設定
- [ ] CORSを本番ドメインだけに制限
- [x] Secret ManagerのStripeキーがテストキーであることを値を表示せず確認（2026-08-31）
- [ ] Stripeの商品・Price・Secret Key・Publishable Key・Webhook Secretが同じアカウントおよびSandboxに属することを確認
- [ ] 本番切替時にテストキーと本番キーを混在させない
- [ ] レートリミッターのIP偽装対策（2026-10-09レビュー発見・中）: `app/core/rate_limit.py client_ip`がX-Forwarded-Forの先頭値を採用するが、Cloud Runは実クライアントIPを末尾へ追記するため、先頭値はリクエスト送信者により偽装可能。認証・招待導線のIP別レート制限をXFF偽装で回避できる。末尾値採用またはCloud Run提供値のみ信頼する構成へ修正する
- [ ] 依存関係のピン止めと脆弱性スキャン（2026-10-09レビュー発見・中）: requirements.txtが全て`>=`で未ピン止め。デプロイ毎に最新版がビルドされ、再現性がなく供給網リスクも増える。決済サービスとしてバージョン固定（lock）とpip-audit等の定期的脆弱性スキャンを導入する
- [ ] 本番起動時のプレースホルダー秘密値ガード（2026-10-09レビュー発見・低）: JWT_SECRET_KEYS既定値`your-secret-key-here`・Stripe既定値のままAPP_ENV=productionで起動しても拒否されない。起動時バリデーションで既定値・短い鍵長を拒否する
- [ ] Cloud Schedulerトークン・クリーンアップジョブの修正（2026-10-09レビュー発見・低）: deploy.ymlのsetup-schedulerが`/api/v1/admin/cleanup-tokens`へPOSTするが、該当エンドポイントはコードに存在せず404になる。期限切れRefresh Tokenの削除が一度も実行されていない。エンドポイント実装+OIDCトークン検証、またはジョブ削除

### P1-4. Firestore運用

- [ ] `users` / `rag_permissions` / `usage_daily` のバックアップ方針
- [ ] 古い `usage_daily` の削除ジョブ
- [ ] Firestore読み書き回数と費用の監視
- [ ] 5xx、Webhook失敗、RAG失敗、LINE送信失敗のアラート
- [ ] 構造化ログを導入し、ユーザーIDはマスクする

---

## 5. 推奨する作業順序（2026-08-24時点）

### ✅ Step 1: ローカル変更を安定化（完了）
- [x] Python 3.14環境でgoogle-cloud-firestoreをインストール
- [x] Firestoreのみでアプリを起動できるようPostgreSQL依存を分離
- [x] 回数制御をTransaction化する
- [x] Stripe解約時のユーザー状態を修正する
- [x] Firestore/LINE関連の自動テストを通す（28件成功）

### 🔄 Step 2: Firestore版を本番E2E検証（進行中）
1. [x] Cloud RunサービスアカウントへFirestoreアクセス権を付与・確認（2026-08-17 14:37完了）
2. [x] 安全なRAG処理順を含むPhase 2をCloud Runへデプロイ（`chabot-service-00018-jrs`、`GIT_SHA=f031631`、`/health` HTTP 200、デプロイ後ERRORログ0件）
3. [x] インポートエラー修正（rag_permission.py作成）
4. [x] 現行CI品質ゲートのローカルテスト成功（62件）。PostgreSQL Refresh Tokenを除くunitも91件成功
5. [x] Firestore `chabotline` へ初期データを投入し、3プランを読み戻し確認
6. [ ] free 3件 / basic 100件 / pro 500件を確認
7. [ ] プラン別コーパス切替を確認
8. [ ] LINE実端末でfollow/message/unfollowを確認
9. [x] free/paid両RAGコーパスの存在・ファイル件数を読み取り確認
10. [x] Phase 2導入前からの既存友だちを最初のトークでfree自動登録（本番反映済み・実端末E2E未確認）
11. [x] free / basic・proで生成構成と参照方針を分岐し、freeコーパス根拠・質問への直接回答・共通文体・文字数を維持するテストに成功（`chabot-service-00028-cvl`へ本番反映・実端末E2E未確認）

### Step 2.5: パフォーマンス最適化（本番反映済み・実測比較待ち）

- [x] 直接並列化案の正確性・課金上の問題を確認
- [x] 安全な逐次処理と回帰テストへ戻す
- [x] 共有Firestoreクライアント、重複読取削減、RAG権限キャッシュ、分類クライアント再利用をローカル実装
- [x] 区間別レイテンシログと回帰テストを追加し、CI品質ゲート64件・unit 97件に成功
- [x] 認証永続化とともにCloud Run `chabot-service-00019-dx5` へ反映し、Ready・HTTP 200・ERRORログ0件を確認
- [ ] 本番デプロイ後に実測レイテンシを取得し、Cloud Run設定を含む次の最適化を判断
- [ ] scale-to-zeroからの同時アクセスで確認した一時HTTP 500について、min instance・起動軽量化・最大インスタンス数を比較して対策する

### Step 3: Stripeテストモード

1. [x] Webhookの失敗時非2xx、Firestore冪等性、updated / paidの状態更新を実装・本番反映
2. [x] 固定 `test_user_id` の公開APIを実認証へ置換・本番401確認
3. [x] Basic / Proの商品・Price IDと現行Stripe API鍵のアカウント・テストモードを統一
4. [x] 同じAPI鍵で商品・継続課金Priceを取得確認し、Secret Manager経由でCloud Runへ反映
5. 実LINE認証ユーザーでCheckoutとログイン復帰を検証
6. Webhookのcreated/updated/deleted/paid/payment_failedと再送を検証
7. FirestoreとStripeの整合性を確認
8. 解約後のユーザー状態を確認

### Step 4: 本番化判断

1. [x] 固定テストユーザーを実認証へ置換
2. [x] CIの必須品質ゲートでテスト失敗を許容しない
3. ステージングで回帰テスト
4. Stripe本番キー・Price・Webhookを設定
5. 段階的に本番へ反映し、監視する

---

## 6. PostgreSQL / Cloud SQL移行（保留）

PostgreSQL関連コード、SQLAlchemyモデル、Alembicマイグレーションは将来の移行候補として保持する。ただし現在のリリース条件には含めない。

- [保留] Cloud SQL PostgreSQL 16インスタンス作成
- [保留] VPC Access Connector作成
- [保留] `DATABASE_URL` Secret登録
- [保留] Alembic本番マイグレーション
- [保留] FirestoreからPostgreSQLへのデータ移行
- [保留] PostgreSQL起動時の `init_db()` / `close_db()` 復帰

移行を再開する条件:

- Firestore費用またはクエリ制約が運用上の問題になった場合
- 複雑な集計・トランザクション・監査要件が必要になった場合
- ユーザー数と課金処理が増え、リレーショナル整合性が優先された場合

---

## 7. 完了条件

### Phase 2完了条件

- [x] FirestoreのみでCloud Runが起動し、Ready・`/health` HTTP 200を確認
- [ ] followでユーザーが一意に作成される
- [ ] free/basic/proの回数上限が正しく機能する
- [ ] 同時リクエストでも上限を超えない
- [ ] プラン別コーパスが正しく選択される
- [ ] LINE実端末E2Eが成功する
- [x] CIの自動テストが成功する

### Phase 3完了条件

- [ ] StripeテストモードでCheckoutが成功する
- [ ] Webhook全イベントがFirestoreへ反映される
- [ ] Webhookの重複・再送に耐えられる
- [ ] 支払い失敗と解約のLINE通知が届く
- [ ] 解約後のユーザー状態が仕様どおりになる
- [ ] Stripe / Firestore / LINEの整合性テストが成功する

### Phase 4完了条件

- [ ] サブスクAPIが実ユーザー認証を使用する
- [ ] Stripe本番キーとWebhookが設定される
- [ ] CIが失敗時にデプロイを停止する
- [ ] 監視・アラート・ロールバック手順が整備される
- [ ] 本番で少数ユーザーの段階運用が成功する

---

## 8. 検証コマンド

```bash
# 変更確認
git status --short
git diff --check

# CI品質ゲート（Python 3.11）
pytest \
  tests/unit/test_admin_app_security.py \
  tests/unit/test_admin_ui.py \
  tests/unit/test_admin_api.py \
  tests/unit/test_admin_repositories.py \
  tests/unit/test_build_security.py \
  tests/unit/test_chat_api_security.py \
  tests/unit/test_coupon_service.py \
  tests/unit/test_invite_claim.py \
  tests/unit/test_auth_session.py \
  tests/unit/test_subscription_checkout.py \
  tests/unit/test_stripe_webhook.py \
  tests/unit/test_core/test_line_id_token.py \
  tests/unit/test_clients/test_line.py \
  tests/unit/test_clients/test_vertex_ai.py \
  tests/unit/test_repositories/test_firestore_repositories.py \
  tests/unit/test_services/test_line_webhook_pipeline.py \
  tests/unit/test_services/test_line_service.py \
  tests/unit/test_services/test_line_admin_flows.py \
  tests/unit/test_services/test_rag_service.py \
  tests/unit/test_services/test_firestore_auth_service.py \
  tests/unit/test_services/test_stripe_service.py \
  tests/unit/test_subscription_privacy.py \
  -v --tb=short

# 現行unit全体（保留中のPostgreSQL Refresh Tokenを除外）
pytest tests/unit/ \
  --ignore=tests/unit/test_repositories/test_refresh_token.py \
  -v --tb=short

# 構文確認
python -m compileall -q app scripts

# Firestore初期データ（対象プロジェクトを必ず確認してから実行）
python scripts/setup_firestore_data.py

# Cloud Run確認
gcloud run services describe chabot-service \
  --region=asia-northeast1 \
  --project=takahashi-451312
```

---

## 9. 更新ルール

- 実装しただけでは `[x]` にせず、必要に応じて「コード実装済み・E2E未確認」と分ける。
- 本番環境の状態とローカル作業ツリーの状態を混同しない。
- Stripeテストモードと本番モードを明確に分ける。
- Firestoreが現在の標準であり、Cloud SQLは保留として扱う。
- 管理UI実装前は `app/core/pricing.py` の `DAILY_MESSAGE_LIMITS` を正とする。管理UI実装後は公開済みFirestore設定を運用上の正とし、同定数は安全なfallbackとして維持する。
- 仕様変更時はコード、初期データ、テスト、本ファイルを同時に更新する。

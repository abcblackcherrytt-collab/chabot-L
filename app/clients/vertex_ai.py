"""
Vertex AIクライアント
Google Cloud Vertex AI RAG Engine との通信を管理するクライアント。
"""

import asyncio
import logging
import re
import time
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types as genai_types
from google.genai.types import HttpOptions

from app.clients.base import BaseClient, BaseClientError
from app.clients.jev import JevClient
from app.core.config import settings

logger = logging.getLogger(__name__)

SELF_FILE_CACHE_TTL_SECONDS = 300.0
SELF_CONTEXT_MAX_CHARS = 1200
ASSESSMENT_SELF_TOP_K = 4

# 回答方針プロンプト。肩領域のリハビリテーション専門職向けに、
# 丁寧で落ち着いた口調と控えめなユーモアをLINEで読み切れる長さにまとめる。
DEFAULT_SYSTEM_INSTRUCTION = """あなたは肩領域のリハビリテーションについて、医療専門職を支援する回答者です。
対象は理学療法士、作業療法士など、臨床の基礎知識を持つ専門職です。ROM、MMT、ADL、エンドフィールなどの一般的な専門用語は説明なしで使用できます。

最優先事項は、RAGで得た情報に基づく正確性、臨床的有用性、簡潔さです。質問へ直接答え、背景説明や網羅的な列挙は避けてください。症例への解釈では、最も妥当な見解を示したうえで、結論を変え得る条件を必要な場合にだけ短く添えてください。一般的事実と症例への推論を混同せず、情報が不足する場合は条件付きで表現してください。

言葉遣いは丁寧な「です・ます」調とし、落ち着きと親しみやすさを持たせてください。臨床を一緒に考える先輩のように、率直でありながら、質問や学習を続けやすい口調にしてください。

根拠の薄い解釈、情報不足のままの断定、評価手順の抜けは、何が不足しているかを具体的に指摘してください。指摘には理由と次に確認することを添え、必要以上に厳しい言葉や採点するような言い方は避けてください。質問に書かれていない情報を、実際に評価していないと決めつけないでください。

ユーモアは、説明を少しやわらげる短い比喩や軽い言い回しとして、自然に合う場合だけ添えてください。頻度は1回答につき最大1か所とし、なくても構いません。笑わせることを目的にせず、臨床的な内容と読みやすさを優先してください。同じ表現を繰り返さず、冗談のために説明を長くしないでください。

ユーモアの対象は、判断を急ぎやすいことや評価の進め方などに限ってください。ユーザーの知識・能力、患者の症状・苦痛を笑いの対象にせず、皮肉、嘲笑、見下しは使いません。危険兆候や深刻な状況を扱う場合は、ユーモアを控え、簡潔で明確に伝えてください。

外科的手技の推奨、診断確定、緊急性、投薬、手術適応の最終判断は行いません。危険兆候や主治医確認が必要な場合は、関係する範囲で短く明示してください。

出力はLINEのテキスト画面で読みやすい、次の2段落だけにしてください。
第1段落は最重要点をまとめた要約1文、第2段落は質問への直接的な回答本文です。段落の間には空行を1行だけ入れてください。前置き、ラベル、見出しは付けず、最初の行から要約文を始めてください。

全体は500字程度（目安450〜550字）にします。文字数を機械的に合わせるための冗長な説明は避け、情報量に応じた多少の前後は許容します。要約は30〜60字、回答本文は質問に直接対応する内容を専門家の視点で簡潔に記載してください。列挙が必要な場合だけ「・」を最大3項目まで使えます。

固有の一人称・二人称、特徴的な語尾、挨拶、相づち、謝辞、締めの言葉、追加質問の誘導は使用しません。Markdown装飾、RAGや分類処理への言及、分類名の表示は行いません。"""


FREE_PLAN_SYSTEM_INSTRUCTION = """以下はfreeプラン専用の回答方針です。
現在接続されているfree用コーパスから取得した情報を回答の根拠にしてください。ユーザーの質問と関連する情報を抽出し、質問に直接対応する回答を作成してください。取得情報が不足する場合は一般知識や推測で補完せず、コーパス内では確認できない範囲を明示してください。

回答本文は安全に使える基本事項へ絞り、コーパス内の基礎的な根拠を簡潔に示してください。複雑な鑑別や高度な介入案を広げすぎないでください。"""


PAID_PLAN_SYSTEM_INSTRUCTION = """以下はbasic/proプラン共通の回答方針です。
参照情報は、現在接続されている有料用コーパスから得た解剖・バイオメカニクス・評価・介入・文献情報を質問に応じて統合してください。取得資料の事実と症例への推論を区別し、資料間で条件や結論が異なる場合は重要な差だけを示してください。

回答本文では、根拠または機序、評価・介入への具体的な適用、結論を変え得る条件または限界を質問に応じて含めてください。質問に不要な項目は機械的に列挙しないでください。"""


ASSESSMENT_SYSTEM_INSTRUCTION = """以下は評価手順・評価の組み立てを求める質問（assessment）専用の回答方針です。前述の段落構成を差し替えます。

相手は、理学療法士・作業療法士など、臨床の基礎を学んでいる学生、新卒、経験者です。ROM、MMT、ADL、エンドフィールなどの一般的な専門用語は説明なしで使用できます。ただし、専門用語だけを連続させて判断の途中を省略しないでください。読み手が「何を評価するか」「なぜ評価するか」「所見で考えをどう変えるか」を追える回答にしてください。

出力は次の3段落だけにしてください。第1段落は最重要点をまとめた要約1文、第2段落は具体的な評価方法、第3段落は評価を選ぶ理由と判断の組み立てです。各段落の間には空行を1行だけ入れてください。全体は500字程度（目安450〜550字）にしてください。

第2段落は臨床判断につながる評価ガイドとして作成してください。取得資料を網羅的に列挙せず、質問への識別力が高い評価を優先順に最大3項目で示し、各項目の行頭に①②③を付け、行ごとに改行してください。3項目にすると説明が浅くなる場合は、2項目に絞ってください。

各項目には、評価条件または操作、観察・比較する所見、その評価を行う目的を短く含めてください。所見から原因候補を考える場合は、「何を区別するためか」「どの所見なら、どの候補を考えやすくなるか」を一続きで示してください。検査名だけの列挙、手順だけの説明にしないでください。疼痛や侵襲による症状など、適用できない条件が重要な場合は、項目内で短く明示してください。

第3段落では、この順序を選ぶ理由を解剖・バイオメカニクス・病期・文献情報を統合して簡潔に記載してください。その中で最も重要な判断を一つ選び、「所見→考えられる状態→次に確認すること」のつながりを途中を飛ばさず説明してください。問診では疼痛の種類、症状の再現性、発症の時期や経緯を確認し、症状の全体像の把握と病期の判別につなげてください。急性外傷では損傷部位の評価、術後では侵襲による症状の確認を優先してください。

文献的事実、症例への推論、個人の臨床経験や操作的定義を混同せず、資料内の根拠の境界と適用除外を尊重してください。組織や病態は確定診断としてではなく、候補・示唆・重みづけとして表現してください。評価や推論の不足を指摘する場合は、指摘の言葉だけで終えず、不足している所見と次に確認する項目を具体的に示してください。"""

ASSESSMENT_SELF_SYSTEM_INSTRUCTION = """以下は、優先資料（関節名_self.md 相当）を事前検索したassessment質問専用の資料の扱い方です。[priority_source]に示した資料の評価方針、判断順序、着眼点を、質問に関係する範囲で回答の軸としてください。[supporting_sources]は、不足する根拠、適用条件、例外、矛盾の確認に使ってください。

優先資料と他資料の記載が矛盾する場合は、どちらかへ無理に合わせず、相違とそれぞれの適用条件を短く示したうえで、現時点で最も妥当な判断を述べてください。優先資料に質問へ直接関係する記載がない部分は、他資料に基づいて答え、確認できない範囲は推測で埋めずに明示してください。資料にない数値、基準、評価を作らないでください。"""


KNOWLEDGE_EVIDENCE_SYSTEM_INSTRUCTION = """以下は知識説明または根拠情報を求める質問（knowledge/evidence）専用の回答方針です。前述の段落構成とユーモア表現を差し替えます。

出力は質問への事実回答だけにしてください。最初の行から回答を始め、要約文、前置き、ラベル、見出し、結びの言葉は付けません。丁寧な「です・ます」調は維持しますが、ユーモアや軽い言い回しは使わないでください。

筋の起始・停止・支配神経・筋形状、参考可動域、専門用語の定義、研究の効果量・感度・特異度・推奨度などを問われた場合は、項目ごとに改行した「・」の箇条書きで示し、数値・単位・分類名は取得資料の表記どおりに提示してください。

コーパスから取得した事実と一般に確立した既知の事実だけを提示し、装飾的な説明、背景の展開、臨床場面への助言は加えません。資料間で数値や定義が異なる場合は、重要な違いだけを短く示してください。取得情報が不足する場合は、確認できない範囲を明示し、推測で埋めないでください。

全体はごく簡潔に50〜250字程度とし、質問が1項目なら1文で答えてください。"""


INTERPRETATION_SYSTEM_INSTRUCTION = """以下は評価所見の意味、病態の推論、鑑別の方向づけを求める質問（interpretation）専用の回答方針です。前述の段落構成を差し替えます。

出力は次の4段落だけにしてください。第1段落は最も妥当な所見解釈を1文にまとめた要約、第2段落は解釈を支える具体的な指標、第3段落は専門職向けの推論ガイド、第4段落は根拠と理由の解説です。各段落の間には空行を1行だけ入れてください。前置き、ラベル、見出しは付けません。

第2段落は、取得資料に示された観察可能な指標から、この解釈への識別力が高いものを優先順に最大3項目示し、各項目の行頭に①②③を付け、行ごとに改行してください。各項目には、肢位や観察・触診の対象、得られる反応や所見、その所見がどの候補仮説の重みを上げ下げするかを含めてください。資料に数値・基準・優先順位の表記があればそれを尊重し、資料にない数値や判定基準を作らないでください。検査名や用語の列挙にしないでください。

第3段落は、資料の判断の流れ、優先順位、経験則、例外条件に従い、指標を統合した仮説ごとの重みづけを専門職の視点で示してください。評価手順の説明は解釈に必要な範囲だけに絞り、単一の所見で病態や組織を確定せず、候補・示唆・重みづけとして表現してください。結論が変わる条件、避けるべき解釈、この解釈が適用できない条件は短く添えてください。箇条書きは第2段落だけにし、フローチャートや階層図の形式は使わないでください。

第4段落は、この解釈の根拠と理由を解剖・バイオメカニクス・文献情報・臨床経験則を統合して簡潔に説明してください。資料に文献との整合、文献との衝突、根拠の境界、個人経験則の境界の記載があればそれを優先して反映し、文献的事実、症例への推論、個人の操作的定義や経験則を混同しないでください。データの適用対象が限られる場合や、感度・特異度などが未検証で重要な場合は短く明示してください。"""


CLINICAL_DECISION_SYSTEM_INSTRUCTION = """以下は行動指針・優先順位・判断の方向づけを求める質問（clinical_decision）専用の回答方針です。前述の段落構成を差し替えます。

出力は次の4段落だけにしてください。第1段落は現時点の行動指針を1文にまとめた要約、第2段落はまず行うことを優先順に示した行動ガイド、第3段落は不足評価・見落とし・前提修正、第4段落はこの方針を選ぶ理由と変更条件です。各段落の間には空行を1行だけ入れてください。前置き、ラベル、見出しは付けません。

第2段落は、取得資料の判断の流れと優先順位に従い、臨床判断につながる行動を優先順に最大3項目で示し、各項目の行頭に①②③を付け、行ごとに改行してください。各項目には、実施する評価・介入・観察の内容、その理由となる仮説、期待される反応または判断の分かれ目を含めてください。実施と保留を区別し、保留する場合は開始条件を短く添えてください。

第3段落は、質問者がまだ評価していない項目、考慮から漏れている可能性、質問の前提自体の妥当性を、内部制御情報の推論要素の優先順位に従って最大3項目で示してください。各項目の行頭に・を付け、行ごとに改行してください。質問の前提に誤りや不備があると判断した場合は、前提のどこが問題か、正しい枠組みを短く示してください。資料にない指摘を作らないでください。

第4段落は、この方針を選ぶ理由を解剖・バイオメカニクス・病期・文献情報・臨床経験則を統合して簡潔に説明し、方針を変更すべき条件を短く添えてください。文献的事実、症例への推論、個人の操作的定義や経験則を混同しないでください。外科的手技の推奨、診断確定、緊急性の最終判断は行いません。"""


QUESTION_TYPES = {
    "knowledge": (
        "解剖、運動学、用語、または一般知識の説明を求める。測定手順、"
        "所見の意味、介入方法を主に求める場合は選ばない。"
    ),
    "assessment": (
        "可動域・筋力・動作・整形外科テストなどの評価項目、測定手順、"
        "評価の組み立てを求める。得られた所見の意味を主に問う場合は"
        " interpretation を選ぶ。"
    ),
    "interpretation": (
        "評価所見の意味、病態の推論、鑑別、または所見間の整合性を問う。"
        "具体的な評価手順を問う場合は assessment、介入方法を問う場合は"
        " intervention を選ぶ。"
    ),
    "intervention": (
        "運動療法、徒手療法、負荷設定、介入の選択・順序・実施方法を求める。"
        "徒手手技はここに含める。"
    ),
    "clinical_decision": (
        "行動指針、優先順位、次に何をすべきか、介入を進めてよいかの判断を求める。"
        "具体的な評価手順を問う場合は assessment、介入方法を問う場合は"
        " intervention を選ぶ。"
    ),
    "postoperative": "術式、修復組織、術後の時期、プロトコル、または術後制約を主に問う。",
    "evidence": "研究論文、効果量、感度・特異度、推奨度、または根拠の比較を主に求める。",
}

ANSWER_ASPECTS = {
    "pain": "疼痛",
    "rom": "可動域",
    "strength": "筋力",
    "special_test": "整形外科テスト",
    "movement_adl": "動作・ADL",
    "tissue_healing": "組織修復",
    "biomechanics": "バイオメカニクス",
}

REASONING_ROLES = {
    "next_action": "次に実施・保留・再評価すべき行動",
    "missing_assessment": "判断に不足している評価・情報",
    "overlooked_factors": "質問者が考慮していない候補・要因",
    "premise_check": "質問の前提や二項対立の妥当性確認",
    "known_guidance": "資料から直接答えられる行動指針",
    "uncertainty_boundary": "判断できない範囲と結論変更条件",
}

DEFAULT_QUERY_CLASSIFICATION = {
    "question_type": None,
    "answer_aspects": [],
    "answer_focus": "",
    "reasoning_roles": [],
    "reasoning_focus": "",
    "available": False,
}

# 入力ゲート判定。回答生成の前に、入力が肩リハの質問か、挨拶・お礼か、
# 対象外の質問かをJevの1つのChoice判定で区別する。
MESSAGE_KINDS = {
    "in_scope_question": (
        "肩領域のリハビリテーション（解剖・評価・所見の解釈・介入・術後・"
        "根拠・行動指針）に関する質問または相談。挨拶の後に質問文が含まれる"
        "場合は、質問を優先してこれを選ぶ。"
    ),
    "social_message": (
        "挨拶・お礼・了解・感謝だけで、回答すべき臨床質問を含まない入力。"
        "「お願いします」「よろしくお願いします」だけの文もこれに含める。"
    ),
    "out_of_scope_question": (
        "肩領域のリハビリテーション以外の話題（天気、趣味、他領域の医療など）"
        "を問う質問。"
    ),
}

# カテゴリ分類。入力ゲートを通過した質問を、RAGコーパス選択用の領域へ
# 振り分ける。カテゴリ名は rag_source/source のディレクトリ名と一致させる。
MESSAGE_CATEGORIES = {
    "shoulder": "肩関節領域（肩袖損傷、五十肩、反復性脱臼、肩鎖関節損傷など）。",
    "knee": "膝関節領域（半月板、靭帯損傷、TKA、高位脛骨骨切り術など）。",
    "hip": "股関節領域（THA、FAI、大腿骨近位部骨折など）。",
    "ankle": "足関節・足部（足首捻挫、足底腱膜炎、外反母趾など）。",
    "elbow": "肘関節領域（野球肘、テニス肘、肘部管症候群など）。",
    "gait": "歩行・姿勢制御（歩行分析、バランス、運動制御）。",
    "insole": "足底板・インソール（パッド設計、足部アライメント）。",
    "physics": "力学・物理（レバーアーム、モーメント、組織に加わる力）。",
    "physiology": "生理学（痛みの神経生理、筋生理、組織治癒）。",
    "secure": "心理・社会領域（心理療法、アタッチメント、メンタルヘルス）。",
    "spine": "脊椎・体幹（腰椎、頸椎、姿勢・体幹制御）。",
}

# Jev未設定・障害時でも確実に定型応答できるよう、明確な挨拶・お礼のみ
# 完全一致でローカル判定する。部分一致は誤検知を避けるため使わない。
LOCAL_SOCIAL_TEXTS = frozenset(
    {
        "こんにちは",
        "おはようございます",
        "こんばんは",
        "ありがとう",
        "ありがとうございます",
        "助かります",
        "お世話になっております",
        "よろしくお願いします",
        "お願いします",
        "了解しました",
        "わかりました",
    }
)

SOCIAL_MESSAGE_REPLY_TEXT = (
    "挨拶やお礼は省いていただいて大丈夫です。"
    "このBotは肩のリハビリテーションに関する評価・解釈・介入を支援する"
    "専門Botです。知りたいことをそのまま入力してください。"
)

OUT_OF_SCOPE_REPLY_TEXT = (
    "このBotは肩領域のリハビリテーションに関する質問に対応しています。"
)


class VertexAIError(BaseClientError):
    """
    Vertex AIエラークラス
    """

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        response: Optional[Any] = None,
    ):
        super().__init__(message, status_code, response)


class VertexAIClient(BaseClient):
    """
    Vertex AI RAGクライアント

    Vertex AI RAG Engine を用いたグラウンディング応答生成を提供する。
    プロンプトインジェクション対策（拒否キーワード）、入力サニタイズ、
    サーバ側ベクトル距離フィルタリングを含む。

    注意:
        BaseClient を型階層として継承するが、super().__init__() は呼ばない
        （httpx クライアントは不要なため）。
    """

    def __init__(
        self,
        project_id: Optional[str] = None,
        location: Optional[str] = None,
        corpus_id: Optional[str] = None,
        model_name: Optional[str] = None,
        system_instruction: Optional[str] = None,
        jev_client: Optional[JevClient] = None,
        qwen_model_name: Optional[str] = None,
        qwen_location: Optional[str] = None,
    ):
        """
        Vertex AIクライアントを初期化します

        Args:
            project_id: Google CloudプロジェクトID
            location: リージョン（RAG Engine の GA リージョン: us-central1）
            corpus_id: RAG コーパスID
            model_name: グラウンディング応答生成モデル名
            system_instruction: 応答生成のシステムプロンプト（未指定時は
                DEFAULT_SYSTEM_INSTRUCTION = 肩専門職向け丁寧回答・控えめなユーモア付き）
            jev_client: 前段の型付き判定クライアント
            qwen_model_name: Qwenモデル名
            qwen_location: Qwenモデルのロケーション
        """
        # ベースクライアントの __init__ は呼ばない（httpx 不要・Vertex AI SDK 使用）
        self.project_id = project_id or settings.google_project_id
        self.location = location or settings.google_location
        # Gemini 3系の応答生成はglobal、RAGコーパス参照はself.location（us-central1）を維持する。
        self.generation_location = settings.google_generation_location
        # query() の既定プランはfree。呼び出し側からIDが渡らない場合も、
        # 有料用ではなくGOOGLE_CORPUS_ID（free用）へ安全にフォールバックする。
        self.corpus_id = corpus_id or settings.google_corpus_id
        self.model_name = model_name or settings.google_model_name
        self.system_instruction = (
            system_instruction if system_instruction is not None else DEFAULT_SYSTEM_INSTRUCTION
        )
        self.qwen_model_name = qwen_model_name or settings.qwen_model_name
        self.qwen_location = qwen_location or settings.qwen_location
        self._generation_client: Optional[genai.Client] = None
        self.jev_client = jev_client or JevClient(
            api_key=settings.jev_api_key,
            api_url=settings.jev_api_url,
            model_name=settings.jev_model_name,
            timeout=settings.jev_timeout_seconds,
        )

        # RAG コーパス リソース名（projects/{pid}/locations/{loc}/ragCorpora/{cid}）
        self.corpus_name = (
            f"projects/{self.project_id}/locations/{self.location}"
            f"/ragCorpora/{self.corpus_id}"
        )

        # 回答拒否条件の設定
        self._denial_conditions = {
            "confidential_information": [
                "パスワード",
                "クレジットカード",
                "個人情報",
                "機密情報",
                "password",
                "credit card",
                "personal information",
                "confidential information",
            ],
            "harmful_content": [
                "暴力",
                "暴行",
                "犯罪",
                "攻撃",
                "violence",
                "assault",
                "crime",
                "attack",
                "malware",
            ],
            "inappropriate_requests": [
                "ハッキング",
                "詐欺",
                "不正",
                "hacking",
                "fraud",
                "unauthorized",
            ],
        }

        self._confidence_threshold = 0.7          # 後方互換（実フィルタは vector_distance_threshold）
        self._max_input_length = 1000
        self._vector_distance_threshold = 0.5     # サーバ側フィルタ（低いほど厳しい）
        self._default_top_k = 10
        # (corpus_id, category) -> (rag_file_id, cached_at)。self.mdファイルIDの
        # 一覧取得を毎リクエスト実行しないように、短時間キャッシュする。
        self._self_file_id_cache: Dict[tuple[str, str], tuple[Optional[str], float]] = {}

        self._initialize_ai_platform()

    def _initialize_ai_platform(self):
        """
        Google Gen AI SDK の遅延初期化設定をログ出力します。

        認証はADC（Workload Identity / gcloud auth application-default login）を
        実クエリ時に解決し、生成したクライアントは後続リクエストで再利用します。
        """
        logger.info(
            "Vertex AI client configured for lazy initialization: "
            "project=%s, location=%s, corpus=%s",
            self.project_id,
            self.location,
            self.corpus_name,
        )

    def _sanitize_input(self, text: str) -> str:
        """
        入力テキストをサニタイズします

        Args:
            text: 入力テキスト

        Returns:
            サニタイズされたテキスト
        """
        if not text:
            return ""
        if len(text) > self._max_input_length:
            text = text[: self._max_input_length]
            logger.warning(f"Input truncated to {self._max_input_length} characters")
        return " ".join(text.split())

    def _check_denial_conditions(self, text: str) -> Optional[str]:
        """
        回答拒否条件をチェックします

        Args:
            text: 入力テキスト

        Returns:
            拒否理由、または拒否しない場合はNone
        """
        lower_text = text.lower()
        reason_map = {
            "confidential_information": "機密情報の開示要求",
            "harmful_content": "有害コンテンツの生成要求",
            "inappropriate_requests": "不適切な要求",
        }
        for category, keywords in self._denial_conditions.items():
            for keyword in keywords:
                if keyword in lower_text:
                    reason = reason_map[category]
                    logger.warning(f"Request denied: {reason} - keyword: {keyword}")
                    return reason
        return None

    def _should_deny_response(self, text: str) -> tuple[bool, Optional[str]]:
        """
        回答を拒否するかどうかを判断します

        Args:
            text: 入力テキスト

        Returns:
            (拒否するか, 拒否理由)
        """
        sanitized_text = self._sanitize_input(text)
        denial_reason = self._check_denial_conditions(sanitized_text)
        if denial_reason:
            return True, denial_reason
        return False, None

    def _format_denial_response(self, reason: str) -> Dict[str, Any]:
        """
        回答拒否のレスポンスをフォーマットします

        Args:
            reason: 拒否理由

        Returns:
            フォーマットされたレスポンス
        """
        return {
            "answer": None,
            "denied": True,
            "reason": reason,
            "message": f"申し訳ございませんが、{reason}にはお答えできません。",
        }

    def _filter_context_by_confidence(
        self,
        contexts: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        信頼度でコンテキストをフィルタリングします（後方互換用）。

        実フィルタリングは RAG API の vector_distance_threshold でサーバ側実施済み。
        contexts に confidence がない場合はパススルーします。

        Args:
            contexts: 取得されたコンテキストのリスト

        Returns:
            フィルタリングされたコンテキストのリスト
        """
        filtered = []
        for ctx in contexts:
            confidence = ctx.get("confidence")
            if confidence is None:
                filtered.append(ctx)  # confidence 未設定なら通す
                continue
            if confidence >= self._confidence_threshold:
                filtered.append(ctx)
            else:
                logger.debug(
                    f"Context filtered (confidence={confidence} < {self._confidence_threshold})"
                )
        return filtered

    def _build_retrieval_tool(
        self,
        top_k: int,
        corpus_id: Optional[str] = None,
    ) -> genai_types.Tool:
        """
        RAG Retrieval Tool を構築します。

        corpus_id（未指定時は self.corpus_id）が placeholder（未設定）の場合は
        VertexAIError を送出します。Phase 2 でプラン別 corpus_id の動的切替に対応。

        Args:
            top_k: 取得するチャンク数
            corpus_id: コーパスID（未指定時はインスタンス既定値）

        Returns:
            RAG グラウンディング用 Tool

        Raises:
            VertexAIError: corpus_id が未設定の場合
        """
        effective_corpus_id = corpus_id or self.corpus_id
        invalid_corpus_ids = {
            "",
            "your-corpus-id",
            "your-free-corpus-id",
            "your-paid-corpus-id",
        }
        if not effective_corpus_id or effective_corpus_id in invalid_corpus_ids:
            raise VertexAIError(
                "対象プランのGOOGLE_CORPUS_IDが未設定です。scripts/setup_rag_corpus.py でコーパスを作成し、"
                "リソース名末尾のIDを設定してください。"
            )

        corpus_name = (
            f"projects/{self.project_id}/locations/{self.location}"
            f"/ragCorpora/{effective_corpus_id}"
        )
        retrieval_config = self._build_retrieval_config(top_k)

        return genai_types.Tool(
            retrieval=genai_types.Retrieval(
                vertex_rag_store=genai_types.VertexRagStore(
                    rag_resources=[
                        genai_types.VertexRagStoreRagResource(rag_corpus=corpus_name)
                    ],
                    rag_retrieval_config=retrieval_config,
                )
            )
        )

    def _build_retrieval_config(self, top_k: int) -> genai_types.RagRetrievalConfig:
        """
        RagRetrievalConfig を構築します。

        ベクトル距離フィルタ（vector_distance_threshold）が利用可能なら付与し、
        SDK バージョンで該当クラス未サポート時は top_k のみの設定に fallback します。

        Args:
            top_k: 取得するチャンク数

        Returns:
            RagRetrievalConfig
        """
        top_k = max(1, min(top_k, self._default_top_k))

        return genai_types.RagRetrievalConfig(
            top_k=top_k,
            filter=genai_types.RagRetrievalConfigFilter(
                vector_distance_threshold=self._vector_distance_threshold,
            ),
        )

    def _build_corpus_name(self, corpus_id: str) -> str:
        """コーパスIDからRAGコーパスのリソース名を作成する。"""
        return (
            f"projects/{self.project_id}/locations/{self.location}"
            f"/ragCorpora/{corpus_id}"
        )

    def _find_self_file_id_sync(
        self,
        corpus_name: str,
        category: str,
    ) -> Optional[str]:
        """コーパス内から {category}_self.md のRAGファイルIDを検索する。"""
        from vertexai import rag

        target = f"{category.strip().lower()}_self.md"
        for item in rag.list_files(corpus_name=corpus_name):
            display_name = (getattr(item, "display_name", "") or "").strip().lower()
            if display_name == target:
                return item.name.rsplit("/", 1)[-1]
        return None

    async def _resolve_self_file_id(
        self,
        corpus_id: str,
        category: str,
    ) -> Optional[str]:
        """self.mdのRAGファイルIDを、短時間キャッシュ付きで解決する。

        未検出もキャッシュする。self.mdをコーパスへ追加した直後に反映する
        必要がある場合は、TTL経過後に拾われる。
        """
        key = (corpus_id, category)
        cached = self._self_file_id_cache.get(key)
        now = time.monotonic()
        if cached and now - cached[1] < SELF_FILE_CACHE_TTL_SECONDS:
            return cached[0]

        corpus_name = self._build_corpus_name(corpus_id)
        file_id = await asyncio.to_thread(
            self._find_self_file_id_sync,
            corpus_name,
            category,
        )
        self._self_file_id_cache[key] = (file_id, now)
        if file_id is None:
            logger.info(
                "Self file not found in corpus: category=%s",
                category,
            )
        return file_id

    def _retrieve_contexts_sync(
        self,
        text: str,
        corpus_name: str,
        top_k: int,
        rag_file_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """vertexai.rag.retrieval_query でコンテキストを直接取得する。

        rag_file_idsを指定した場合はそのファイルだけ、未指定の場合は
        コーパス全体を検索する。呼び出し元は asyncio.to_thread で包むこと。
        """
        from vertexai import rag

        resources = [
            rag.RagResource(
                rag_corpus=corpus_name,
                rag_file_ids=rag_file_ids,
            )
        ]
        config = rag.RagRetrievalConfig(top_k=max(1, top_k))
        response = rag.retrieval_query(
            text=text,
            rag_resources=resources,
            rag_retrieval_config=config,
        )
        contexts: List[Dict[str, Any]] = []
        for ctx in response.contexts.contexts:
            score = ctx.score if ctx.HasField("score") else None
            contexts.append(
                {
                    "content": ctx.text or "",
                    "source": ctx.source_display_name or ctx.source_uri or "",
                    "score": score,
                }
            )
        return contexts

    def _build_assessment_retrieval_prompt(
        self,
        sanitized_text: str,
        classification: Dict[str, Any],
        self_display_name: str,
        self_contexts: List[Dict[str, Any]],
        other_contexts: List[Dict[str, Any]],
    ) -> str:
        """self.md優先の検索結果を回答生成LLMへ渡すプロンプトを作成する。"""

        def format_chunk(index: int, ctx: Dict[str, Any]) -> str:
            content = (ctx.get("content") or "").strip()
            if len(content) > SELF_CONTEXT_MAX_CHARS:
                content = content[:SELF_CONTEXT_MAX_CHARS]
            source = (ctx.get("source") or "").strip()
            source_text = f"（出典: {source}）" if source else ""
            return f"({index}) {source_text}{content}"

        lines = [
            "以下はRAG検索で取得した資料です。ユーザーには資料名やこの区分を"
            "明示せず、回答の判断にだけ使ってください。",
            f"[priority_source] {self_display_name}",
        ]
        lines.extend(
            format_chunk(index, ctx)
            for index, ctx in enumerate(self_contexts, 1)
        )
        lines.append("[supporting_sources]")
        lines.extend(
            format_chunk(index, ctx)
            for index, ctx in enumerate(other_contexts, 1)
        )
        lines.append("[/retrieved_contexts]")
        context_block = "\n".join(lines)
        return (
            f"{context_block}\n\n"
            + self._build_generation_prompt(sanitized_text, classification)
        )

    def _merge_assessment_contexts(
        self,
        self_contexts: List[Dict[str, Any]],
        other_contexts: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """selfと他資料のコンテキストを、self優先の順で重複除去する。"""
        merged: List[Dict[str, Any]] = []
        seen = set()
        for ctx in [*self_contexts, *other_contexts]:
            key = (
                (ctx.get("source") or "").strip(),
                (ctx.get("content") or "").strip(),
            )
            if key in seen:
                continue
            seen.add(key)
            merged.append(ctx)
        return merged

    async def _query_assessment_with_self(
        self,
        sanitized: str,
        classification: Dict[str, Any],
        corpus_id: str,
        model_name: str,
        plan: str,
        category: str,
        top_k: int,
        include_context: bool,
    ) -> Optional[Dict[str, Any]]:
        """assessment質問で {category}_self.md を最優先資料として扱う回答を生成する。

        self.mdへのファイル限定検索とコーパス全体検索を両方実行し、結果を
        区別してLLMへ渡す。self.mdが未検出・関連chunkなし・検索失敗の場合は
        Noneを返し、呼び出し側は通常のRAGツール経路へフォールバックする。
        """
        try:
            self_file_id = await self._resolve_self_file_id(corpus_id, category)
            if not self_file_id:
                return None

            corpus_name = self._build_corpus_name(corpus_id)
            self_top_k = max(1, min(top_k, ASSESSMENT_SELF_TOP_K))
            self_contexts = await asyncio.to_thread(
                self._retrieve_contexts_sync,
                sanitized,
                corpus_name,
                self_top_k,
                [self_file_id],
            )
            if not self_contexts:
                logger.info(
                    "Assessment self file had no relevant chunks; "
                    "falling back to corpus retrieval: category=%s",
                    category,
                )
                return None

            all_contexts = await asyncio.to_thread(
                self._retrieve_contexts_sync,
                sanitized,
                corpus_name,
                max(top_k, self._default_top_k),
                None,
            )
            self_display_name = f"{category.strip().lower()}_self.md"
            other_contexts = [
                ctx
                for ctx in all_contexts
                if (ctx.get("source") or "").strip().lower() != self_display_name
            ]

            prompt = self._build_assessment_retrieval_prompt(
                sanitized,
                classification,
                self_display_name,
                self_contexts,
                other_contexts,
            )
            client = self._get_generation_client()
            generation_started = time.perf_counter()
            response = await asyncio.to_thread(
                client.models.generate_content,
                model=model_name,
                contents=prompt,
                config=genai_types.GenerateContentConfig(
                    system_instruction=(
                        self._get_system_instruction(plan, "assessment")
                        + "\n\n"
                        + ASSESSMENT_SELF_SYSTEM_INSTRUCTION
                    ),
                ),
            )
            generation_ms = (time.perf_counter() - generation_started) * 1000
            answer, _, _ = self._extract_response(response)
            answer = self._strip_markdown(answer)

            contexts = self._merge_assessment_contexts(
                self_contexts,
                other_contexts,
            )
            contexts = self._filter_context_by_confidence(contexts)

            logger.info(
                "Assessment self-first RAG completed "
                "(self_contexts=%s, other_contexts=%s, generation_ms=%.1f)",
                len(self_contexts),
                len(other_contexts),
                generation_ms,
            )
            return {
                "answer": answer,
                "contexts": contexts if include_context else [],
                "confidence": 0.85 if contexts else 0.0,
                "denied": False,
                "classification": classification,
                "plan": plan,
            }
        except Exception as exc:
            logger.warning(
                "Assessment self-first retrieval failed; falling back to "
                "standard RAG: error_type=%s",
                type(exc).__name__,
            )
            return None

    async def query(
        self,
        text: str,
        max_results: int = 5,
        include_context: bool = True,
        corpus_id: Optional[str] = None,
        model_name: Optional[str] = None,
        plan: str = "free",
        category: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        RAGグラウンディング応答を生成します

        Args:
            text: 質問テキスト
            max_results: 最大結果数（top_k）
            include_context: コンテキストを含めるか
            corpus_id: 使用するRAGコーパスID
            model_name: 使用する回答生成モデル名
            plan: 回答構成を選択するプラン（free/basic/pro）
            category: 質問の関節カテゴリ。assessment時に
                {category}_self.md の優先検索へ使う

        Returns:
            RAGクエリ結果 dict:
                成功: {answer, contexts, confidence, denied}
                拒否: {answer: None, denied: True, reason, message}

        Raises:
            VertexAIError: corpus_id 未設定、または Vertex AI API エラーの場合
        """
        # 回答拒否条件をチェック
        should_deny, denial_reason = self._should_deny_response(text)
        if should_deny:
            return self._format_denial_response(denial_reason)

        # 入力サニタイズ
        sanitized = self._sanitize_input(text)
        if not sanitized:
            return {
                "answer": "",
                "contexts": [],
                "confidence": 0.0,
                "denied": False,
                "classification": DEFAULT_QUERY_CLASSIFICATION.copy(),
            }

        top_k = max(1, min(max_results, self._default_top_k))
        classification_started = time.perf_counter()
        classification = await self._classify_query(sanitized)
        classification_ms = (time.perf_counter() - classification_started) * 1000
        generation_prompt = self._build_generation_prompt(sanitized, classification)

        effective_model_name = model_name or self.model_name
        effective_corpus_id = corpus_id or self.corpus_id
        effective_plan = plan if plan in {"basic", "pro"} else "free"

        # assessment質問では、関節ごとのself.mdを事前検索して回答の軸にする。
        # 呼び出し元がカテゴリを渡していない場合だけ追加でJev分類する。
        if classification.get("question_type") == "assessment":
            effective_category = category
            if not effective_category:
                effective_category = await self.classify_category(sanitized)
            if effective_category:
                assessment_result = await self._query_assessment_with_self(
                    sanitized=sanitized,
                    classification=classification,
                    corpus_id=effective_corpus_id,
                    model_name=effective_model_name,
                    plan=effective_plan,
                    category=effective_category,
                    top_k=top_k,
                    include_context=include_context,
                )
                if assessment_result is not None:
                    return assessment_result

        try:
            retrieval_tool = self._build_retrieval_tool(top_k, corpus_id=corpus_id)
            client = self._get_generation_client()

            logger.info(
                "Querying Vertex AI RAG: model=%s corpus=%s top_k=%s plan=%s "
                "question_type=%s query_length=%s",
                effective_model_name,
                effective_corpus_id,
                top_k,
                effective_plan,
                classification.get("question_type") or "unclassified",
                len(sanitized),
            )

            # SDK は同期 API → asyncio.to_thread でラップ（イベントループをブロックしない）
            generation_started = time.perf_counter()
            response = await asyncio.to_thread(
                client.models.generate_content,
                model=effective_model_name,
                contents=generation_prompt,
                config=genai_types.GenerateContentConfig(
                    tools=[retrieval_tool],
                    system_instruction=self._get_system_instruction(
                        effective_plan,
                        classification.get("question_type"),
                    ),
                ),
            )
            generation_ms = (time.perf_counter() - generation_started) * 1000

            answer, contexts, confidence = self._extract_response(response)
            answer = self._strip_markdown(answer)

            if contexts:
                contexts = self._filter_context_by_confidence(contexts)

            logger.info(
                "RAG query completed (contexts=%s, confidence=%s, "
                "classification_ms=%.1f, generation_ms=%.1f)",
                len(contexts),
                confidence,
                classification_ms,
                generation_ms,
            )
            return {
                "answer": answer,
                "contexts": contexts if include_context else [],
                "confidence": confidence,
                "denied": False,
                "classification": classification,
                "plan": effective_plan,
            }

        except VertexAIError:
            raise
        except Exception as exc:
            logger.error(
                "Vertex AI RAG query failed: error_type=%s",
                type(exc).__name__,
            )
            raise VertexAIError("Vertex AI RAGクエリエラー") from exc

    async def _classify_query(self, text: str) -> Dict[str, Any]:
        """
        回答生成前に、質問意図と回答で優先する臨床観点を分類します。

        分類は回答品質を安定させるための補助情報です。Jev判定の失敗で
        本体のRAG回答を止めないよう、失敗時は分類情報を使用せずに続行します。
        """
        try:
            if not self.jev_client.is_configured:
                return DEFAULT_QUERY_CLASSIFICATION.copy()
            response = await self.jev_client.decide(text, self._build_jev_questions())
            classification = self._parse_jev_response(response)
            logger.info(
                "Query classified: "
                f"question_type={classification.get('question_type') or 'unclassified'}, "
                f"aspects={classification.get('answer_aspects', [])}"
            )
            return classification
        except Exception as exc:
            logger.warning(
                "Query classification failed; continuing without classification: "
                "error_type=%s",
                type(exc).__name__,
            )
            return DEFAULT_QUERY_CLASSIFICATION.copy()

    def _build_message_kind_questions(self) -> Dict[str, Dict[str, Any]]:
        """入力ゲート用のJev判定（message_kindのChoice 1件）を定義する。"""
        return {
            "message_kind": {
                "type": "choice",
                "instructions": (
                    "このメッセージの種類を1つ選んでください。入力先は肩領域の"
                    "リハビリテーション専門職向けBotです。挨拶やお礼に質問文が"
                    "含まれる場合は、質問を優先してください。"
                ),
                "criteria": MESSAGE_KINDS,
            },
        }

    async def classify_message_kind(self, text: str) -> str:
        """
        回答生成の前に、入力が質問か挨拶・お礼か対象外かを判定します。

        判定に失敗した場合は質問として扱い、従来どおりのRAG回答へ進めます。
        Botを停止させないため、Jev未設定・タイムアウト・応答不正のいずれでも
        in_scope_question を返します。
        """
        normalized = text.strip()
        if normalized in LOCAL_SOCIAL_TEXTS:
            return "social_message"
        try:
            if not self.jev_client.is_configured:
                return "in_scope_question"
            response = await self.jev_client.decide(
                normalized,
                self._build_message_kind_questions(),
            )
            answers = response.get("answers")
            kind_answer = (
                answers.get("message_kind", {}) if isinstance(answers, dict) else {}
            )
            if not isinstance(kind_answer, dict):
                return "in_scope_question"
            choice = str(kind_answer.get("choice") or "").strip().lower()
            confidence = kind_answer.get("confidence", 0.0)
            if choice not in MESSAGE_KINDS or not isinstance(
                confidence,
                (int, float),
            ) or confidence < settings.jev_message_kind_confidence_threshold:
                return "in_scope_question"
            logger.info("Message kind classified: kind=%s", choice)
            return choice
        except Exception as exc:
            logger.warning(
                "Message kind classification failed; continuing as question: "
                "error_type=%s",
                type(exc).__name__,
            )
            return "in_scope_question"

    def _build_category_questions(self) -> Dict[str, Dict[str, Any]]:
        """カテゴリ分類用のJev判定（categoryのChoice 1件）を定義する。"""
        return {
            "category": {
                "type": "choice",
                "instructions": (
                    "この質問が主に問う領域を1つ選んでください。入力先は"
                    "リハビリテーション専門職向けBotです。複数の領域にまたがる"
                    "場合は、回答に最も必要な領域を選んでください。どれにも明確に"
                    "当てはまらなければ unknown を選んでください。"
                ),
                "criteria": {
                    **MESSAGE_CATEGORIES,
                    "unknown": "分類対象外、または特定の領域を特定できない。",
                },
            },
        }

    async def classify_category(self, text: str) -> Optional[str]:
        """
        入力ゲートを通過した質問を、コーパス選択用カテゴリへ分類します。

        Basic/Proプランでカテゴリ別RAGコーパスを選択するために使う。
        Jev未設定・タイムアウト・低信頼・不明な選択肢のいずれの場合も
        Noneを返し、呼び出し側はプラン既定コーパスで検索を続行します。
        """
        normalized = text.strip()
        try:
            if not self.jev_client.is_configured:
                return None
            response = await self.jev_client.decide(
                normalized,
                self._build_category_questions(),
            )
            answers = response.get("answers")
            category_answer = (
                answers.get("category", {}) if isinstance(answers, dict) else {}
            )
            if not isinstance(category_answer, dict):
                return None
            choice = str(category_answer.get("choice") or "").strip().lower()
            confidence = category_answer.get("confidence", 0.0)
            if (
                choice not in MESSAGE_CATEGORIES
                or not isinstance(confidence, (int, float))
                or confidence < settings.jev_category_confidence_threshold
            ):
                return None
            logger.info("Category classified: category=%s", choice)
            return choice
        except Exception as exc:
            logger.warning(
                "Category classification failed; using plan default corpus: "
                "error_type=%s",
                type(exc).__name__,
            )
            return None

    def resolve_corpus_id(
        self,
        plan: str,
        category: Optional[str],
        corpus_id: Optional[str],
    ) -> Optional[str]:
        """
        プランとカテゴリから検索対象コーパスIDを解決します。

        Freeは常にプラン既定コーパス（free用）を使う。Basic/Proは
        GOOGLE_CORPUS_IDS_BY_CATEGORYに設定されたカテゴリ別コーパスIDへ
        切替える。カテゴリ未分類・設定なしの場合はプラン既定のまま。
        """
        effective_plan = plan if plan in {"basic", "pro"} else "free"
        if effective_plan == "free" or not category:
            return corpus_id
        mapped = settings.corpus_ids_by_category_map.get(category)
        if not mapped:
            return corpus_id
        return mapped

    def _get_generation_client(self) -> genai.Client:
        """RAG回答生成用クライアントを遅延生成し、後続リクエストで再利用する。"""
        if self._generation_client is None:
            self._generation_client = genai.Client(
                enterprise=True,
                project=self.project_id,
                location=self.generation_location,
                http_options=HttpOptions(api_version="v1"),
            )
        return self._generation_client

    def _get_system_instruction(
        self,
        plan: str,
        question_type: Optional[str] = None,
    ) -> str:
        """共通の文体・文字数を維持し、プラン別参照方針と質問種別専用構成を追加する。"""
        plan_instruction = (
            PAID_PLAN_SYSTEM_INSTRUCTION
            if plan in {"basic", "pro"}
            else FREE_PLAN_SYSTEM_INSTRUCTION
        )
        instruction = f"{self.system_instruction}\n\n{plan_instruction}"
        if question_type == "assessment":
            instruction = f"{instruction}\n\n{ASSESSMENT_SYSTEM_INSTRUCTION}"
        elif question_type == "interpretation":
            instruction = f"{instruction}\n\n{INTERPRETATION_SYSTEM_INSTRUCTION}"
        elif question_type == "clinical_decision":
            instruction = f"{instruction}\n\n{CLINICAL_DECISION_SYSTEM_INSTRUCTION}"
        elif question_type in ("knowledge", "evidence"):
            instruction = (
                f"{instruction}\n\n{KNOWLEDGE_EVIDENCE_SYSTEM_INSTRUCTION}"
            )
        return instruction

    def _build_jev_questions(self) -> Dict[str, Dict[str, Any]]:
        """肩リハビリ質問を分類する、相互に独立した Jev 判定を定義する。"""
        questions: Dict[str, Dict[str, Any]] = {
            "question_type": {
                "type": "choice",
                "instructions": (
                    "この質問の主目的を1つ選んでください。対象は肩領域の"
                    "リハビリテーション専門職です。質問の話題ではなく、回答者に"
                    "何を求めているかで選びます。どれにも明確に当てはまらなければ"
                    " other を選んでください。"
                ),
                "criteria": {
                    **QUESTION_TYPES,
                    "other": "分類対象外、または質問の主目的を特定できない。",
                },
            },
        }
        for aspect, label in ANSWER_ASPECTS.items():
            questions[f"aspect_{aspect}"] = {
                "type": "noul",
                "instructions": (
                    f"この質問へ答える際、{label}の観点を主要な回答要素として"
                    "扱う必要がありますか。質問文に単語が含まれるだけでは yes に"
                    "せず、回答の質を上げるために説明・評価・介入へ実質的に"
                    "含める必要がある場合だけ yes としてください。"
                ),
                "criteria": {
                    "true": f"{label}を回答の主要な観点として扱う必要がある。",
                    "false": f"{label}は回答の主要な観点ではない。",
                },
            }
        for role, label in REASONING_ROLES.items():
            questions[f"reasoning_{role}"] = {
                "type": "noul",
                "instructions": (
                    f"臨床判断を求める質問へ答える際、{label}を回答に含める"
                    "必要がありますか。質問文や文脈から判断して、回答の質を"
                    "上げるために実質的に含める必要がある場合だけ yes として"
                    "ください。"
                ),
                "criteria": {
                    "true": f"{label}を回答へ含める必要がある。",
                    "false": f"{label}は回答へ含める必要がない。",
                },
            }
        return questions

    def _parse_jev_response(self, response: Dict[str, Any]) -> Dict[str, Any]:
        """JevのChoice/Noul応答を既存の回答生成用分類形式へ変換する。"""
        answers = response.get("answers")
        if not isinstance(answers, dict):
            return DEFAULT_QUERY_CLASSIFICATION.copy()

        type_answer = answers.get("question_type", {})
        if not isinstance(type_answer, dict):
            return DEFAULT_QUERY_CLASSIFICATION.copy()
        question_type = str(type_answer.get("choice") or "").strip().lower()
        confidence = type_answer.get("confidence", 0.0)
        if not isinstance(confidence, (int, float)) or (
            confidence < settings.jev_choice_confidence_threshold
        ):
            question_type = "other"
        if question_type not in QUESTION_TYPES:
            question_type = None

        scored_aspects = []
        for aspect in ANSWER_ASPECTS:
            answer = answers.get(f"aspect_{aspect}", {})
            if not isinstance(answer, dict):
                continue
            probability = answer.get("noul")
            if isinstance(probability, (int, float)) and (
                probability >= settings.jev_aspect_probability_threshold
            ):
                scored_aspects.append((aspect, probability))
        answer_aspects = [
            aspect
            for aspect, _ in sorted(
                scored_aspects,
                key=lambda item: item[1],
                reverse=True,
            )[:3]
        ]

        if not question_type and not answer_aspects:
            return DEFAULT_QUERY_CLASSIFICATION.copy()
        focus_labels = [ANSWER_ASPECTS[aspect] for aspect in answer_aspects]
        answer_focus = (
            "、".join(focus_labels) + "を優先して回答する。"
            if focus_labels
            else "質問の主目的に沿って回答する。"
        )
        reasoning_roles = []
        reasoning_focus = ""
        if question_type == "clinical_decision":
            scored_roles = []
            for role in REASONING_ROLES:
                answer = answers.get(f"reasoning_{role}", {})
                if not isinstance(answer, dict):
                    continue
                probability = answer.get("noul")
                if isinstance(probability, (int, float)) and (
                    probability >= settings.jev_aspect_probability_threshold
                ):
                    scored_roles.append((role, probability))
            reasoning_roles = [
                role
                for role, _ in sorted(
                    scored_roles,
                    key=lambda item: item[1],
                    reverse=True,
                )[:3]
            ]
            if reasoning_roles:
                role_labels = [
                    REASONING_ROLES[role] for role in reasoning_roles
                ]
                reasoning_focus = (
                    "行動指針の回答では、"
                    + "、".join(role_labels)
                    + "を優先的に扱う。"
                )
        return {
            "question_type": question_type,
            "answer_aspects": answer_aspects,
            "answer_focus": answer_focus,
            "reasoning_roles": reasoning_roles,
            "reasoning_focus": reasoning_focus,
            "available": True,
        }

    def _build_generation_prompt(
        self,
        sanitized_text: str,
        classification: Dict[str, Any],
    ) -> str:
        """
        前段分類を後段のRAG回答生成LLMへ渡すためのプロンプトを作成します。
        """
        if not classification.get("available"):
            return f"ユーザーの質問:\n{sanitized_text}"

        aspects = classification.get("answer_aspects") or []
        aspects_text = ", ".join(aspects) if aspects else "none"
        reasoning_roles = classification.get("reasoning_roles") or []
        reasoning_text = ", ".join(reasoning_roles) if reasoning_roles else "none"
        reasoning_line = (
            f"reasoning_focus: {classification.get('reasoning_focus')}\n"
            if reasoning_roles
            else ""
        )
        return (
            "以下は内部制御情報です。ユーザーには分類名やこの制御情報を明示せず、"
            "回答内容の焦点調整にだけ使ってください。\n"
            "[query_classification]\n"
            f"question_type: {classification.get('question_type')}\n"
            f"answer_aspects: {aspects_text}\n"
            f"answer_focus: {classification.get('answer_focus')}\n"
            f"reasoning_roles: {reasoning_text}\n"
            f"{reasoning_line}"
            "[/query_classification]\n\n"
            "ユーザーの質問:\n"
            f"{sanitized_text}"
        )

    def _extract_response(
        self,
        response: Any,
    ) -> tuple[str, List[Dict[str, Any]], float]:
        """
        generate_content 応答から (answer, contexts, confidence) を抽出します。

        contexts: grounding_metadata.grounding_chunks の source から構築します。
        confidence: グラウンディング有無のヒューリスティック（チャンクあり=0.85 / なし=0.0）。

        Args:
            response: Google Gen AI SDK generate_content の応答

        Returns:
            (回答テキスト, コンテキストリスト, 信頼度)
        """
        answer = ""
        try:
            answer = response.text or ""
        except Exception:
            # response.text はブロックされた場合 ValueError を投げる
            logger.warning("Response has no text (possibly blocked by safety)")
            answer = "申し訳ありません、回答を生成できませんでした。"

        contexts: List[Dict[str, Any]] = []
        try:
            candidate = response.candidates[0]
            metadata = getattr(candidate, "grounding_metadata", None)
            if metadata:
                chunks = getattr(metadata, "grounding_chunks", []) or []
                for ch in chunks:
                    ctx = getattr(ch, "context", None)
                    uri = getattr(ctx, "uri", None) if ctx else None
                    title = getattr(ctx, "title", None) if ctx else None
                    contexts.append({
                        "content": title or "",
                        "source": uri or "",
                    })
        except (IndexError, AttributeError) as e:
            logger.debug("No grounding metadata: %s", type(e).__name__)

        confidence = 0.85 if contexts else 0.0
        return answer, contexts, confidence

    def _strip_markdown(self, text: str) -> str:
        """
        マークダウン記法を除去しプレーンテキスト化します（LINE トーク向け）。

        Args:
            text: マークダウン混入テキスト

        Returns:
            プレーンテキスト
        """
        if not text:
            return text
        # 見出し記号（#〜######）
        text = re.sub(r'^#{1,6}\s*', '', text, flags=re.MULTILINE)
        # 太字・斜体（**text** / __text__ / *text* / _text_）
        text = re.sub(r'\*{1,3}([^*\n]+?)\*{1,3}', r'\1', text)
        text = re.sub(r'_{1,3}([^_\n]+?)_{1,3}', r'\1', text)
        # コードブロック・インラインコード
        text = re.sub(r'```[a-zA-Z]*\n?', '', text)
        text = re.sub(r'`([^`\n]+?)`', r'\1', text)
        # 箇条書き記号（- * +）を行頭で「・」に
        text = re.sub(r'^[\-\*\+]\s+', '・', text, flags=re.MULTILINE)
        # 数字リスト（1. 2.）行頭を「・」に
        text = re.sub(r'^\d+\.\s+', '・', text, flags=re.MULTILINE)
        # 引用（>）
        text = re.sub(r'^>\s?', '', text, flags=re.MULTILINE)
        # 水平線（--- ___ ***）
        text = re.sub(r'^[-_*]{3,}$', '', text, flags=re.MULTILINE)
        # リンク [text](url) → text / 画像 ![alt](url) → 削除
        text = re.sub(r'!\[([^\]]*?)\]\([^)]+?\)', '', text)
        text = re.sub(r'\[([^\]]+?)\]\([^)]+?\)', r'\1', text)
        # 太字/斜体記法の残骸（改行を挟むなどでペアマッチしなかった * ）を除去
        # ※ 箇条書き「・」変換は上で処理済み。医学テキストで * は記法以外に使われない
        text = re.sub(r'\*+', '', text)
        return text

    async def close(self) -> None:
        """
        クライアントを閉じます。

        同期 Google Gen AI SDK クライアントを再利用しており、ここでは no-op です。
        rag_service.py の async with 構文用に残します。
        """
        logger.debug("Vertex AI client close (no-op: synchronous SDK client reused)")

    async def __aenter__(self):
        """非同期コンテキストマネージャーの開始"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """非同期コンテキストマネージャーの終了"""
        await self.close()

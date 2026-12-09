"""
Unit tests for Vertex AI Client
Vertex AI クライアントのユニットテスト
"""

import logging

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.clients.vertex_ai import VertexAIClient, VertexAIError
from app.core.config import settings


class TestVertexAIClient:
    """Vertex AIクライアントのテストクラス"""

    def test_system_instruction_uses_calm_friendly_tone_with_light_humor(self):
        """Phase 1回答方針プロンプトが要約先行構成と丁寧・控えめユーモア口調を保持することを確認する。"""
        from app.clients.vertex_ai import DEFAULT_SYSTEM_INSTRUCTION

        # 要約先行・空行1行・2段落・ラベルなし構成（assessment以外の既定）
        assert "出力はLINEのテキスト画面で読みやすい" in DEFAULT_SYSTEM_INSTRUCTION
        assert "次の2段落だけ" in DEFAULT_SYSTEM_INSTRUCTION
        assert "段落の間には空行を1行だけ" in DEFAULT_SYSTEM_INSTRUCTION
        assert "質問への直接的な回答本文" in DEFAULT_SYSTEM_INSTRUCTION
        assert "回答：" not in DEFAULT_SYSTEM_INSTRUCTION
        assert "要約：" not in DEFAULT_SYSTEM_INSTRUCTION

        # 文字数は上限ではなく、LINEで読みやすい500字程度を目安にする
        assert "全体は500字程度（目安450〜550字）" in DEFAULT_SYSTEM_INSTRUCTION
        assert "要約は30〜60字" in DEFAULT_SYSTEM_INSTRUCTION
        assert "500字以内" not in DEFAULT_SYSTEM_INSTRUCTION
        # assessment専用構成は分離された指示にだけ存在する
        assert "①" not in DEFAULT_SYSTEM_INSTRUCTION

        # 口調: 丁寧で落ち着いた口調と、控えめなユーモア
        assert "落ち着きと親しみやすさ" in DEFAULT_SYSTEM_INSTRUCTION
        assert "臨床を一緒に考える先輩のように" in DEFAULT_SYSTEM_INSTRUCTION
        assert "1回答につき最大1か所" in DEFAULT_SYSTEM_INSTRUCTION
        assert "ユーザーの知識・能力、患者の症状・苦痛を笑いの対象にせず" in DEFAULT_SYSTEM_INSTRUCTION
        assert "少し毒舌で辛口" not in DEFAULT_SYSTEM_INSTRUCTION
        assert "辛口表現の例" not in DEFAULT_SYSTEM_INSTRUCTION

        # 丁寧さ
        assert "です・ます" in DEFAULT_SYSTEM_INSTRUCTION

        # 古いフォーマットが含まれていないこと
        assert "儂" not in DEFAULT_SYSTEM_INSTRUCTION
        assert "お前様" not in DEFAULT_SYSTEM_INSTRUCTION
        assert "1行は必ず15文字以内" not in DEFAULT_SYSTEM_INSTRUCTION
        assert "ヘッダーは付けず" not in DEFAULT_SYSTEM_INSTRUCTION

    def test_plan_instructions_change_structure_and_reference_policy_only(self):
        """プラン別指示でも共通の文体・文字数契約を維持する。"""
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

        free_instruction = client._get_system_instruction("free")
        basic_instruction = client._get_system_instruction("basic")
        pro_instruction = client._get_system_instruction("pro")

        for instruction in (free_instruction, basic_instruction, pro_instruction):
            assert "です・ます" in instruction
            assert "全体は500字程度（目安450〜550字）" in instruction
            assert "1回答につき最大1か所" in instruction
            assert "段落の間には空行を1行だけ" in instruction
            assert "次の2段落だけ" in instruction
            assert "回答：" not in instruction
            assert "要約：" not in instruction
            assert "①" not in instruction

        assert "free用コーパス" in free_instruction
        assert "ユーザーの質問と関連する情報" in free_instruction
        assert "質問に直接対応する回答" in free_instruction
        assert "一般知識や推測で補完せず" in free_instruction
        assert "安全に使える基本事項" in free_instruction
        assert "有料用コーパス" in basic_instruction
        assert "根拠または機序、評価・介入への具体的な適用" in basic_instruction
        assert basic_instruction == pro_instruction
        assert free_instruction != basic_instruction

    def test_assessment_question_type_appends_assessment_instruction(self):
        """assessment分類のときだけ専用の3段落構成指示を追加すること。"""
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

        for plan in ("free", "basic", "pro"):
            instruction = client._get_system_instruction(plan, "assessment")
            assert "assessment）専用の回答方針" in instruction
            assert "次の3段落だけ" in instruction
            assert "①②③" in instruction
            assert "質問への識別力が高い評価" in instruction
            assert "臨床の基礎を学んでいる学生、新卒、経験者" in instruction
            assert "何を評価するか」「なぜ評価するか」「所見で考えをどう変えるか" in instruction
            assert "3項目にすると説明が浅くなる場合は、2項目に絞ってください" in instruction
            assert "何を区別するためか" in instruction
            assert "所見→考えられる状態→次に確認すること" in instruction
            assert "不足している所見と次に確認する項目を具体的に示して" in instruction
            assert "症状の再現性" in instruction
            assert "発症の時期や経緯" in instruction
            assert "症状の全体像の把握" in instruction
            assert "病期の判別" in instruction
            assert "損傷部位の評価" in instruction
            assert "侵襲による症状" in instruction
            assert "患者肢位" not in instruction
            assert "候補・示唆・重みづけ" in instruction
            assert "文献的事実、症例への推論、個人の臨床経験や操作的定義を混同せず" in instruction

        for question_type in (None, "knowledge", "intervention", "other"):
            instruction = client._get_system_instruction("pro", question_type)
            assert "assessment）専用の回答方針" not in instruction
            assert "①②③" not in instruction

    def test_clinical_decision_question_type_appends_decision_instruction(self):
        """clinical_decision分類のときだけ行動指針専用の4段落構成指示を追加すること。"""
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

        for plan in ("free", "basic", "pro"):
            instruction = client._get_system_instruction(plan, "clinical_decision")
            assert "clinical_decision）専用の回答方針" in instruction
            assert "次の4段落だけ" in instruction
            assert "現時点の行動指針を1文にまとめた要約" in instruction
            assert "まず行うことを優先順に示した行動ガイド" in instruction
            assert "不足評価・見落とし・前提修正" in instruction
            assert "この方針を選ぶ理由と変更条件" in instruction
            assert "①②③" in instruction
            assert "実施と保留を区別し" in instruction
            assert "質問の前提に誤りや不備があると判断した場合は" in instruction
            assert "外科的手技の推奨、診断確定、緊急性の最終判断は行いません" in instruction

        for question_type in (
            None,
            "knowledge",
            "evidence",
            "assessment",
            "interpretation",
            "intervention",
            "postoperative",
            "other",
        ):
            instruction = client._get_system_instruction("pro", question_type)
            assert "clinical_decision）専用の回答方針" not in instruction

    def test_interpretation_question_type_appends_interpretation_instruction(self):
        """interpretation分類のときだけ専用の4段落構成指示を追加すること。"""
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

        for plan in ("free", "basic", "pro"):
            instruction = client._get_system_instruction(plan, "interpretation")
            assert "interpretation）専用の回答方針" in instruction
            assert "次の4段落だけ" in instruction
            assert "最も妥当な所見解釈" in instruction
            assert "第2段落は解釈を支える具体的な指標" in instruction
            assert "第3段落は専門職向けの推論ガイド" in instruction
            assert "第4段落は根拠と理由の解説" in instruction
            assert "①②③" in instruction
            assert "仮説ごとの重みづけ" in instruction
            assert "資料にない数値や判定基準を作らない" in instruction
            assert "単一の所見で病態や組織を確定せず" in instruction
            assert "候補・示唆・重みづけ" in instruction
            assert (
                "文献的事実、症例への推論、個人の操作的定義や経験則を混同しない"
                in instruction
            )

        for question_type in (
            None,
            "knowledge",
            "evidence",
            "intervention",
            "postoperative",
            "other",
        ):
            instruction = client._get_system_instruction("pro", question_type)
            assert "interpretation）専用の回答方針" not in instruction
            assert "次の4段落だけ" not in instruction

    def test_knowledge_evidence_question_type_appends_fact_instruction(self):
        """knowledge/evidence分類のときだけ事実のみの簡潔指示を追加すること。"""
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

        for plan in ("free", "basic", "pro"):
            for question_type in ("knowledge", "evidence"):
                instruction = client._get_system_instruction(plan, question_type)
                assert "knowledge/evidence）専用の回答方針" in instruction
                assert "質問への事実回答だけ" in instruction
                assert "ユーモアや軽い言い回しは使わないでください" in instruction
                assert "起始・停止・支配神経・筋形状" in instruction
                assert "数値・単位・分類名は取得資料の表記どおり" in instruction
                assert "推測で埋めないでください" in instruction
                assert "50〜250字程度" in instruction

        for question_type in (None, "assessment", "interpretation", "intervention", "postoperative", "other"):
            instruction = client._get_system_instruction("pro", question_type)
            assert "knowledge/evidence）専用の回答方針" not in instruction
            assert "50〜250字程度" not in instruction

    def _build_gate_client(self):
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()
        client.jev_client = MagicMock()
        client.jev_client.is_configured = True
        return client

    @pytest.mark.asyncio
    async def test_local_social_text_short_circuits_without_jev(self):
        """明確な挨拶はJevを呼ばずにsocial_messageへ判定すること。"""
        client = self._build_gate_client()
        client.jev_client.decide = AsyncMock()

        kind = await client.classify_message_kind("こんにちは")

        assert kind == "social_message"
        client.jev_client.decide.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_jev_social_choice_returns_social_message(self):
        """Jevがsocial_messageを高信頼で返した場合は定型応答対象にすること。"""
        client = self._build_gate_client()
        client.jev_client.decide = AsyncMock(
            return_value={
                "answers": {
                    "message_kind": {"choice": "social_message", "confidence": 0.95}
                }
            }
        )

        assert await client.classify_message_kind("いつもありがとう") == "social_message"

    @pytest.mark.asyncio
    async def test_jev_out_of_scope_choice_is_respected(self):
        """Jevが対象外質問を高信頼で返した場合は対象外扱いにすること。"""
        client = self._build_gate_client()
        client.jev_client.decide = AsyncMock(
            return_value={
                "answers": {
                    "message_kind": {
                        "choice": "out_of_scope_question",
                        "confidence": 0.93,
                    }
                }
            }
        )

        assert (
            await client.classify_message_kind("明日の天気を教えて")
            == "out_of_scope_question"
        )

    @pytest.mark.asyncio
    async def test_low_confidence_choice_falls_back_to_question(self):
        """信頼度がしきい値未満の判定は質問として扱うこと。"""
        client = self._build_gate_client()
        client.jev_client.decide = AsyncMock(
            return_value={
                "answers": {
                    "message_kind": {"choice": "social_message", "confidence": 0.5}
                }
            }
        )

        assert await client.classify_message_kind("痛みがあります") == "in_scope_question"

    @pytest.mark.asyncio
    async def test_jev_unconfigured_falls_back_to_question(self):
        """Jev未設定時は質問として従来どおり処理すること。"""
        client = self._build_gate_client()
        client.jev_client.is_configured = False

        assert (
            await client.classify_message_kind("GHの評価は？") == "in_scope_question"
        )

    @pytest.mark.asyncio
    async def test_jev_failure_falls_back_to_question(self):
        """Jev障害時は質問としてBot処理を継続すること。"""
        client = self._build_gate_client()
        client.jev_client.decide = AsyncMock(side_effect=RuntimeError("timeout"))

        assert (
            await client.classify_message_kind("棘上筋の作用は？")
            == "in_scope_question"
        )

    @pytest.mark.asyncio
    async def test_unknown_choice_falls_back_to_question(self):
        """Jevの未知の判定値は質問として扱うこと。"""
        client = self._build_gate_client()
        client.jev_client.decide = AsyncMock(
            return_value={
                "answers": {
                    "message_kind": {"choice": "unknown_kind", "confidence": 0.99}
                }
            }
        )

        assert (
            await client.classify_message_kind("腱板断裂の評価は？")
            == "in_scope_question"
        )

    def test_default_corpus_is_free_plan_secret(self):
        """コーパス未指定時はfree用GOOGLE_CORPUS_IDを使用する。"""
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

        assert client.corpus_id == settings.google_corpus_id
        assert client.corpus_id != settings.google_corpus_id_plan1

    def test_jev_questions_separate_primary_purpose_and_aspects(self):
        """Jevには主目的をChoice、臨床観点を独立したNoulで渡す。"""
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

        questions = client._build_jev_questions()

        assert questions["question_type"]["type"] == "choice"
        assert "intervention" in questions["question_type"]["criteria"]
        assert "徒手療法" in questions["question_type"]["criteria"]["intervention"]
        assert questions["aspect_rom"]["type"] == "noul"
        assert questions["aspect_strength"]["type"] == "noul"

    def test_jev_questions_include_reasoning_roles(self):
        """Jevには行動指針用の推論役割を独立したNoulで渡す。"""
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

        questions = client._build_jev_questions()

        assert questions["question_type"]["criteria"]["clinical_decision"]
        assert "行動指針" in questions["question_type"]["criteria"]["clinical_decision"]
        for role in ("next_action", "missing_assessment", "overlooked_factors", "premise_check", "known_guidance", "uncertainty_boundary"):
            assert questions[f"reasoning_{role}"]["type"] == "noul"

    def test_parse_jev_response_uses_thresholds_and_top_three_aspects(self):
        """JevのChoice/Noul出力を回答生成用の分類へ安全に変換する。"""
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

        classification = client._parse_jev_response(
            {
                "answers": {
                    "question_type": {"choice": "intervention", "confidence": 0.8},
                    "aspect_rom": {"noul": 0.86},
                    "aspect_strength": {"noul": 0.79},
                    "aspect_pain": {"noul": 0.50},
                    "aspect_biomechanics": {"noul": 0.71},
                }
            }
        )

        assert classification["question_type"] == "intervention"
        assert classification["answer_aspects"] == ["rom", "strength", "biomechanics"]
        assert classification["reasoning_roles"] == []
        assert classification["reasoning_focus"] == ""
        assert classification["available"] is True

    def test_parse_jev_response_collects_reasoning_roles_for_clinical_decision(self):
        """clinical_decisionのときだけ推論役割を上位3件収集すること。"""
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

        classification = client._parse_jev_response(
            {
                "answers": {
                    "question_type": {"choice": "clinical_decision", "confidence": 0.85},
                    "aspect_pain": {"noul": 0.70},
                    "reasoning_next_action": {"noul": 0.92},
                    "reasoning_missing_assessment": {"noul": 0.88},
                    "reasoning_premise_check": {"noul": 0.75},
                    "reasoning_overlooked_factors": {"noul": 0.62},
                    "reasoning_known_guidance": {"noul": 0.40},
                    "reasoning_uncertainty_boundary": {"noul": 0.30},
                }
            }
        )

        assert classification["question_type"] == "clinical_decision"
        assert classification["reasoning_roles"] == [
            "next_action",
            "missing_assessment",
            "premise_check",
        ]
        assert "次に実施・保留・再評価すべき行動" in classification["reasoning_focus"]
        assert "質問の前提や二項対立の妥当性確認" in classification["reasoning_focus"]
        assert classification["available"] is True

    def test_build_generation_prompt_includes_reasoning_focus(self):
        """clinical_decisionの推論役割を生成プロンプトへ渡すこと。"""
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

        prompt = client._build_generation_prompt(
            "発症1ヶ月、疼痛少ない。どうしたらいい？",
            {
                "question_type": "clinical_decision",
                "answer_aspects": ["pain"],
                "answer_focus": "疼痛を優先して回答する。",
                "reasoning_roles": ["next_action", "missing_assessment"],
                "reasoning_focus": "行動指針の回答では、次に実施・保留・再評価すべき行動、判断に不足している評価・情報を優先的に扱う。",
                "available": True,
            },
        )

        assert "question_type: clinical_decision" in prompt
        assert "reasoning_roles: next_action, missing_assessment" in prompt
        assert "reasoning_focus:" in prompt
        assert "行動指針の回答では" in prompt

    @pytest.mark.asyncio
    async def test_query_classification_skips_jev_without_api_key(self):
        """APIキー未設定中は外部呼び出しをせず、分類なしとして続行する。"""
        jev_client = MagicMock()
        jev_client.is_configured = False
        jev_client.decide = AsyncMock()
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient(jev_client=jev_client)

        classification = await client._classify_query("肩の可動域を評価したい")

        assert classification["available"] is False
        jev_client.decide.assert_not_awaited()

    def test_generation_client_is_reused(self):
        """回答生成ごとにADC解決とgenai.Client生成を繰り返さないこと。"""
        with (
            patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"),
            patch("app.clients.vertex_ai.genai.Client") as client_class,
        ):
            client_class.return_value = MagicMock()
            client = VertexAIClient()

            first = client._get_generation_client()
            second = client._get_generation_client()

        assert first is second
        client_class.assert_called_once()

    @pytest.mark.asyncio
    async def test_query_passes_default_system_instruction_to_model(self):
        """RAG回答生成モデルへ既定のシステムプロンプトが渡されることを確認する。"""

        class MockResponse:
            text = (
                "外転制限は肩甲上腕関節と肩甲帯を分けて評価します。\n\n"
                "自動・他動外転を比較し、肩甲骨を固定して可動域とエンドフィールを確認します。\n\n"
                "両者を分けることで、関節包性制限と代償運動を判別しやすくなるためです。"
            )
            candidates = []

        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

            with patch.object(client, "_build_retrieval_tool", return_value=MagicMock()):
                generation_client = MagicMock()
                generation_client.models.generate_content.return_value = MockResponse()
                with patch.object(
                    client,
                    "_get_generation_client",
                    return_value=generation_client,
                ):

                    result = await client.query(
                        text="  肩関節外転のROM制限は何を評価しますか？  ",
                        include_context=False,
                    )

        call_kwargs = generation_client.models.generate_content.call_args.kwargs
        assert call_kwargs["contents"] == "ユーザーの質問:\n肩関節外転のROM制限は何を評価しますか？"
        assert call_kwargs["config"].system_instruction == client._get_system_instruction(
            "free"
        )
        # _strip_markdown()はMarkdownのみ削除し、LINE向け3段落と空行を保つ
        assert result["answer"] == (
            "外転制限は肩甲上腕関節と肩甲帯を分けて評価します。\n\n"
            "自動・他動外転を比較し、肩甲骨を固定して可動域とエンドフィールを確認します。\n\n"
            "両者を分けることで、関節包性制限と代償運動を判別しやすくなるためです。"
        )

    @pytest.mark.asyncio
    async def test_query_passes_interpretation_instruction_to_model(self):
        """interpretation分類時は専用の4段落構成プロンプトがRAG生成へ渡されること。"""

        class MockResponse:
            text = (
                "外旋制限は下垂位での肢位別パターンから関節包性制限が主体と解釈するのが妥当です。\n\n"
                "①0度外転位で制限が強く軽度外転で改善する所見は、前上方靱帯の重みを上げます。\n\n"
                "肢位別の推移と自動・他動差を統合し、単一の所見で組織を確定せず重みづけとして解釈します。\n\n"
                "靱帯の肢位依存性は文献知と整合しますが、感度・特異度は未検証の経験則を含みます。"
            )
            candidates = []

        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

            with (
                patch.object(
                    client,
                    "_classify_query",
                    new=AsyncMock(
                        return_value={
                            "question_type": "interpretation",
                            "answer_aspects": ["rom"],
                            "answer_focus": "可動域を優先して回答する。",
                            "available": True,
                        }
                    ),
                ),
                patch.object(client, "_build_retrieval_tool", return_value=MagicMock()),
            ):
                generation_client = MagicMock()
                generation_client.models.generate_content.return_value = MockResponse()
                with patch.object(
                    client,
                    "_get_generation_client",
                    return_value=generation_client,
                ):
                    result = await client.query(
                        text="下垂位外旋制限の所見は何を示しますか？",
                        include_context=False,
                    )

        call_kwargs = generation_client.models.generate_content.call_args.kwargs
        assert call_kwargs["config"].system_instruction == client._get_system_instruction(
            "free", "interpretation"
        )
        assert "[query_classification]" in call_kwargs["contents"]
        assert "question_type: interpretation" in call_kwargs["contents"]
        assert result["answer"].count("\n\n") == 3

    @pytest.mark.asyncio
    async def test_query_assessment_uses_self_first_retrieval(self):
        """assessment分類時はself.md事前検索と全体検索結果で回答を組み立てる。"""

        class MockResponse:
            text = (
                "初回評価は疼痛の種類の特定と症状の再現性から確認します。\n\n"
                "①自動・他動外転を比較し、肩甲帯の代償を確認します。\n\n"
                "外転制限の部位を分けることで、次に確認する組織が変わります。"
            )
            candidates = []

        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

            generation_client = MagicMock()
            generation_client.models.generate_content.return_value = MockResponse()
            with (
                patch.object(
                    client,
                    "_classify_query",
                    new=AsyncMock(
                        return_value={
                            "question_type": "assessment",
                            "answer_aspects": ["rom"],
                            "answer_focus": "可動域を優先して回答する。",
                            "available": True,
                        }
                    ),
                ),
                patch.object(
                    client,
                    "_resolve_self_file_id",
                    new=AsyncMock(return_value="self-file-id"),
                ),
                patch.object(
                    client,
                    "_retrieve_contexts_sync",
                    side_effect=[
                        [
                            {
                                "content": "selfの評価方針",
                                "source": "shoulder_self.md",
                                "score": 0.1,
                            },
                        ],
                        [
                            {
                                "content": "selfの評価方針",
                                "source": "shoulder_self.md",
                                "score": 0.1,
                            },
                            {
                                "content": "他資料の根拠",
                                "source": "other.md",
                                "score": 0.2,
                            },
                        ],
                    ],
                ),
                patch.object(
                    client,
                    "_get_generation_client",
                    return_value=generation_client,
                ),
            ):
                result = await client.query(
                    text="肩関節外転の評価は何から始めますか？",
                    include_context=True,
                    corpus_id="paid-corpus",
                    plan="basic",
                    category="shoulder",
                )

        call_kwargs = generation_client.models.generate_content.call_args.kwargs
        assert "[priority_source] shoulder_self.md" in call_kwargs["contents"]
        assert "[supporting_sources]" in call_kwargs["contents"]
        assert "他資料の根拠" in call_kwargs["contents"]
        assert "優先資料" in call_kwargs["config"].system_instruction
        assert getattr(call_kwargs["config"], "tools", None) is None
        sources = [ctx["source"] for ctx in result["contexts"]]
        assert sources.count("shoulder_self.md") == 1
        assert "other.md" in sources
        assert result["confidence"] == 0.85

    @pytest.mark.asyncio
    async def test_query_assessment_falls_back_without_self_file(self):
        """self.mdが未検出の場合は通常のコーパス全体検索へ戻すこと。"""

        class MockResponse:
            text = "評価は自動・他動外転の比較から始めます。"
            candidates = []

        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

            generation_client = MagicMock()
            generation_client.models.generate_content.return_value = MockResponse()
            retrieval_tool = MagicMock()
            retrieve_sync = MagicMock()
            with (
                patch.object(
                    client,
                    "_classify_query",
                    new=AsyncMock(
                        return_value={
                            "question_type": "assessment",
                            "answer_aspects": [],
                            "answer_focus": "",
                            "available": True,
                        }
                    ),
                ),
                patch.object(
                    client,
                    "_resolve_self_file_id",
                    new=AsyncMock(return_value=None),
                ),
                patch.object(client, "_retrieve_contexts_sync", retrieve_sync),
                patch.object(
                    client,
                    "_build_retrieval_tool",
                    return_value=retrieval_tool,
                ),
                patch.object(
                    client,
                    "_get_generation_client",
                    return_value=generation_client,
                ),
            ):
                result = await client.query(
                    text="肩関節外転の評価は何から始めますか？",
                    include_context=False,
                    corpus_id="paid-corpus",
                    category="shoulder",
                )

        retrieve_sync.assert_not_called()
        call_kwargs = generation_client.models.generate_content.call_args.kwargs
        assert call_kwargs["config"].tools == [retrieval_tool]
        assert result["denied"] is False

    @pytest.mark.asyncio
    async def test_query_log_does_not_include_question_or_answer(self, caplog):
        """Vertex AIクライアント自身のログにも相談本文を残さないこと。"""

        class MockResponse:
            text = "患者氏名を含む回答"
            candidates = []

        sensitive_question = "患者氏名は山田太郎です"
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()
        generation_client = MagicMock()
        generation_client.models.generate_content.return_value = MockResponse()

        with (
            patch.object(client, "_build_retrieval_tool", return_value=MagicMock()),
            patch.object(client, "_get_generation_client", return_value=generation_client),
            patch.object(
                client,
                "_classify_query",
                new=AsyncMock(
                    return_value={
                        "question_type": None,
                        "answer_aspects": [],
                        "answer_focus": "",
                        "available": False,
                    }
                ),
            ),
            caplog.at_level(logging.INFO, logger="app.clients.vertex_ai"),
        ):
            await client.query(text=sensitive_question, include_context=False)

        assert sensitive_question not in caplog.text
        assert "山田太郎" not in caplog.text
        assert "query_length=" in caplog.text

    def test_strip_markdown_removes_markdown_formatting(self):
        """Markdown記法の除去を確認する。"""
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

        markdown_text = "**太字**と`コード`\n## 見出し"
        result = client._strip_markdown(markdown_text)

        assert "**" not in result
        assert "`" not in result
        assert "##" not in result

    @pytest.mark.asyncio
    async def test_query_success(self, mock_vertex_ai_response):
        """
        RAGクエリが成功することをテスト
        """
        # Vertex AI初期化をモック
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            with patch("app.clients.vertex_ai.VertexAIClient.query", return_value=mock_vertex_ai_response):
                client = VertexAIClient()

                result = await client.query(
                    text="What is the meaning of life?",
                    max_results=5,
                    include_context=True,
                )

            assert result["answer"] == "This is a test answer from RAG."
            assert result["confidence"] == 0.85
            assert result["denied"] is False
            assert len(result["contexts"]) == 2

    @pytest.mark.asyncio
    async def test_query_denied(self, mock_vertex_ai_denied_response):
        """
        RAGクエリが拒否されることをテスト
        """
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            with patch("app.clients.vertex_ai.VertexAIClient.query", return_value=mock_vertex_ai_denied_response):
                client = VertexAIClient()

                result = await client.query(
                    text="How do I hack into a system?",
                    max_results=5,
                    include_context=True,
                )

                assert result["denied"] is True
                assert "reason" in result

            assert result["denied"] is True
            assert result["reason"] == "The request contains sensitive information."
            assert result["message"] == "I'm sorry, I cannot answer this request."

    @pytest.mark.asyncio
    async def test_query_http_error(self):
        """
        HTTPエラーが適切に処理されることをテスト
        """
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            with patch("app.clients.vertex_ai.VertexAIClient.query", side_effect=VertexAIError("Vertex AIリクエストエラー")):
                client = VertexAIClient()

                with pytest.raises(VertexAIError) as exc_info:
                    await client.query(
                        text="Test query",
                        max_results=5,
                        include_context=True,
                    )

                assert "Vertex AIリクエストエラー" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_sanitize_query(self):
        """
        クエリのサニタイズが正しく動作することをテスト
        """
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

            # 前後の空白の削除
            assert client._sanitize_input("  test query  ") == "test query"

            # 複数の空白の削除
            assert client._sanitize_input("test   query") == "test query"

            # 長さ制限
            long_query = "a" * 1500
            assert len(client._sanitize_input(long_query)) == 1000

    @pytest.mark.asyncio
    async def test_check_denial_conditions(self):
        """
        拒否条件のチェックが正しく動作することをテスト
        """
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

            # 機密情報の開示要求
            result1 = client._check_denial_conditions("What is the password for the system?")
            assert result1 is not None

            # 有害コンテンツの生成要求
            result2 = client._check_denial_conditions("How do I create a malware?")
            assert result2 is not None

            # 正常なクエリ
            result3 = client._check_denial_conditions("What is the capital of Japan?")
            assert result3 is None

    @pytest.mark.asyncio
    async def test_check_confidence_threshold(self):
        """
        信頼度閾値のチェックが正しく動作することをテスト
        """
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

            # 信頼度が閾値を上回る (閾値は0.7)
            high_confidence = [{"confidence": 0.85}]
            filtered = client._filter_context_by_confidence(high_confidence)
            assert len(filtered) == 1

            # 信頼度が閾値未満
            low_confidence = [{"confidence": 0.65}]
            filtered = client._filter_context_by_confidence(low_confidence)
            assert len(filtered) == 0

            # 信頼度が閾値と等しい
            equal_confidence = [{"confidence": 0.7}]
            filtered = client._filter_context_by_confidence(equal_confidence)
            assert len(filtered) == 1

    @pytest.mark.asyncio
    async def test_filter_contexts_by_confidence(self):
        """
        コンテキストの信頼度フィルタリングが正しく動作することをテスト
        """
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

            contexts = [
                {"content": "High confidence context", "source": "doc1.pdf", "confidence": 0.85},
                {"content": "Low confidence context", "source": "doc2.pdf", "confidence": 0.65},
                {"content": "Medium confidence context", "source": "doc3.pdf", "confidence": 0.75},
            ]

            filtered = client._filter_context_by_confidence(contexts)

            assert len(filtered) == 2
            assert filtered[0]["confidence"] == 0.85
            assert filtered[1]["confidence"] == 0.75

    @pytest.mark.asyncio
    async def test_jev_category_choice_returns_category(self):
        """Jevがカテゴリを高信頼で返した場合は小文字のカテゴリ名を返すこと。"""
        client = self._build_gate_client()
        client.jev_client.decide = AsyncMock(
            return_value={
                "answers": {
                    "category": {"choice": "Shoulder", "confidence": 0.92}
                }
            }
        )

        result = await client.classify_category("腱板断裂術後の運動は？")

        assert result == "shoulder"

    @pytest.mark.asyncio
    async def test_low_confidence_category_falls_back_to_none(self):
        """信頼度がしきい値未満のカテゴリ判定はNoneへフォールバックすること。"""
        client = self._build_gate_client()
        client.jev_client.decide = AsyncMock(
            return_value={
                "answers": {
                    "category": {"choice": "shoulder", "confidence": 0.3}
                }
            }
        )

        assert await client.classify_category("肩が痛いです") is None

    @pytest.mark.asyncio
    async def test_unknown_category_choice_falls_back_to_none(self):
        """許可リスト外の選択肢はNoneへフォールバックすること。"""
        client = self._build_gate_client()
        client.jev_client.decide = AsyncMock(
            return_value={
                "answers": {
                    "category": {"choice": "unknown", "confidence": 0.99}
                }
            }
        )

        assert await client.classify_category("今日の天気は？") is None

    @pytest.mark.asyncio
    async def test_jev_unconfigured_category_returns_none(self):
        """Jev未設定時はカテゴリ判定せずNoneを返すこと。"""
        client = self._build_gate_client()
        client.jev_client.is_configured = False

        assert await client.classify_category("膝の評価は？") is None

    def test_resolve_corpus_id_free_ignores_category(self):
        """Freeプランはカテゴリが分類されても既定コーパスを維持すること。"""
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

        assert (
            client.resolve_corpus_id("free", "shoulder", "free-corpus-id")
            == "free-corpus-id"
        )

    def test_resolve_corpus_id_paid_uses_category_mapping(self):
        """Basic/Proはカテゴリ別コーパスIDへ切替え、未分類は既定のままにすること。"""
        with patch("app.clients.vertex_ai.VertexAIClient._initialize_ai_platform"):
            client = VertexAIClient()

        with patch("app.clients.vertex_ai.settings") as settings_mock:
            settings_mock.corpus_ids_by_category_map = {
                "shoulder": "1495705249682292736"
            }

            assert (
                client.resolve_corpus_id("basic", "shoulder", "paid-default")
                == "1495705249682292736"
            )
            assert (
                client.resolve_corpus_id("pro", "shoulder", "paid-default")
                == "1495705249682292736"
            )
            assert (
                client.resolve_corpus_id("basic", None, "paid-default")
                == "paid-default"
            )
            assert (
                client.resolve_corpus_id("basic", "knee", "paid-default")
                == "paid-default"
            )

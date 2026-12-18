"""Jev APIクライアントの外部送信データ最小化を検証する。"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.clients.jev import JevClient


@pytest.mark.asyncio
async def test_decide_sends_only_model_state_and_questions() -> None:
    """ユーザー識別子やプラン識別子をJevへ送らないこと。"""
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"answers": {}}

    client = AsyncMock()
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    client.post = AsyncMock(return_value=response)

    jev = JevClient(
        api_key="test-key",
        api_url="https://api.typesafe.ai/v1/systemone",
        model_name="jev-test",
    )

    with patch("app.clients.jev.httpx.AsyncClient", return_value=client):
        result = await jev.decide(
            state="患者氏名は含めない質問本文",
            questions={"message_kind": {"question": "種別は？"}},
        )

    assert result == {"answers": {}}
    request_kwargs = client.post.call_args.kwargs
    assert request_kwargs["json"] == {
        "model": "jev-test",
        "state": "患者氏名は含めない質問本文",
        "questions": {"message_kind": {"question": "種別は？"}},
    }
    assert "user_id" not in request_kwargs["json"]
    assert "plan" not in request_kwargs["json"]

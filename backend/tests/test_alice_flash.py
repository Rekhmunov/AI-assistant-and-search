"""Alice AI LLM Flash вызывает OpenAI-совместимый chat/completions."""

import json

import httpx
import pytest

from app.core.config import Settings
from app.services.alice_flash import AliceFlashProvider, _stream_piece, _text_from_chat_json


def _provider() -> AliceFlashProvider:
    return AliceFlashProvider(
        Settings(yandex_folder_id="folder", yandex_api_key="key"),
    )


def test_chat_json_reads_openai_content():
    assert _text_from_chat_json({"choices": [{"message": {"content": "  ок  "}}]}) == "ок"


def test_stream_piece_keeps_deltas_and_trims_cumulative_text():
    piece, accumulated = _stream_piece("Привет", "")
    assert piece == "Привет"
    piece, accumulated = _stream_piece(", мир", accumulated)
    assert piece == ", мир"
    assert accumulated == "Привет, мир"
    piece, accumulated = _stream_piece("Привет, мир!", accumulated)
    assert piece == "!"
    assert accumulated == "Привет, мир!"


@pytest.mark.asyncio
async def test_complete_text_posts_chat_completions(monkeypatch):
    captured: dict = {}

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "ответ"}}]}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, headers=None, json=None):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    text = await _provider().complete_text(
        [{"role": "user", "text": "привет"}],
        max_tokens=20,
        temperature=0.1,
    )
    assert text == "ответ"
    assert captured["url"] == "https://ai.api.cloud.yandex.net/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Api-Key key"
    assert captured["headers"]["OpenAI-Project"] == "folder"
    assert captured["headers"]["x-folder-id"] == "folder"
    assert captured["json"]["model"] == "gpt://folder/aliceai-llm-flash"
    assert captured["json"]["messages"] == [{"role": "user", "content": "привет"}]
    assert "modelUri" not in captured["json"]
    json.dumps(captured["json"])

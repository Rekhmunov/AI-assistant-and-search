"""Perplexity Agent API: уровни effort, источники и разбор ответа."""

from app.core.config import Settings
from app.services.perplexity_sources import map_perplexity_sources
from app.services.providers.factory import create_llm_provider, llm_model_label
from app.services.perplexity import (
    CitationRewriter,
    _merge_images,
    _merge_search_results,
    PerplexityProvider,
    agent_input_messages,
    is_perplexity_provider,
    normalize_chat_messages,
    order_search_results,
    output_text_from_response,
    search_results_from_response,
)
from app.services.perplexity_effort import normalize_effort
from app.services.prompts.store import PromptStore


def test_map_search_results_preferred_over_citations():
    sources = map_perplexity_sources(
        search_results=[
            {
                "title": "Иваново — Wikipedia",
                "url": "https://ru.wikipedia.org/wiki/Иваново",
                "snippet": "Город в России",
            }
        ],
        citations=["https://example.com/other"],
    )
    assert len(sources) == 1
    assert sources[0].index == 1
    assert "Иваново" in sources[0].title
    assert sources[0].snippet == "Город в России"


def test_map_citations_fallback():
    sources = map_perplexity_sources(citations=["https://docs.perplexity.ai/start"])
    assert len(sources) == 1
    assert sources[0].url.startswith("https://docs.perplexity.ai")


def test_create_perplexity_provider():
    llm = create_llm_provider("perplexity", None, PromptStore(None, None))  # type: ignore[arg-type]
    assert isinstance(llm, PerplexityProvider)


def test_llm_model_label_perplexity():
    llm = create_llm_provider("perplexity", None, PromptStore(None, None))  # type: ignore[arg-type]
    assert llm_model_label(llm, "lite") == "fast"
    assert llm_model_label(llm, "pro") == "low"


def test_legacy_sonar_env_maps_to_effort():
    settings = Settings(perplexity_model_lite="sonar", perplexity_model_pro="sonar-pro")
    assert settings.perplexity_model_lite == "fast"
    assert settings.perplexity_model_pro == "low"
    assert normalize_effort("sonar-reasoning-pro", "low") == "low"
    assert normalize_effort("medium", "fast") == "medium"


def test_agent_url_is_not_sonar():
    llm = PerplexityProvider(Settings(perplexity_api_key="k", perplexity_base_url="https://api.perplexity.ai"))
    assert llm._agent_url().endswith("/v1/agent")
    payload = llm._search_payload("курс доллара", [], model="pro", prior_sources_block="")
    assert payload["effort"] == "low"
    assert "model" not in payload
    assert "instructions" not in payload
    assert "image_search" not in payload["input"][-1]["content"]
    assert not any(tool.get("type") == "image_search" for tool in payload.get("tools") or [])
    lite = llm._search_payload("что такое НДС", [], model="lite", prior_sources_block="")
    assert lite["effort"] == "fast"
    assert "instructions" not in lite
    assert "tools" not in lite
    assert "что такое НДС" in lite["input"][-1]["content"]
    custom = llm._search_payload(
        "что такое НДС",
        [],
        model="lite",
        prior_sources_block="",
        search_prompt="Свой промпт поиска",
    )
    assert custom["input"][-1]["content"].startswith("Свой промпт поиска")


def test_direct_payload_disables_tools():
    llm = PerplexityProvider(Settings(perplexity_api_key="k"))
    payload = llm._direct_payload(
        model="lite",
        instructions="sys",
        input_items="привет",
        stream=False,
        max_output_tokens=32,
        temperature=0.2,
    )
    assert payload["model"] == "openai/gpt-6-luna"
    assert "effort" not in payload
    assert "tools" not in payload


def test_output_text_and_search_results_from_agent_response():
    data = {
        "output": [
            {
                "type": "search_results",
                "results": [
                    {"id": 2, "url": "https://b.example", "title": "B", "snippet": "bb"},
                    {"id": 1, "url": "https://a.example", "title": "A", "snippet": "aa"},
                ],
            },
            {
                "type": "message",
                "content": [{"type": "output_text", "text": "Ответ [1]"}],
            },
        ]
    }
    assert output_text_from_response(data) == "Ответ [1]"
    ordered = order_search_results(search_results_from_response(data))
    sources = map_perplexity_sources(search_results=ordered)
    assert [s.url for s in sources] == ["https://a.example", "https://b.example"]
    assert [s.index for s in sources] == [1, 2]


def test_duplicate_stream_results_are_merged_once():
    results: list[dict] = []
    batch = [{"id": 1, "url": "https://a.example", "title": "A", "snippet": "aa"}]
    _merge_search_results(results, batch)
    _merge_search_results(results, batch)
    assert len(results) == 1

    images: list[dict] = []
    shot = [{"image_url": "https://img.example/a.jpg", "origin_url": "https://a.example"}]
    _merge_images(images, shot)
    _merge_images(images, shot)
    assert len(images) == 1


def test_citation_rewriter_maps_web_markers_across_chunks():
    rewriter = CitationRewriter()
    assert rewriter.push("Факт [web:") == "Факт "
    assert rewriter.push("2] дальше") == "[2] дальше"
    assert rewriter.flush() == ""


def test_agent_input_drops_system_role():
    items = agent_input_messages(
        [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "вопрос"},
        ]
    )
    assert items == [{"type": "message", "role": "user", "content": "вопрос"}]


def test_is_perplexity_provider():
    assert is_perplexity_provider("perplexity")
    assert not is_perplexity_provider("yandex_gpt")


def test_normalize_merges_consecutive_user_messages():
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": "a1"},
        {"role": "user", "content": "sources block"},
        {"role": "user", "content": "q2"},
    ]
    out = normalize_chat_messages(messages)
    roles = [m["role"] for m in out]
    assert roles == ["system", "user", "assistant", "user"]
    assert "sources block" in out[-1]["content"]
    assert "q2" in out[-1]["content"]


def test_normalize_merges_failed_turn_user_messages():
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "first question"},
        {"role": "user", "content": "retry question"},
    ]
    out = normalize_chat_messages(messages)
    assert [m["role"] for m in out] == ["system", "user"]
    assert "first question" in out[1]["content"]
    assert "retry question" in out[1]["content"]


def test_perplexity_build_user_turn_merges_sources():
    llm = create_llm_provider("perplexity", None, PromptStore(None, None))  # type: ignore[arg-type]
    assert isinstance(llm, PerplexityProvider)
    content = llm._build_user_turn("что нового?", prior_sources_block="[1] Example\nURL: https://ex.com")
    assert "Example" in content
    assert "что нового?" in content

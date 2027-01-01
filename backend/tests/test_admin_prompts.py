"""Настройки провайдеров и промптов."""

from app.core.config import Settings
from app.services.app_settings import SETTING_KEYS, _retire_provider_setting, default_for_key
from app.services.prompts.catalog import PROMPT_CATALOG, PROMPT_SETTING_KEYS
from app.services.prompts.defaults import DEFAULT_LLM_PROVIDER, DEFAULT_SEARCH_PROVIDER, PROMPT_DEFAULTS
from app.services.prompts.router_defaults import (
    FLOW_ROUTER_SYSTEM,
    LEGACY_FLOW_ROUTER_SYSTEM,
    PREVIOUS_FLOW_ROUTER_SYSTEM,
)
from app.services.providers.registry import VALID_LLM_IDS, list_llm_providers


def test_prompt_catalog_matches_defaults():
    for p in PROMPT_CATALOG:
        assert p.id in PROMPT_DEFAULTS
        assert p.setting_key in SETTING_KEYS
        assert p.default == PROMPT_DEFAULTS[p.id]


def test_provider_defaults():
    assert default_for_key("llm_provider") == DEFAULT_LLM_PROVIDER
    assert default_for_key("search_provider") == DEFAULT_SEARCH_PROVIDER


def test_prompt_setting_keys_registered():
    for key in PROMPT_SETTING_KEYS:
        assert key in SETTING_KEYS


def test_active_providers_have_editable_prompts():
    providers = {p.provider for p in PROMPT_CATALOG}
    assert {"alice_flash", "deepseek", "perplexity"} <= providers
    assert "yandex_gpt" not in providers
    assert VALID_LLM_IDS == frozenset({"alice_flash", "deepseek"})
    assert [p.id for p in list_llm_providers(Settings())] == ["alice_flash", "deepseek"]
    assert _retire_provider_setting("llm_provider", "perplexity") == DEFAULT_LLM_PROVIDER
    assert _retire_provider_setting("llm_provider", "yandex_gpt") == "alice_flash"
    assert DEFAULT_LLM_PROVIDER == "alice_flash"
    for prompt_id in (
        "deepseek_answer_search",
        "deepseek_rewriter_system",
        "yandex_gpt_answer_search",
        "perplexity_answer_search",
        "perplexity_answer_direct",
        "perplexity_answer_vision",
        "perplexity_vision_search",
        "perplexity_follow_ups_system",
    ):
        assert prompt_id in PROMPT_DEFAULTS
        assert f"prompt_{prompt_id}" in PROMPT_SETTING_KEYS
    for prompt_id in (
        "yandex_gpt_extract_course_addon",
        "yandex_gpt_extract_financial_addon",
        "deepseek_extract_course_addon",
        "deepseek_extract_financial_addon",
        "yandex_gpt_answer_vision",
    ):
        assert prompt_id not in {p.id for p in PROMPT_CATALOG}
    assert "deepseek_answer_vision" in {p.id for p in PROMPT_CATALOG}
    assert PROMPT_CATALOG[-1].id == "flow_router_system"
    assert PROMPT_CATALOG[-1].provider == "router"
    assert "needs_search" in PROMPT_DEFAULTS["flow_router_system"]
    assert "force_yandex" not in PROMPT_DEFAULTS["flow_router_system"]
    assert "image_generate" not in PROMPT_DEFAULTS["flow_router_system"]
    assert "compress_pdf" not in PROMPT_DEFAULTS["flow_router_system"]
    assert _retire_provider_setting("prompt_flow_router_system", LEGACY_FLOW_ROUTER_SYSTEM) == FLOW_ROUTER_SYSTEM
    assert _retire_provider_setting("prompt_flow_router_system", PREVIOUS_FLOW_ROUTER_SYSTEM) == FLOW_ROUTER_SYSTEM
    assert _retire_provider_setting("prompt_flow_router_system", "свой промпт") == "свой промпт"

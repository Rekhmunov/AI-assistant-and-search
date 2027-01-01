"""Настройки провайдеров и промптов."""

from app.services.app_settings import SETTING_KEYS, default_for_key
from app.services.prompts.catalog import PROMPT_CATALOG, PROMPT_SETTING_KEYS
from app.services.prompts.defaults import DEFAULT_LLM_PROVIDER, DEFAULT_SEARCH_PROVIDER, PROMPT_DEFAULTS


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
    assert {"yandex_gpt", "deepseek", "perplexity"} <= providers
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

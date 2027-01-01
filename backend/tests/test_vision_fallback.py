"""Vision: только GigaChat."""

from app.core.config import Settings
from app.services.prompts.defaults import DEFAULT_VISION_PROVIDER, PROMPT_DEFAULTS
from app.services.providers.registry import VALID_VISION_IDS, list_vision_providers
from app.services.vision_service import (
    VISION_FALLBACK_ORDER,
    _looks_like_refusal,
    build_vision_fallback_chain,
)


def test_default_vision_provider_is_gigachat():
    assert DEFAULT_VISION_PROVIDER == "gigachat"
    assert VALID_VISION_IDS == frozenset({"gigachat"})


def test_vision_fallback_is_gigachat_only():
    assert build_vision_fallback_chain("gigachat") == ("gigachat",)
    assert build_vision_fallback_chain("anthropic_claude") == ("gigachat",)
    assert VISION_FALLBACK_ORDER == ("gigachat",)


def test_registry_lists_gigachat_vision_only():
    settings = Settings(gigachat_credentials="creds")
    providers = list_vision_providers(settings)
    assert [p.id for p in providers] == ["gigachat"]


def test_alice_vlm_prompt_default_registered():
    assert "alice_vlm_answer_vision" in PROMPT_DEFAULTS


def test_looks_like_refusal_detects_russian_decline():
    assert _looks_like_refusal("Извините, я не могу обработать это изображение.")
    assert not _looks_like_refusal("На фото изображён чайник Bosch, модель видна на упаковке.")

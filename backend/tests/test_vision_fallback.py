"""Vision: после скрытия GigaChat активных провайдеров нет."""

from app.core.config import Settings
from app.services.prompts.defaults import DEFAULT_VISION_PROVIDER
from app.services.providers.registry import VALID_VISION_IDS, list_vision_providers
from app.services.vision_service import (
    VISION_FALLBACK_ORDER,
    _looks_like_refusal,
    build_vision_fallback_chain,
)


def test_no_vision_provider_is_enabled():
    assert DEFAULT_VISION_PROVIDER == ""
    assert VALID_VISION_IDS == frozenset()
    assert VISION_FALLBACK_ORDER == ()
    assert build_vision_fallback_chain("gigachat") == ()
    assert list_vision_providers(Settings()) == []


def test_looks_like_refusal_detects_russian_decline():
    assert _looks_like_refusal("Извините, я не могу обработать это изображение.")
    assert not _looks_like_refusal("На фото изображён чайник Bosch, модель видна на упаковке.")

"""Vision: фото анализирует DeepSeek Flash."""

import base64
from io import BytesIO

from PIL import Image

from app.core.config import Settings
from app.services.attachment_bundle import VisionImage
from app.services.deepseek import DeepSeekProvider, _deepseek_image_data_url
from app.services.perplexity import PerplexityProvider
from app.services.providers.registry import VALID_VISION_IDS
from app.services.vision_service import (
    VISION_FALLBACK_ORDER,
    _looks_like_refusal,
    build_vision_fallback_chain,
    resolve_vision_provider_id,
)


def test_vision_chain_uses_deepseek():
    assert VALID_VISION_IDS == frozenset({"deepseek"})
    assert VISION_FALLBACK_ORDER == ("deepseek",)
    assert build_vision_fallback_chain("deepseek") == ("deepseek",)
    assert build_vision_fallback_chain("perplexity") == ()
    assert build_vision_fallback_chain("") == ()


def test_deepseek_vision_relabels_jpeg_saved_as_heic():
    buf = BytesIO()
    Image.new("RGB", (8, 8), "red").save(buf, format="JPEG")
    encoded = base64.standard_b64encode(buf.getvalue()).decode("ascii")
    image_url = _deepseek_image_data_url(
        VisionImage(filename="a.heic", media_type="image/heic", data_base64=encoded)
    )
    assert image_url.startswith("data:image/jpeg;base64,")


def test_deepseek_vision_messages_use_flash_and_attach_image():
    buf = BytesIO()
    Image.new("RGB", (8, 8), "blue").save(buf, format="JPEG")
    encoded = base64.standard_b64encode(buf.getvalue()).decode("ascii")
    llm = DeepSeekProvider(Settings(deepseek_api_key="k", deepseek_model_lite="deepseek-flash"))
    messages = llm._vision_messages(
        "sys",
        "что на фото?",
        [VisionImage(filename="a.jpg", media_type="image/jpeg", data_base64=encoded)],
        [],
    )
    content = messages[-1]["content"]
    assert content[0]["type"] == "text"
    assert "что на фото?" in content[0]["text"]
    assert content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert llm.settings.deepseek_model_lite == "deepseek-flash"
    long_query = "документ " + ("а" * 5000)
    long_messages = llm._vision_messages(
        "sys",
        long_query,
        [VisionImage(filename="a.jpg", media_type="image/jpeg", data_base64=encoded)],
        [],
    )
    assert long_query in long_messages[-1]["content"][0]["text"]


def test_perplexity_vision_helpers_still_build_image_input():
    buf = BytesIO()
    Image.new("RGB", (8, 8), "blue").save(buf, format="JPEG")
    encoded = base64.standard_b64encode(buf.getvalue()).decode("ascii")
    llm = PerplexityProvider(Settings(perplexity_api_key="k"))
    items = llm._vision_input(
        "что на фото?",
        [VisionImage(filename="a.jpg", media_type="image/jpeg", data_base64=encoded)],
        [],
    )
    assert items[-1]["content"][1]["image_url"].startswith("data:image/jpeg;base64,")


def test_deepseek_vision_rejects_unreadable_image():
    llm = DeepSeekProvider(Settings(deepseek_api_key="k"))
    try:
        llm._vision_messages(
            "sys",
            "что на фото?",
            [VisionImage(filename="a.bin", media_type="application/octet-stream", data_base64="!!!!")],
            [],
        )
    except Exception as exc:
        assert "фото" in str(exc).lower() or "DeepSeek" in str(exc)
    else:
        raise AssertionError("unreadable image must not be sent as a text-only request")


def test_looks_like_refusal_detects_russian_decline():
    assert _looks_like_refusal("Извините, я не могу обработать это изображение.")
    assert not _looks_like_refusal("На фото изображён чайник Bosch, модель видна на упаковке.")


def test_resolve_vision_requires_deepseek_key(monkeypatch):
    import asyncio

    monkeypatch.setattr(
        "app.services.vision_service.get_settings",
        lambda: Settings(deepseek_api_key=""),
    )
    assert asyncio.run(resolve_vision_provider_id(None, None)) == ""

    monkeypatch.setattr(
        "app.services.vision_service.get_settings",
        lambda: Settings(deepseek_api_key="k"),
    )
    assert asyncio.run(resolve_vision_provider_id(None, None)) == "deepseek"

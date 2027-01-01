"""Vision работает только в режиме Perplexity."""

from app.services.perplexity import PerplexityProvider
from app.services.attachment_bundle import VisionImage
from app.core.config import Settings
from app.services.providers.registry import VALID_VISION_IDS
from app.services.vision_service import (
    VISION_FALLBACK_ORDER,
    _looks_like_refusal,
    build_vision_fallback_chain,
)


def test_vision_chain_only_for_perplexity():
    assert VALID_VISION_IDS == frozenset({"perplexity"})
    assert VISION_FALLBACK_ORDER == ("perplexity",)
    assert build_vision_fallback_chain("perplexity") == ("perplexity",)
    assert build_vision_fallback_chain("gigachat") == ()
    assert build_vision_fallback_chain("") == ()


def test_perplexity_vision_relabels_jpeg_saved_as_heic():
    import base64
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (8, 8), "red").save(buf, format="JPEG")
    encoded = base64.standard_b64encode(buf.getvalue()).decode("ascii")
    llm = PerplexityProvider(Settings(perplexity_api_key="k"))
    items = llm._vision_input(
        "что на фото?",
        [VisionImage(filename="a.heic", media_type="image/heic", data_base64=encoded)],
        [],
    )
    image_url = items[-1]["content"][1]["image_url"]
    assert image_url.startswith("data:image/jpeg;base64,")


def test_perplexity_vision_input_attaches_image():
    import base64
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (8, 8), "blue").save(buf, format="JPEG")
    encoded = base64.standard_b64encode(buf.getvalue()).decode("ascii")
    llm = PerplexityProvider(Settings(perplexity_api_key="k"))
    items = llm._vision_input(
        "что на фото?",
        [VisionImage(filename="a.jpg", media_type="image/jpeg", data_base64=encoded)],
        [],
    )
    content = items[-1]["content"]
    assert content[0]["type"] == "input_text"
    assert "что на фото?" in content[0]["text"]
    assert content[1]["image_url"].startswith("data:image/jpeg;base64,")
    payload = llm._direct_payload(
        model="pro",
        instructions="sys",
        input_items=items,
        stream=True,
        max_output_tokens=200,
        temperature=0.2,
    )
    assert payload["model"] == "openai/gpt-6-luna"
    assert "effort" not in payload


def test_looks_like_refusal_detects_russian_decline():
    assert _looks_like_refusal("Извините, я не могу обработать это изображение.")
    assert not _looks_like_refusal("На фото изображён чайник Bosch, модель видна на упаковке.")

"""Фабрика LLM-провайдеров."""

from app.core.config import Settings
from app.services.alice_flash import AliceFlashProvider
from app.services.deepseek import DeepSeekProvider
from app.services.perplexity import PerplexityProvider
from app.services.providers.factory import create_llm_provider, llm_model_label
from app.services.prompts.store import PromptStore


def test_create_alice_flash_default():
    llm = create_llm_provider("alice_flash", None, PromptStore(None, None))  # type: ignore[arg-type]
    assert isinstance(llm, AliceFlashProvider)


def test_legacy_yandex_gpt_creates_alice_flash():
    llm = create_llm_provider("yandex_gpt", None, PromptStore(None, None))  # type: ignore[arg-type]
    assert isinstance(llm, AliceFlashProvider)


def test_create_deepseek():
    llm = create_llm_provider("deepseek", None, PromptStore(None, None))  # type: ignore[arg-type]
    assert isinstance(llm, DeepSeekProvider)


def test_create_perplexity():
    llm = create_llm_provider("perplexity", None, PromptStore(None, None))  # type: ignore[arg-type]
    assert isinstance(llm, PerplexityProvider)


def test_llm_model_label_alice_flash():
    llm = create_llm_provider("alice_flash", None, PromptStore(None, None))  # type: ignore[arg-type]
    uri = llm_model_label(llm, "lite")
    assert uri.endswith("/aliceai-llm-flash")
    assert Settings(yandex_folder_id="folder").alice_flash_model_uri() == "gpt://folder/aliceai-llm-flash"
    assert Settings(yandex_folder_id="folder").yandex_model_uri("lite").endswith("/yandexgpt-5.1")


def test_llm_model_label_deepseek():
    llm = create_llm_provider("deepseek", None, PromptStore(None, None))  # type: ignore[arg-type]
    assert llm_model_label(llm, "lite") == "deepseek-flash"
    assert llm_model_label(llm, "pro") == "deepseek-flash"
    assert Settings(deepseek_model_lite="deepseek-v4-flash").deepseek_model_lite == "deepseek-flash"
    assert Settings(deepseek_model_lite="deepseek-v4-flash-vision-exp").deepseek_model_lite == "deepseek-flash"
    assert Settings(deepseek_model_pro="deepseek-v4-pro").deepseek_model_pro == "deepseek-flash"



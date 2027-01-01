from app.services.prompts.defaults import PROMPT_DEFAULTS
from app.services.prompts.yandex_answer_core import ANSWER_DIRECT, ANSWER_SEARCH


def test_answer_prompts_do_not_prescribe_chart_blocks():
    assert "```chart" not in ANSWER_SEARCH
    assert "```chart" not in ANSWER_DIRECT
    assert "Если просят график" not in ANSWER_SEARCH
    for key, text in PROMPT_DEFAULTS.items():
        if "answer_" in key:
            assert "```chart" not in text, key
            assert "Если просят график" not in text, key


def test_answer_prompts_ask_for_any_ready_document():
    line = "Если просят готовый документ, выдай его целиком в одном блоке ```markdown."
    assert line in ANSWER_SEARCH
    assert line in ANSWER_DIRECT
    assert "договор, оферту" not in ANSWER_SEARCH


def test_direct_answer_prompt_lists_short_capabilities():
    line = "поиск в интернете с источниками, анализ документов и фото, множество агентных задач."
    assert line in ANSWER_DIRECT
    for key in (
        "yandex_gpt_answer_direct",
        "deepseek_answer_direct",
        "gigachat_answer_direct",
        "alice_vlm_answer_direct",
        "perplexity_answer_direct",
    ):
        text = PROMPT_DEFAULTS[key]
        assert line in text, key
        assert "скачать в Word или PDF" not in text, key
        assert "голосовой ввод" not in text, key
        assert "отвечать по шагам" not in text, key


def test_answer_prompts_ask_for_markdown_headings():
    line = "Отвечай в markdown. Заголовок раздела пиши как ## Название."
    assert line in ANSWER_SEARCH
    assert line in ANSWER_DIRECT
    assert "обычным текстом" not in ANSWER_SEARCH
    for key, text in PROMPT_DEFAULTS.items():
        if "answer_" in key:
            assert "## Название" in text, key

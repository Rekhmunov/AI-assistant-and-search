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


def test_answer_prompts_ask_for_bold_section_headings():
    line = "Заголовок раздела пиши отдельной строкой: **Название**."
    assert line in ANSWER_SEARCH
    assert line in ANSWER_DIRECT
    assert "без # и **" not in ANSWER_SEARCH
    assert "без # и **" not in ANSWER_DIRECT
    for key, text in PROMPT_DEFAULTS.items():
        if "answer_" in key:
            assert line in text, key

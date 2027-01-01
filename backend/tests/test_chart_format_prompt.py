from app.services.prompts.chart_format import ANSWER_CHART_FORMAT
from app.services.prompts.defaults import PROMPT_DEFAULTS
from app.services.prompts.yandex_answer_core import ANSWER_DIRECT, ANSWER_SEARCH


def test_chart_format_mentions_chart_block():
    assert "```chart" in ANSWER_CHART_FORMAT
    assert "GlosixChart v1" in ANSWER_CHART_FORMAT


def test_yandex_answer_prompts_include_chart_format():
    assert "Графики и диаграммы" in ANSWER_SEARCH
    assert "```chart" in ANSWER_DIRECT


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

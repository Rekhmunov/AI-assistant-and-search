from app.services.agent.assistant_bot_handler import _format_for_max_chat, _split_for_max
from app.services.bot_message_format import prepare_max_message


def test_max_chat_keeps_heading_and_code_fence():
    source = "## Раздел\n\nТекст [1].\n\n```python\nprint(1)\n```\n"
    formatted = _format_for_max_chat(source)
    assert "## Раздел" in formatted
    assert "**Раздел**" not in formatted
    assert "```python" in formatted
    assert "print(1)" in formatted
    assert "[1]" not in formatted


def test_max_chat_does_not_treat_code_as_table_or_citation():
    source = "```\n| a | b |\n| --- | --- |\n| [1] | 2 |\n```"
    formatted = _format_for_max_chat(source)
    assert "| a | b |" in formatted
    assert "[1]" in formatted


def test_split_keeps_short_fence_intact():
    fence = "```python\n" + "\n".join(f"line {i}" for i in range(20)) + "\n```"
    text = "начало\n\n" + fence + "\n\nконец"
    parts = _split_for_max(text, max_len=80)
    joined = "\n".join(parts)
    assert "```python" in joined
    assert any(part.startswith("```python") and part.rstrip().endswith("```") for part in parts)


def test_max_chat_turns_equation_latex_into_plain_symbols():
    source = "\\[\n3(x - 2) + 5 = 2x + 1\n\\]\n\nПроверка: \\(3 \\cdot 0 + 5 = 5\\)."
    formatted = _format_for_max_chat(source)
    assert "\\[" not in formatted
    assert "\\cdot" not in formatted
    assert "3(x - 2) + 5 = 2x + 1" in formatted
    assert "3 · 0 + 5 = 5" in formatted
    text, fmt = prepare_max_message(formatted)
    assert "\\cdot" not in text
    assert "3 · 0 + 5 = 5" in text
    assert fmt in {"markdown", None}


def test_prepared_answer_keeps_quote_and_inline_code():
    formatted = _format_for_max_chat("> Важно\n\nКод `limit` внутри.")
    text, fmt = prepare_max_message(formatted)
    assert fmt == "markdown"
    assert "> Важно" in text
    assert "`limit`" in text

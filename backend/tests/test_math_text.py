from app.services.math_text import format_math_text


EQUATION_ANSWER = """На фото дано уравнение:

\\[
3(x - 2) + 5 = 2x + 1
\\]

**Проверка:** \\(3(2 - 2) + 5 = 3 \\cdot 0 + 5 = 5\\); \\(2 \\cdot 2 + 1 = 5\\).
"""


def test_equation_answer_loses_latex_brackets_and_cdot():
    rendered = format_math_text(EQUATION_ANSWER)
    assert "\\[" not in rendered
    assert "\\]" not in rendered
    assert "\\(" not in rendered
    assert "\\cdot" not in rendered
    assert "3(x - 2) + 5 = 2x + 1" in rendered
    assert "3 · 0 + 5 = 5" in rendered
    assert "2 · 2 + 1 = 5" in rendered


def test_math_inside_code_fence_stays_raw():
    source = "```\n\\(a \\cdot b\\)\n```"
    assert format_math_text(source) == source


def test_plain_price_is_unchanged():
    assert format_math_text("Цена выросла до $8.") == "Цена выросла до $8."

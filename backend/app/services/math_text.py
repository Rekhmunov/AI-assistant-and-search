"""Перевод простой LaTeX-записи в обычный текст для чата MAX."""

from __future__ import annotations

import re

_FENCE_RE = re.compile(r"```[\s\S]*?```")
_MATH_RE = re.compile(
    r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)",
    re.DOTALL,
)

_COMMANDS = {
    "cdot": "·",
    "times": "×",
    "div": "÷",
    "pm": "±",
    "mp": "∓",
    "leq": "≤",
    "geq": "≥",
    "neq": "≠",
    "approx": "≈",
    "infty": "∞",
    "ldots": "…",
    "dots": "…",
}

_SUPER = str.maketrans("0123456789+-=()ni", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ")
_SUB = str.maketrans("0123456789+-=()aeioruvx", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑᵢₒᵣᵤᵥₓ")


def _script(value: str, table: dict[int, str]) -> str:
    mapped = value.translate(table)
    if mapped != value and all(ord(ch) > 127 or ch in "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑᵢₒᵣᵤᵥₓ" for ch in mapped):
        return mapped
    return value


def format_math_expression(expr: str) -> str:
    text = expr.strip()
    text = text.replace(r"\left", "").replace(r"\right", "")
    text = re.sub(r"\\(?:text|mathrm|mathbf|operatorname)\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", text)
    text = re.sub(r"\\sqrt\{([^{}]+)\}", r"√(\1)", text)
    for name, symbol in _COMMANDS.items():
        text = text.replace("\\" + name, symbol)
    text = re.sub(r"\^\{([^{}]+)\}", lambda m: _script(m.group(1), _SUPER), text)
    text = re.sub(r"_\{([^{}]+)\}", lambda m: _script(m.group(1), _SUB), text)
    text = re.sub(r"\^([0-9])", lambda m: m.group(1).translate(_SUPER), text)
    text = re.sub(r"_([0-9])", lambda m: m.group(1).translate(_SUB), text)
    text = text.replace(r"\,", " ").replace(r"\;", " ").replace(r"\!", "")
    text = text.replace(r"\{", "{").replace(r"\}", "}")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _replace_math(chunk: str) -> str:
    def repl(match: re.Match[str]) -> str:
        body = next(group for group in match.groups() if group is not None)
        rendered = format_math_expression(body)
        if match.group(0).startswith("$$") or match.group(0).startswith("\\["):
            return f"\n{rendered}\n"
        return rendered

    return _MATH_RE.sub(repl, chunk)


def format_math_text(text: str) -> str:
    """Заменяет завершённые формулы \\(...\\) и \\[...\\] вне блоков кода."""
    if not text or ("\\" not in text and "$$" not in text):
        return text
    parts: list[str] = []
    last = 0
    for match in _FENCE_RE.finditer(text):
        parts.append(_replace_math(text[last:match.start()]))
        parts.append(match.group(0))
        last = match.end()
    parts.append(_replace_math(text[last:]))
    return "".join(parts)

"""Подготовка текста и формата для MAX Bot API (markdown / html, переносы строк)."""

from __future__ import annotations

import re
from html import escape, unescape
from html.parser import HTMLParser

# dev.max.ru/docs-api/methods/POST/messages — text до 4000 символов
MAX_MESSAGE_TEXT_LIMIT = 4000

_HTML_TAG_RE = re.compile(r"<[a-z][\s\S]*?>", re.IGNORECASE)
_MARKDOWN_RE = re.compile(
    r"(\*\*.+\*\*|__.+__|~~.+~~|\+\+.+?\+\+|\[.+\]\([^)]+\)|`[^`]+`|\^\^.+?\^\^)",
    re.DOTALL,
)
_HEADING_LINE_RE = re.compile(r"(?m)^#{1,6}\s+\S")
_QUOTE_LINE_RE = re.compile(r"(?m)^>\s?")
_FENCE_SPLIT_RE = re.compile(r"```[^\n]*\n?([\s\S]*?)(?:```|$)")
_INLINE_TOKEN_RE = re.compile(
    r"(`[^`\n]+`|\*\*[^*\n]+\*\*|__[^_\n]+__|~~[^~\n]+~~|\[[^\]\n]+\]\([^)\n]+\)|\*[^*\n]+\*|_[^_\n]+_)"
)
_MD_LINK_RE = re.compile(r"^\[([^\]]+)\]\(([^)]+)\)$")
_HTTP_HREF_RE = re.compile(r"^https?://", re.IGNORECASE)

_BLOCK_TAGS = frozenset({"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"})
_LIST_TAGS = frozenset({"ul", "ol"})
_INLINE_MD = {
    "b": ("**", "**"),
    "strong": ("**", "**"),
    "i": ("*", "*"),
    "em": ("*", "*"),
    "u": ("++", "++"),
    "ins": ("++", "++"),
    "del": ("~~", "~~"),
    "s": ("~~", "~~"),
    "code": ("`", "`"),
}
_STRIP_TAGS = frozenset({"font", "span"})

# Markdown hard line break: два пробела перед переводом строки (dev.max.ru, раздел Markdown).
_MD_SOFT_BREAK = "  \n"


def detect_max_text_format(text: str) -> str | None:
    """Вернуть format для MAX API или None для обычного текста."""
    if _HTML_TAG_RE.search(text):
        return "html"
    if _MARKDOWN_RE.search(text) or _HEADING_LINE_RE.search(text) or _QUOTE_LINE_RE.search(text):
        return "markdown"
    if "```" in text:
        return "markdown"
    return None


def truncate_max_message_text(text: str, *, limit: int = MAX_MESSAGE_TEXT_LIMIT) -> str:
    """Обрезает текст до лимита MAX API, не ломая UTF-8."""
    if len(text) <= limit:
        return text
    trimmed = text[: limit - 1].rstrip()
    return f"{trimmed}…"


def prepare_max_message(text: str, text_format: str | None = None) -> tuple[str, str | None]:
    """
    Нормализовать текст перед отправкой в MAX.

    HTML из редактора и plain-текст с переносами → format=markdown:
    - абзац: пустая строка (\\n\\n);
    - строка внутри абзаца: два пробела + \\n (hard break в Markdown).
    Явный text_format=html оставляем для обратной совместимости (<br/>).
    """
    text = truncate_max_message_text(text.strip())
    if not text:
        return text, text_format

    if text_format == "html":
        return _html_to_max_html(text), "html"

    # Многострочный код MAX надёжнее показывает через HTML <pre>.
    # Проверяем ограждение раньше HTML-тегов: внутри кода могут быть < и >.
    # Готовый HTML нельзя прогонять через _html_to_max_html: тот снимает h1 и blockquote.
    if text_format != "markdown" and "```" in text:
        return truncate_max_html(markdown_to_max_html(text)), "html"

    if text_format == "markdown":
        return _plain_newlines_to_max_markdown(text), "markdown"

    fmt = text_format or detect_max_text_format(text)
    if fmt == "html" or _HTML_TAG_RE.search(text):
        return _html_to_max_markdown(text), "markdown"

    if fmt == "markdown" or "\n" in text:
        return _plain_newlines_to_max_markdown(text), "markdown"

    return text, text_format


def _plain_newlines_to_max_markdown(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    blocks: list[str] = []
    normal: list[str] = []
    quote: list[str] = []

    def flush_normal() -> None:
        if normal:
            blocks.append(_MD_SOFT_BREAK.join(normal))
            normal.clear()

    def flush_quote() -> None:
        if quote:
            blocks.append("\n".join(quote))
            quote.clear()

    for raw_line in text.split("\n"):
        line = raw_line.strip()
        if not line:
            flush_normal()
            flush_quote()
            continue
        heading = re.match(r"^#{1,6}\s+(.+)$", line)
        if heading:
            flush_normal()
            flush_quote()
            # MAX показывает все уровни заголовка одинаково, синтаксис — «# текст».
            blocks.append("# " + heading.group(1).strip())
            continue
        if line.startswith(">"):
            flush_normal()
            quote.append("> " + line[1:].strip())
            continue
        flush_quote()
        normal.append(line)
    flush_normal()
    flush_quote()
    return "\n\n".join(blocks)


def _inline_markdown_to_html(text: str) -> str:
    parts: list[str] = []
    pos = 0
    for match in _INLINE_TOKEN_RE.finditer(text):
        parts.append(escape(text[pos:match.start()]))
        token = match.group(0)
        if token.startswith("`"):
            parts.append(f"<code>{escape(token[1:-1])}</code>")
        elif token.startswith("**") or token.startswith("__"):
            parts.append(f"<b>{escape(token[2:-2])}</b>")
        elif token.startswith("~~"):
            parts.append(f"<s>{escape(token[2:-2])}</s>")
        elif token.startswith("["):
            link = _MD_LINK_RE.match(token)
            href = (link.group(2).strip() if link else "")
            label = link.group(1) if link else token
            if link and _HTTP_HREF_RE.match(href):
                parts.append(f'<a href="{escape(href, quote=True)}">{escape(label)}</a>')
            else:
                parts.append(escape(label if link else token))
        else:
            parts.append(f"<i>{escape(token[1:-1])}</i>")
        pos = match.end()
    parts.append(escape(text[pos:]))
    return "".join(parts)


def markdown_to_max_html(text: str) -> str:
    """Markdown ответа → HTML MAX: заголовки, цитаты и блоки <pre>."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    chunks: list[str] = []
    pos = 0
    for match in _FENCE_SPLIT_RE.finditer(text):
        chunks.append(_markdown_blocks_to_html(text[pos:match.start()]))
        code = match.group(1).rstrip("\n")
        chunks.append(f"<pre>{escape(code)}</pre>")
        pos = match.end()
    chunks.append(_markdown_blocks_to_html(text[pos:]))
    return "<br/><br/>".join(chunk for chunk in chunks if chunk)


def _markdown_blocks_to_html(text: str) -> str:
    if not text.strip():
        return ""
    blocks: list[str] = []
    paragraph: list[str] = []
    quote: list[str] = []

    def flush_paragraph() -> None:
        if paragraph:
            blocks.append("<br/>".join(_inline_markdown_to_html(line) for line in paragraph))
            paragraph.clear()

    def flush_quote() -> None:
        if quote:
            body = "<br/>".join(_inline_markdown_to_html(line) for line in quote)
            blocks.append(f"<blockquote>{body}</blockquote>")
            quote.clear()

    for raw_line in text.split("\n"):
        line = raw_line.strip()
        if not line:
            flush_paragraph()
            flush_quote()
            continue
        heading = re.match(r"^#{1,6}\s+(.+)$", line)
        if heading:
            flush_paragraph()
            flush_quote()
            blocks.append(f"<h1>{_inline_markdown_to_html(heading.group(1).strip())}</h1>")
            continue
        if line.startswith(">"):
            flush_paragraph()
            quote.append(line[1:].strip())
            continue
        flush_quote()
        paragraph.append(line)
    flush_paragraph()
    flush_quote()
    return "<br/><br/>".join(blocks)


def truncate_max_html(html: str, *, limit: int = MAX_MESSAGE_TEXT_LIMIT) -> str:
    if len(html) <= limit:
        return html
    cut = html[: max(0, limit - 1)]
    last_lt = cut.rfind("<")
    last_gt = cut.rfind(">")
    if last_lt > last_gt:
        cut = cut[:last_lt]
    if cut.count("<pre>") > cut.count("</pre>"):
        cut += "</pre>"
    if cut.count("<blockquote>") > cut.count("</blockquote>"):
        cut += "</blockquote>"
    if len(cut) >= limit:
        cut = cut[: limit - 1]
    return cut.rstrip() + "…"


def _normalize_newlines(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


class _HtmlToMaxMarkdown(HTMLParser):
    """HTML из contentEditable → Markdown для MAX (format=markdown)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._out: list[str] = []
        self._list_depth = 0
        self._link_href = ""

    def _append(self, chunk: str) -> None:
        if chunk:
            self._out.append(chunk)

    def _tail(self) -> str:
        return "".join(self._out[-3:])

    def _append_soft_break(self) -> None:
        if self._tail().endswith(_MD_SOFT_BREAK) or self._tail().endswith("\n\n"):
            return
        self._append(_MD_SOFT_BREAK)

    def _append_paragraph_break(self) -> None:
        if not self._out:
            return
        if self._tail().endswith("\n\n"):
            return
        if self._tail().endswith(_MD_SOFT_BREAK):
            self._append("\n")
            return
        self._append("\n\n")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag == "br":
            self._append_soft_break()
            return
        if tag in _LIST_TAGS:
            self._list_depth += 1
            return
        if tag == "li":
            self._append_paragraph_break()
            self._append("- ")
            return
        if tag in _BLOCK_TAGS:
            self._append_paragraph_break()
            if tag.startswith("h") and len(tag) == 2 and tag[1].isdigit():
                level = int(tag[1])
                self._append("#" * min(level, 3) + " ")
            return
        if tag in _STRIP_TAGS:
            return
        if tag == "a":
            href = next((v for k, v in attrs if k.lower() == "href" and v), "")
            if href:
                self._link_href = href
                self._append("[")
            return
        if tag in _INLINE_MD:
            self._append(_INLINE_MD[tag][0])

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _LIST_TAGS:
            self._list_depth = max(0, self._list_depth - 1)
            self._append_paragraph_break()
            return
        if tag == "li":
            self._append_soft_break()
            return
        if tag in _BLOCK_TAGS:
            self._append_paragraph_break()
            return
        if tag in _STRIP_TAGS:
            return
        if tag == "a":
            if self._link_href:
                self._append(f"]({self._link_href})")
            self._link_href = ""
            return
        if tag in _INLINE_MD:
            self._append(_INLINE_MD[tag][1])

    def handle_data(self, data: str) -> None:
        if data:
            self._append(unescape(data).replace("\u00a0", " "))

    def get_result(self) -> str:
        return _normalize_newlines("".join(self._out))


class _HtmlToMaxHtml(HTMLParser):
    """HTML из редактора → HTML для MAX (format=html), переносы через <br/>."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._out: list[str] = []

    def _append(self, chunk: str) -> None:
        if chunk:
            self._out.append(chunk)

    def _append_break(self, *, paragraph: bool = False) -> None:
        if not self._out:
            return
        tail = "".join(self._out[-2:])
        if paragraph:
            if tail.endswith("<br/><br/>") or tail.endswith("<br/>"):
                if not tail.endswith("<br/><br/>"):
                    self._append("<br/>")
                return
            self._append("<br/><br/>")
            return
        if tail.endswith("<br/>"):
            return
        self._append("<br/>")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag == "br":
            self._append_break()
            return
        if tag in _BLOCK_TAGS or tag == "li":
            self._append_break(paragraph=True)
            return
        if tag in _STRIP_TAGS:
            return
        if tag == "u":
            self._append("<ins>")
            return
        if tag == "a":
            href = next((v for k, v in attrs if k.lower() == "href" and v), "")
            if href:
                self._append(f'<a href="{escape(href, quote=True)}">')
            return
        if tag in {"b", "strong", "i", "em", "del", "s", "ins", "code", "pre"}:
            self._append(f"<{tag}>")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _BLOCK_TAGS or tag == "li":
            self._append_break(paragraph=True)
            return
        if tag in _STRIP_TAGS:
            return
        if tag == "a":
            self._append("</a>")
            return
        if tag == "u":
            self._append("</ins>")
            return
        if tag in {"b", "strong", "i", "em", "del", "s", "ins", "code", "pre"}:
            self._append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if data:
            self._append(escape(unescape(data)).replace("\u00a0", " "))

    def get_result(self) -> str:
        result = "".join(self._out)
        result = re.sub(r"(?:<br/>){3,}", "<br/><br/>", result)
        return result.strip()


def _html_to_max_markdown(html: str) -> str:
    parser = _HtmlToMaxMarkdown()
    parser.feed(html)
    parser.close()
    return parser.get_result()


def _html_to_max_html(html: str) -> str:
    parser = _HtmlToMaxHtml()
    parser.feed(html)
    parser.close()
    return parser.get_result()

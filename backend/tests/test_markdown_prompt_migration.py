import importlib.util
from pathlib import Path

_VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def _load(filename: str):
    path = _VERSIONS / filename
    spec = importlib.util.spec_from_file_location(filename, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _apply(module, text: str) -> str:
    updated = text
    for old, new in module._REPLACEMENTS:
        updated = updated.replace(old, new)
    return updated


def test_markdown_migration_keeps_claude_prompt_intact():
    migration = _load("043_markdown_answer_prompt.py")
    source = (
        "- Текст по-русски: абзацы, списки 1. 2. 3. "
        "Заголовок раздела пиши отдельной строкой: **Название**."
    )
    assert _apply(migration, source) == (
        "- Текст по-русски в markdown: абзацы, списки, заголовок раздела как ## Название."
    )


def test_markdown_migration_updates_alice_and_short_heading():
    migration = _load("043_markdown_answer_prompt.py")
    alice = "Пиши по-русски, обычным текстом. Заголовок раздела пиши отдельной строкой: **Название**."
    short = "Заголовок раздела пиши отдельной строкой: **Название**."
    assert _apply(migration, alice) == "Отвечай в markdown. Заголовок раздела пиши как ## Название."
    assert _apply(migration, short) == "Отвечай в markdown. Заголовок раздела пиши как ## Название."


def test_repair_migration_restores_corrupted_claude_prompt():
    migration = _load("044_repair_claude_markdown_prompt.py")
    corrupted = (
        "- Текст по-русски: абзацы, списки 1. 2. 3. "
        "Отвечай в markdown. Заголовок раздела пиши как ## Название."
    )
    assert _apply(migration, corrupted) == (
        "- Текст по-русски в markdown: абзацы, списки, заголовок раздела как ## Название."
    )

"""Скрытие шаблона агента из каталога."""

from app.services.agent.template_visibility import is_template_visible_for_user


def test_hidden_template_is_invisible_for_everyone():
    visibility = {"poster": {"mode": "hidden", "user_ids": []}}
    assert is_template_visible_for_user(visibility, "poster", "user-1") is False


def test_all_mode_stays_visible():
    visibility = {"poster": {"mode": "all", "user_ids": []}}
    assert is_template_visible_for_user(visibility, "poster", "user-1") is True

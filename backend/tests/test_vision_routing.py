"""Маршрутизация vision: решение о поиске принимает роутер, не список слов."""

from app.services.vision_routing import is_image_display_request


def test_image_display_request_without_attachment():
    assert is_image_display_request("Покажи фото собаки колли")
    assert is_image_display_request("покажите картинку заката")
    assert not is_image_display_request("Что на фото?")
    assert not is_image_display_request("")

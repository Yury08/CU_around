"""Validation shared by event management and student search."""

import re
from typing import Annotated
from urllib.parse import unquote

from pydantic import AfterValidator, Field, HttpUrl, TypeAdapter

_http = TypeAdapter(HttpUrl)
_contact = re.compile(
    r"@|(?:https?://|www\.|\b(?:t\.me|telegram\.me|telegram\.dog|wa\.me|whatsapp\.com)\b)|(?:\+?\d[ ().-]*){10}",
    re.IGNORECASE,
)


def public_text(value: str) -> str:
    if _contact.search(value) or "\x00" in value:
        raise ValueError("Уберите контакты из открытого текста.")
    return value


def https(value: str) -> str:
    url = _http.validate_python(value)
    host = (url.host or "").rstrip(".")
    blocked = ("t.me", "telegram.me", "telegram.dog", "wa.me", "whatsapp.com")
    if (
        not value.lower().startswith("https://")
        or url.scheme != "https"
        or url.username
        or url.password
        or "@" in unquote(value)
        or any(host == d or host.endswith("." + d) for d in blocked)
        or "\\" in value
    ):
        raise ValueError("Нужна ссылка HTTPS без контактных данных.")
    return value


def unique(values: list[str]) -> list[str]:
    if len(set(map(str.casefold, values))) != len(values):
        raise ValueError("Повторяющиеся значения.")
    return values


Link = Annotated[str, Field(max_length=500), AfterValidator(https)]
Tag = Annotated[str, Field(min_length=1, max_length=48), AfterValidator(public_text)]
Tags = Annotated[list[Tag], Field(max_length=12), AfterValidator(unique)]

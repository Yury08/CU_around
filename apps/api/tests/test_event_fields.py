import pytest
from pydantic import ValidationError

from app.discovery import SearchProfile


@pytest.mark.parametrize(
    "value",
    [
        "https:example.test",
        "https://t.me./example",
        "https://example.t.me",
        "https://wa.me/00000000000",
        "https://example.test/%40name",
        "https://user:pass@example.test",
        "javascript:alert(1)",
    ],
)
def test_contact_links(value: str) -> None:
    with pytest.raises(ValidationError):
        SearchProfile(status="draft", portfolio=value)


@pytest.mark.parametrize("contact", ["example.t.me", "wa.me/test", "telegram.dog/test"])
def test_contacts_in_text(contact: str) -> None:
    with pytest.raises(ValidationError):
        SearchProfile(status="draft", description=contact)

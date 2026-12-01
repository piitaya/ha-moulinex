"""Tests for the Moulinex translations."""

import json
from pathlib import Path
from typing import Any

import pytest

from custom_components.moulinex.const import DOMAIN

TRANSLATIONS = (
    Path(__file__).parent.parent / "custom_components" / DOMAIN / "translations"
)


def load_keys(language: str) -> set[str]:
    """Return the path of every string of a translation file."""

    def flatten(strings: dict[str, Any], prefix: str) -> set[str]:
        return {
            path
            for key, value in strings.items()
            for path in (
                flatten(value, f"{prefix}{key}.")
                if isinstance(value, dict)
                else {f"{prefix}{key}"}
            )
        }

    return flatten(json.loads((TRANSLATIONS / f"{language}.json").read_text()), "")


@pytest.mark.parametrize("language", ["fr"])
def test_translation_is_complete(language: str) -> None:
    """Every English string is translated, with nothing left over."""
    assert load_keys(language) == load_keys("en")

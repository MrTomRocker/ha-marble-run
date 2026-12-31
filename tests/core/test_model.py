"""Tests for the data model."""

import json

from custom_components.marble_run.core.model import ConnectSettings
from custom_components.marble_run.core.protocol import Color


def test_round_trip() -> None:
    """Settings survive storage."""
    settings = ConnectSettings(False, {Color.BLUE, Color.RED}, {Color.GREEN})
    data = json.loads(json.dumps(settings.as_dict()))
    assert data == {
        "connection_enabled": False,
        "bridge_colors": ["red", "blue"],
        "unlock_colors": ["green"],
    }
    assert ConnectSettings.from_dict(data) == settings


def test_partial_data() -> None:
    """Missing keys get their default, unknown ones are ignored."""
    settings = ConnectSettings.from_dict(
        {"bridge_colors": ["red", "pink"], "from_the_future": 1}
    )
    assert settings == ConnectSettings(True, {Color.RED}, set())

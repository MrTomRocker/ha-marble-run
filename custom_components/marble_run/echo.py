"""Lets an Echo play the sounds, although it does not take files.

An Echo plays songs of a service, and it says what it is told to. What it says may be a
sound, but Amazon fetches that by itself: from an address on the internet, and only in a
format of its own. That is why the repository has all sounds a second time, and why they
come from there through jsDelivr. Nobody has to open Home Assistant to the internet.
"""

from typing import Final

from homeassistant.components.media_player import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.components.notify import DOMAIN as NOTIFY_DOMAIN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

ALEXA_DOMAIN: Final = "alexa_devices"

# A fixed commit, so the sounds stay what they are, whatever happens in the repository.
# Whoever changes a sound commits it first and then enters that commit here.
SOUNDS_COMMIT: Final = "31a9413006e1a6d5979b7c1de4f8a5d5f812d6b0"
SOUNDS_URL: Final = (
    f"https://cdn.jsdelivr.net/gh/MrTomRocker/ha-marble-run@{SOUNDS_COMMIT}/echo-sounds"
)


@callback
def async_is_echo(hass: HomeAssistant, entity_id: str) -> bool:
    """Return whether this is the media player of an Echo."""
    entity = er.async_get(hass).async_get(entity_id)
    return entity is not None and _is_player(entity)


@callback
def async_voice(hass: HomeAssistant, entity_id: str) -> str | None:
    """Return the entity that lets this Echo speak. A group of them has none."""
    registry = er.async_get(hass)
    player = registry.async_get(entity_id)
    if player is None or not _is_player(player) or player.device_id is None:
        return None
    return next(
        (
            entity.entity_id
            for entity in er.async_entries_for_device(registry, player.device_id)
            if entity.domain == NOTIFY_DOMAIN
            and entity.platform == ALEXA_DOMAIN
            # The other one announces: with a chime first, and on the screen.
            and entity.translation_key == "speak"
        ),
        None,
    )


def spoken(sound: str) -> str:
    """Return what an Echo has to say for a sound. There are no words in it."""
    return f'<audio src="{SOUNDS_URL}/{sound}.mp3"/>'


def _is_player(entity: er.RegistryEntry) -> bool:
    return entity.domain == MEDIA_PLAYER_DOMAIN and entity.platform == ALEXA_DOMAIN

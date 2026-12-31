"""Constants for the Marble Run integration."""

from homeassistant.const import Platform

DOMAIN = "marble_run"

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.EVENT,
    Platform.SENSOR,
    Platform.SWITCH,
]

# The name every Connect advertises, see also the matcher in manifest.json.
LOCAL_NAME = "GravitraxConnect"
MANUFACTURER = "Ravensburger"
MODEL = "GraviTrax POWER Connect"

# Sent whenever a program was started, stopped or changed, or has measured a time,
# whichever Connect it is for.
SIGNAL_PROGRAMS_CHANGED = f"{DOMAIN}_programs_changed"

CONF_REFRESH_INTERVAL = "refresh_interval"
CONF_RESENDS = "resends"
CONF_THINGS = "things"
CONF_ALL_THINGS = "all_things"
CONF_AREAS = "areas"
CONF_SHOW_PAGE = "show_page"

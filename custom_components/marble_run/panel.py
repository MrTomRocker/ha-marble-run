"""Adds the programming page to the sidebar."""

from collections.abc import Callable
from functools import partial
from hashlib import sha256
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import CoreState, HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util.hass_dict import HassKey

from .const import CONF_SHOW_PAGE, DOMAIN, SIGNAL_PROGRAMS_CHANGED

PANEL_URL = "marble-run"
ELEMENT = "marble-run-panel"
STATIC_URL = f"/{DOMAIN}_static"
FOLDER = Path(__file__).parent / "frontend"
SCRIPT = "panel.js"
ICONS = "icons.js"
SOUNDS = "sounds"

# For whether a program runs. The first ones are drawn in the file with the icons.
OWN_ICONS = {False: f"{DOMAIN}:idle", True: f"{DOMAIN}:running"}
COMMON_ICONS = {False: "mdi:stop-circle-outline", True: "mdi:play-circle-outline"}

_VERSION: HassKey[str] = HassKey(f"{DOMAIN}_panel_version")
_ICONS: HassKey[dict[bool, str]] = HassKey(f"{DOMAIN}_panel_icons")
_STOP_FOLLOWING: HassKey[Callable[[], None]] = HassKey(f"{DOMAIN}_panel_stop")


async def async_setup_panel(hass: HomeAssistant) -> None:
    """Serve the files of the page."""
    # Part of the address, so browsers load a new version at once.
    hass.data[_VERSION] = await hass.async_add_executor_job(_version)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(FOLDER))]
    )


def _url(hass: HomeAssistant, file: str) -> str:
    return f"{STATIC_URL}/{file}?v={hass.data[_VERSION]}"


def _version() -> str:
    files = sorted(path for path in FOLDER.rglob("*") if path.is_file())
    return sha256(b"".join(path.read_bytes() for path in files)).hexdigest()[:8]


@callback
def async_sound_path(hass: HomeAssistant, sound: str) -> str:
    """Return where a sound is, without the address of Home Assistant.

    Home Assistant does not sign an address that has a query. That keeps it short,
    which some players need. The files are open to everybody anyway.
    """
    return _url(hass, f"{SOUNDS}/{sound}.mp3")


@callback
def async_is_on_page(entry: ConfigEntry) -> bool:
    """Return whether the page shows a Connect."""
    shown: bool = entry.options.get(CONF_SHOW_PAGE, True)
    return shown


async def async_update_panel(hass: HomeAssistant) -> None:
    """Show the page as long as there is a Connect for it."""
    if "frontend" not in hass.config.components:
        return
    key = f"component.{DOMAIN}.config_panel.title"
    texts = await async_get_translations(
        hass, hass.config.language, "config_panel", [DOMAIN]
    )
    # Not before the texts are there: another Connect or a changed option may be faster.
    # One that is only being reloaded still counts: browsers that load Home Assistant
    # meanwhile need the icons too.
    in_use = bool(
        hass.config_entries.async_entries(
            DOMAIN, include_ignore=False, include_disabled=False
        )
    )
    if in_use and _ICONS not in hass.data:
        _async_add_icons(hass)
    wanted = any(
        async_is_on_page(entry)
        for entry in hass.config_entries.async_entries(DOMAIN)
        # A Connect that is being set up asks for the page before it counts as loaded.
        if entry.state in (ConfigEntryState.LOADED, ConfigEntryState.SETUP_IN_PROGRESS)
    )
    if not wanted:
        _async_hide(hass)
    elif frontend.async_panel_exists(hass, PANEL_URL):
        _async_update_icon(hass)
    else:
        await _async_show(hass, texts[key])
    if not in_use and hass.data.pop(_ICONS, None):
        frontend.remove_extra_js_url(hass, _url(hass, ICONS))


@callback
def _async_add_icons(hass: HomeAssistant) -> None:
    # Browsers get the file with the icons only when they load Home Assistant. If the
    # first Connect is new, those that are open would show nothing until then.
    new = hass.state is CoreState.running
    hass.data[_ICONS] = COMMON_ICONS if new else OWN_ICONS
    frontend.add_extra_js_url(hass, _url(hass, ICONS))


async def _async_show(hass: HomeAssistant, title: str) -> None:
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name=ELEMENT,
        sidebar_title=title,
        sidebar_icon=hass.data[_ICONS][False],
        module_url=_url(hass, SCRIPT),
    )
    hass.data[_STOP_FOLLOWING] = async_dispatcher_connect(
        hass, SIGNAL_PROGRAMS_CHANGED, partial(_async_update_icon, hass)
    )
    # A program may have been started while the page was hidden.
    _async_update_icon(hass)


@callback
def _async_update_icon(hass: HomeAssistant) -> None:
    """Show in the sidebar whether a program runs, on any Connect of the page."""
    running = any(
        entry.runtime_data.programs.running
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        if async_is_on_page(entry)
    )
    icon = hass.data[_ICONS][running]
    shown = hass.data[frontend.DATA_PANELS][PANEL_URL]
    # Every open browser asks for all pages again, so only when it is another one.
    if icon == shown.sidebar_icon:
        return
    frontend.async_register_built_in_panel(
        hass,
        shown.component_name,
        shown.sidebar_title,
        icon,
        frontend_url_path=PANEL_URL,
        config=shown.config,
        update=True,
    )


@callback
def _async_hide(hass: HomeAssistant) -> None:
    if stop_following := hass.data.pop(_STOP_FOLLOWING, None):
        stop_following()
    frontend.async_remove_panel(hass, PANEL_URL, warn_if_unknown=False)

"""What the programming page can ask for."""

from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Any

from homeassistant.auth.models import User
from homeassistant.components import websocket_api
from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_connect
import probatio

from .connection import GravitraxConfigEntry
from .const import DOMAIN, SIGNAL_PROGRAMS_CHANGED
from .panel import async_is_on_page
from .programs import ProgramManager
from .services import async_may_control, async_may_read

type _Handler = Callable[
    [ProgramManager, websocket_api.ActiveConnection, dict[str, Any]], Awaitable[Any]
]


@callback
def async_setup_websocket(hass: HomeAssistant) -> None:
    """Register the commands."""
    for command in (
        _connects,
        _subscribe,
        _save,
        _delete,
        _clear_times,
        _start,
        _tap,
        _stop,
    ):
        websocket_api.async_register_command(hass, command)


def _loaded(hass: HomeAssistant) -> list[GravitraxConfigEntry]:
    return hass.config_entries.async_loaded_entries(DOMAIN)


def _find(hass: HomeAssistant, entry_id: str) -> GravitraxConfigEntry | None:
    """Return a loaded entry of this integration, never one of another."""
    return next((e for e in _loaded(hass) if e.entry_id == entry_id), None)


@callback
def _send_not_loaded(
    connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    connection.send_error(
        msg["id"],
        websocket_api.ERR_NOT_FOUND,
        "This Connect is not loaded",
        translation_domain=DOMAIN,
        translation_key="not_loaded",
    )


def _command(handler: _Handler) -> websocket_api.const.AsyncWebSocketCommandHandler:
    """Find the programs a command is about, and answer with what it returns."""

    @wraps(handler)
    async def _handle(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        if (entry := _find(hass, msg["entry_id"])) is None:
            _send_not_loaded(connection, msg)
            return
        if not async_may_control(hass, connection.user, entry):
            raise Unauthorized
        connection.send_result(
            msg["id"], await handler(entry.runtime_data.programs, connection, msg)
        )

    return _handle


def _overview(hass: HomeAssistant, user: User) -> list[dict[str, Any]]:
    """Return the Connects the user may see on the page, and what each of them does.

    A hidden one still takes commands: An open page saves the last changes when its
    Connect disappears.
    """
    devices = dr.async_get(hass)
    connects: list[dict[str, Any]] = []
    for entry in filter(async_is_on_page, _loaded(hass)):
        if not async_may_read(hass, user, entry):
            continue
        connection = entry.runtime_data
        running = connection.programs.running
        connects.extend(
            {
                "entry_id": entry.entry_id,
                "device_id": device.id,
                "name": device.name_by_user or device.name,
                "connected": connection.device.state.connected,
                "enabled": connection.device.settings.connection_enabled,
                "running": running.name if running else None,
            }
            for device in dr.async_entries_for_config_entry(devices, entry.entry_id)
        )
    return connects


@websocket_api.websocket_command({"type": f"{DOMAIN}/connects/subscribe"})
@callback
def _connects(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Report the Connects, and again whenever one of them changed."""
    reported: list[dict[str, Any]] | None = None

    @callback
    def _report(*_: Any) -> None:
        nonlocal reported
        if (connects := _overview(hass, connection.user)) != reported:
            reported = connects
            connection.send_message(
                websocket_api.event_message(msg["id"], {"connects": connects})
            )

    unsubscribe = [
        async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, _report),
        async_dispatcher_connect(hass, SIGNAL_PROGRAMS_CHANGED, _report),
        hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, _report),
    ]

    @callback
    def _unsubscribe() -> None:
        for stop in unsubscribe:
            stop()

    connection.subscriptions[msg["id"]] = _unsubscribe
    connection.send_result(msg["id"])
    _report()


@websocket_api.websocket_command(
    {"type": f"{DOMAIN}/programs/subscribe", probatio.Required("entry_id"): str}
)
@callback
def _subscribe(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Report the programs and what is going on."""
    if (entry := _find(hass, msg["entry_id"])) is None:
        _send_not_loaded(connection, msg)
        return
    if not async_may_read(hass, connection.user, entry):
        raise Unauthorized

    @callback
    def _forward(event: dict[str, Any]) -> None:
        connection.send_message(websocket_api.event_message(msg["id"], event))

    connection.send_result(msg["id"])
    connection.subscriptions[msg["id"]] = entry.runtime_data.programs.async_subscribe(
        _forward
    )


@websocket_api.websocket_command(
    {
        "type": f"{DOMAIN}/programs/save",
        probatio.Required("entry_id"): str,
        probatio.Required("program"): dict,
    }
)
@websocket_api.async_response
@_command
async def _save(
    programs: ProgramManager,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> dict[str, Any]:
    """Save a program and return it with its ID."""
    return (await programs.async_save(msg["program"])).as_dict()


@websocket_api.websocket_command(
    {
        "type": f"{DOMAIN}/programs/delete",
        probatio.Required("entry_id"): str,
        probatio.Required("program_id"): str,
    }
)
@websocket_api.async_response
@_command
async def _delete(
    programs: ProgramManager,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Delete a program."""
    await programs.async_delete(msg["program_id"])


@websocket_api.websocket_command(
    {
        "type": f"{DOMAIN}/programs/clear_times",
        probatio.Required("entry_id"): str,
        probatio.Required("program_id"): str,
        probatio.Required("stopwatch"): dict,
    }
)
@websocket_api.async_response
@_command
async def _clear_times(
    programs: ProgramManager,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Forget what a stopwatch has measured."""
    await programs.async_clear_times(msg["program_id"], msg["stopwatch"])


@websocket_api.websocket_command(
    {
        "type": f"{DOMAIN}/programs/start",
        probatio.Required("entry_id"): str,
        probatio.Required("program_id"): str,
    }
)
@websocket_api.async_response
@_command
async def _start(
    programs: ProgramManager,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Start a program."""
    await programs.async_start(msg["program_id"], connection.context(msg))


@websocket_api.websocket_command(
    {
        "type": f"{DOMAIN}/programs/tap",
        probatio.Required("entry_id"): str,
        probatio.Required("program_id"): str,
        # Counted from 0.
        probatio.Required("row"): int,
    }
)
@websocket_api.async_response
@_command
async def _tap(
    programs: ProgramManager,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Run one row now."""
    await programs.async_tap(msg["program_id"], msg["row"], connection.context(msg))


@websocket_api.websocket_command(
    {"type": f"{DOMAIN}/programs/stop", probatio.Required("entry_id"): str}
)
@websocket_api.async_response
@_command
async def _stop(
    programs: ProgramManager,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Stop the running program."""
    await programs.async_stop()

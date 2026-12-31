"""The actions: send a signal, start and stop a program."""

from enum import StrEnum

from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.const import CommonServiceArgument
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import Unauthorized, UnknownUser
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.service import async_get_device_and_config_entry
import probatio

from .connection import ConnectConnection, GravitraxConfigEntry
from .const import DOMAIN
from .core.protocol import Color, Target


class GravitraxService(StrEnum):
    """Actions of this integration, see services.yaml."""

    SEND_SIGNAL = "send_signal"
    START_PROGRAM = "start_program"
    STOP_PROGRAM = "stop_program"


class GravitraxServiceArgument(StrEnum):
    """Fields of the actions."""

    TARGET = "target"
    COLOR = "color"
    COUNT = "count"
    INTERVAL = "interval"
    RESENDS = "resends"
    PROGRAM = "program"


TARGETS = {target.key: target for target in Target}
COLORS = {color.key: color for color in Color}

SEND_SIGNAL_SCHEMA = probatio.Schema(
    {
        probatio.Required(CommonServiceArgument.DEVICE_ID): cv.string,
        probatio.Required(GravitraxServiceArgument.TARGET): probatio.In(TARGETS),
        probatio.Required(GravitraxServiceArgument.COLOR): probatio.In(COLORS),
        probatio.Optional(GravitraxServiceArgument.COUNT, default=1): probatio.All(
            probatio.Coerce(int), probatio.Range(min=1, max=100)
        ),
        probatio.Optional(GravitraxServiceArgument.INTERVAL, default=1): probatio.All(
            probatio.Coerce(float), probatio.Range(min=0, max=60)
        ),
        # Without it, the option of the Connect applies.
        probatio.Optional(GravitraxServiceArgument.RESENDS): probatio.All(
            probatio.Coerce(int), probatio.Range(min=1, max=10)
        ),
    }
)

STOP_PROGRAM_SCHEMA = probatio.Schema(
    {probatio.Required(CommonServiceArgument.DEVICE_ID): cv.string}
)

START_PROGRAM_SCHEMA = STOP_PROGRAM_SCHEMA.extend(
    {probatio.Required(GravitraxServiceArgument.PROGRAM): cv.string}
)


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    for service, handler, schema in (
        (GravitraxService.SEND_SIGNAL, _async_send_signal, SEND_SIGNAL_SCHEMA),
        (GravitraxService.START_PROGRAM, _async_start_program, START_PROGRAM_SCHEMA),
        (GravitraxService.STOP_PROGRAM, _async_stop_program, STOP_PROGRAM_SCHEMA),
    ):
        hass.services.async_register(DOMAIN, service, handler, schema=schema)


@callback
def async_may_control(
    hass: HomeAssistant, user: User, entry: GravitraxConfigEntry
) -> bool:
    """Return whether the user may operate the Connect.

    Not only administrators: the page is for children, who have accounts without
    further rights. A program does nothing they could not do with the buttons.
    """
    return _may(hass, user, entry, POLICY_CONTROL)


@callback
def async_may_read(
    hass: HomeAssistant, user: User, entry: GravitraxConfigEntry
) -> bool:
    """Return whether the user may see what the Connect does."""
    return _may(hass, user, entry, POLICY_READ)


def _may(
    hass: HomeAssistant, user: User, entry: GravitraxConfigEntry, policy: str
) -> bool:
    return all(
        user.permissions.check_entity(entity.entity_id, policy)
        for entity in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
    )


async def _async_connection(call: ServiceCall) -> ConnectConnection:
    """Return the Connect the action is about, if the user may operate it.

    Home Assistant checks that itself only for actions that are meant for entities. An
    automation acts for nobody and may do everything.
    """
    entry: GravitraxConfigEntry
    _, entry = async_get_device_and_config_entry(
        call.hass, DOMAIN, call.data[CommonServiceArgument.DEVICE_ID]
    )
    if call.context.user_id:
        user = await call.hass.auth.async_get_user(call.context.user_id)
        if user is None:
            raise UnknownUser(context=call.context)
        if not async_may_control(call.hass, user, entry):
            raise Unauthorized(context=call.context, config_entry_id=entry.entry_id)
    return entry.runtime_data


async def _async_send_signal(call: ServiceCall) -> None:
    """Send a signal or a series. Returns once everything was sent."""
    connection = await _async_connection(call)
    await connection.async_send(
        TARGETS[call.data[GravitraxServiceArgument.TARGET]],
        COLORS[call.data[GravitraxServiceArgument.COLOR]],
        count=call.data[GravitraxServiceArgument.COUNT],
        interval=call.data[GravitraxServiceArgument.INTERVAL],
        resends=call.data.get(GravitraxServiceArgument.RESENDS),
    )


async def _async_start_program(call: ServiceCall) -> None:
    """Start a program. Returns at once, a program may never end by itself."""
    programs = (await _async_connection(call)).programs
    await programs.async_start(
        programs.find(call.data[GravitraxServiceArgument.PROGRAM]), call.context
    )


async def _async_stop_program(call: ServiceCall) -> None:
    """Stop whatever runs. Returns once the elements are unlocked."""
    await (await _async_connection(call)).programs.async_stop()

"""Tests for the action that sends signals."""

import asyncio
import itertools
from typing import Any

from homeassistant.auth.const import GROUP_ID_READ_ONLY, GROUP_ID_USER
from homeassistant.const import ATTR_DEVICE_ID
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
    UnknownUser,
)
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
import probatio
import pytest
from pytest_homeassistant.common import MockConfigEntry, MockUser

from custom_components.marble_run.const import CONF_RESENDS, DOMAIN

from .conftest import TITLE, FakeConnect, settle, wait_for

STARTER, RED = 1, 1


def device_id(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    """Return the ID of the Connect."""
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return device.id


async def send(
    hass: HomeAssistant, device: str, context: Context | None = None, **data: Any
) -> None:
    """Call the action."""
    await hass.services.async_call(
        DOMAIN,
        "send_signal",
        {ATTR_DEVICE_ID: device, "target": "starter", "color": "red"} | data,
        blocking=True,
        context=context,
    )


async def test_one_signal(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """Without further fields, the options of the Connect apply."""
    hass.config_entries.async_update_entry(loaded, options={CONF_RESENDS: 2})
    await hass.async_block_till_done()
    await send(hass, device_id(hass, loaded))
    assert connect.link.sent == [(STARTER, RED)] * 2


async def test_series(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """A series keeps the interval, and the action ends with it."""
    times: list[float] = []
    connect.link.on_write = lambda _: times.append(asyncio.get_running_loop().time())
    await send(
        hass,
        device_id(hass, loaded),
        target="lever",
        color="blue",
        count=3,
        interval=0.05,
        resends=1,
    )
    assert connect.link.sent == [(6, 3)] * 3
    assert len({data[4] for data in connect.link.written}) == 3
    assert all(later - earlier >= 0.045 for earlier, later in itertools.pairwise(times))


async def test_connection_lost_during_a_series(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """The rest of the series is not dropped silently."""
    connect.on = False
    task = hass.async_create_task(
        send(hass, device_id(hass, loaded), count=5, interval=0.05)
    )
    await wait_for(lambda: connect.link.written)
    connect.link.drop()
    with pytest.raises(HomeAssistantError, match="is not connected"):
        await task


@pytest.mark.parametrize(
    "data",
    [
        {"target": "finish"},
        {"target": "bridge"},
        {"color": "yellow"},
        {"count": 0},
        {"count": 101},
        {"interval": -1},
        {"interval": 61},
        {"resends": 0},
        {"resends": 11},
        {"unknown": 1},
    ],
)
async def test_invalid_data(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    data: dict[str, Any],
) -> None:
    """Nothing is sent when a field makes no sense."""
    with pytest.raises(probatio.Invalid):
        await send(hass, device_id(hass, loaded), **data)
    assert not connect.link.written


@pytest.mark.parametrize("field", [ATTR_DEVICE_ID, "target", "color"])
async def test_required_fields(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry, field: str
) -> None:
    """There is no default for what decides who reacts."""
    data = {
        ATTR_DEVICE_ID: device_id(hass, loaded),
        "target": "all",
        "color": "red",
    }
    del data[field]
    with pytest.raises(probatio.Invalid):
        await hass.services.async_call(DOMAIN, "send_signal", data, blocking=True)
    assert not connect.link.written


async def test_wrong_device(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """Other devices are refused with a reason."""
    with pytest.raises(ServiceValidationError) as error:
        await send(hass, "unknown")
    assert error.value.translation_key == "service_device_not_found"

    other = MockConfigEntry(domain="other")
    other.add_to_hass(hass)
    foreign = dr.async_get(hass).async_get_or_create(
        config_entry_id=other.entry_id, identifiers={("other", "1")}
    )
    with pytest.raises(ServiceValidationError) as error:
        await send(hass, foreign.id)
    assert error.value.translation_key == "service_device_wrong_domain"


async def test_not_connected(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """The user learns why nothing happens."""
    connect.on = False
    connect.link.drop()
    await settle(hass)
    with pytest.raises(HomeAssistantError) as error:
        await send(hass, device_id(hass, loaded))
    assert str(error.value) == f"{TITLE} is not connected"


async def test_write_fails(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """A failed write reaches the user."""
    connect.link.fail_write = True
    with pytest.raises(HomeAssistantError) as error:
        await send(hass, device_id(hass, loaded))
    assert str(error.value) == f"The signal could not be sent through {TITLE}"


async def test_not_loaded(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """The action outlives the entry, so automations stay valid."""
    await hass.config_entries.async_unload(loaded.entry_id)
    with pytest.raises(ServiceValidationError) as error:
        await send(hass, device_id(hass, loaded))
    assert error.value.translation_key == "service_config_entry_not_loaded"


async def test_rights(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    hass_admin_user: MockUser,
) -> None:
    """Who may not press the buttons cannot get around that with an action."""
    device = device_id(hass, loaded)
    context = Context(user_id=hass_admin_user.id)
    hass_admin_user.groups = [await hass.auth.async_get_group(GROUP_ID_USER)]
    await send(hass, device, context, resends=1)
    assert connect.link.sent == [(STARTER, RED)]

    hass_admin_user.groups = [await hass.auth.async_get_group(GROUP_ID_READ_ONLY)]
    with pytest.raises(Unauthorized):
        await send(hass, device, context)
    for action, data in (
        ("start_program", {"program": "Any"}),
        ("stop_program", {}),
    ):
        with pytest.raises(Unauthorized):
            await hass.services.async_call(
                DOMAIN,
                action,
                {ATTR_DEVICE_ID: device, **data},
                blocking=True,
                context=context,
            )
    with pytest.raises(UnknownUser):
        await send(hass, device, Context(user_id="somebody"))
    assert connect.link.sent == [(STARTER, RED)]


async def test_registered_without_entry(hass: HomeAssistant) -> None:
    """The actions exist before a Connect was set up."""
    assert await async_setup_component(hass, DOMAIN, {})
    assert hass.services.async_services_for_domain(DOMAIN).keys() == {
        "send_signal",
        "start_program",
        "stop_program",
    }

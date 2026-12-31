"""Tests for setting up a Connect and changing its options."""

from unittest.mock import patch

from homeassistant.config_entries import SOURCE_BLUETOOTH, SOURCE_USER
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.marble_run.const import DOMAIN

from .conftest import ADDRESS, OTHER_ADDRESS, TITLE, FakeConnect, wait_for


async def _discovered(hass: HomeAssistant, connect: FakeConnect) -> str:
    """Let Home Assistant discover the Connect and return the flow."""
    connect.advertise()
    # Loading the integration for the first time takes a moment.
    await wait_for(lambda: hass.config_entries.flow.async_progress_by_handler(DOMAIN))
    (flow,) = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert flow["context"]["source"] == SOURCE_BLUETOOTH
    assert flow["context"]["title_placeholders"] == {"name": TITLE}
    assert flow["step_id"] == "confirm"
    return flow["flow_id"]


async def test_discovered(hass: HomeAssistant, connect: FakeConnect) -> None:
    """The manifest matches the advertisement, the test connects and disconnects."""
    flow_id = await _discovered(hass, connect)
    assert not connect.links

    result = await hass.config_entries.flow.async_configure(flow_id, {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == TITLE
    assert result["data"] == {CONF_ADDRESS: ADDRESS}
    assert result["result"].unique_id == ADDRESS
    assert not connect.links[0].connected
    assert not connect.links[0].written
    await wait_for(lambda: len(connect.links) == 2 and connect.connected)


@pytest.mark.parametrize(
    ("error", "expected"),
    [(None, "cannot_connect"), (RuntimeError("bug"), "unknown")],
)
async def test_failed_test(
    hass: HomeAssistant, connect: FakeConnect, error: Exception | None, expected: str
) -> None:
    """A failed test can be repeated in the same form."""
    flow_id = await _discovered(hass, connect)
    connect.on = False
    connect.error = error

    result = await hass.config_entries.flow.async_configure(flow_id, {})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"
    assert result["errors"] == {"base": expected}

    connect.on = True
    connect.error = None
    result = await hass.config_entries.flow.async_configure(flow_id, {})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_test_disconnects_after_failed_read(
    hass: HomeAssistant, connect: FakeConnect
) -> None:
    """The proxy gets its connection back even if the Connect cannot be read."""
    flow_id = await _discovered(hass, connect)

    def _unreadable(link: object) -> None:
        patch.object(link, "read_info", side_effect=TimeoutError).start()

    connect.prepare = _unreadable
    result = await hass.config_entries.flow.async_configure(flow_id, {})
    assert result["errors"] == {"base": "unknown"}
    assert not connect.connected


async def test_by_hand(
    hass: HomeAssistant, connect: FakeConnect, entry: MockConfigEntry
) -> None:
    """Only Connects that are not set up yet are offered."""
    connect.advertise()
    connect.advertise(OTHER_ADDRESS)
    await wait_for(lambda: hass.config_entries.flow.async_progress_by_handler(DOMAIN))

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    with pytest.raises(InvalidData):
        await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: ADDRESS}
        )

    connect.on = False
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ADDRESS: OTHER_ADDRESS}
    )
    assert result["errors"] == {"base": "cannot_connect"}

    connect.on = True
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ADDRESS: OTHER_ADDRESS}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "GraviTrax Connect (0098)"
    assert result["result"].unique_id == OTHER_ADDRESS
    # The flow of the discovery is gone as well.
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)

    # Once it is removed, it is discovered again. Home Assistant itself only does
    # that for entries that came from a discovery.
    assert not result["result"].discovery_keys
    await hass.config_entries.async_remove(result["result"].entry_id)
    await hass.async_block_till_done()
    assert len(hass.config_entries.flow.async_progress_by_handler(DOMAIN)) == 1


async def test_by_hand_out_of_range(hass: HomeAssistant, connect: FakeConnect) -> None:
    """The choice stays when the Connect disappears while the form is open."""
    connect.advertise()
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    module = "custom_components.marble_run"
    with (
        patch(
            f"{module}.connection.bluetooth.async_ble_device_from_address",
            return_value=None,
        ),
        patch(
            f"{module}.config_flow.bluetooth.async_discovered_service_info",
            return_value=[],
        ),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: ADDRESS}
        )
    assert result["errors"] == {"base": "cannot_connect"}
    assert not connect.links

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ADDRESS: ADDRESS}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_none_found(hass: HomeAssistant) -> None:
    """Without a Connect in range there is nothing to choose."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_devices_found"


async def test_already_configured(
    hass: HomeAssistant, connect: FakeConnect, entry: MockConfigEntry
) -> None:
    """A Connect that is set up is not discovered again."""
    connect.advertise()
    await hass.async_block_till_done()
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)


async def test_configured_meanwhile(hass: HomeAssistant, connect: FakeConnect) -> None:
    """A Connect that was set up while the form was open is not added twice."""
    connect.advertise()
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    MockConfigEntry(
        domain=DOMAIN, unique_id=ADDRESS, data={CONF_ADDRESS: ADDRESS}
    ).add_to_hass(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ADDRESS: ADDRESS}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert not connect.links


async def test_options(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """New values apply at once and keep the connection."""
    device = loaded.runtime_data.device
    assert (device.refresh_interval, device.resends) == (2, 3)

    result = await hass.config_entries.options.async_init(loaded.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"refresh_interval": 0.0, "resends": 5.0}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert loaded.options == {
        "refresh_interval": 0,
        "resends": 5,
        "things": [],
        "all_things": False,
        "areas": [],
        "show_page": True,
    }
    assert isinstance(loaded.options["resends"], int)
    assert (device.refresh_interval, device.resends) == (0, 5)
    assert loaded.runtime_data.device is device
    assert len(connect.links) == 1
    assert connect.connected


@pytest.mark.parametrize(
    "values",
    [
        {"refresh_interval": -1, "resends": 3},
        {"refresh_interval": 61, "resends": 3},
        {"refresh_interval": 2, "resends": 0},
        {"refresh_interval": 2, "resends": 11},
    ],
)
async def test_option_limits(
    hass: HomeAssistant, loaded: MockConfigEntry, values: dict[str, int]
) -> None:
    """Values outside of the limits are refused."""
    result = await hass.config_entries.options.async_init(loaded.entry_id)
    with pytest.raises(InvalidData):
        await hass.config_entries.options.async_configure(result["flow_id"], values)

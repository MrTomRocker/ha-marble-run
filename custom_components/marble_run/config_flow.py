"""Config and options flow for the Marble Run integration."""

import logging
from typing import Any, override

from bluetooth_data_tools import human_readable_name
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_ADDRESS, UnitOfTime
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    AreaSelector,
    AreaSelectorConfig,
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)
import probatio

from . import home
from .connection import async_test_connection
from .const import (
    CONF_ALL_THINGS,
    CONF_AREAS,
    CONF_REFRESH_INTERVAL,
    CONF_RESENDS,
    CONF_SHOW_PAGE,
    CONF_THINGS,
    DOMAIN,
    LOCAL_NAME,
)
from .core.device import DEFAULT_REFRESH_INTERVAL, DEFAULT_RESENDS
from .core.link import LinkError

_LOGGER = logging.getLogger(__name__)

OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Required(
            CONF_REFRESH_INTERVAL, default=int(DEFAULT_REFRESH_INTERVAL)
        ): probatio.All(
            NumberSelector(
                NumberSelectorConfig(
                    min=0,
                    max=60,
                    step=1,
                    unit_of_measurement=UnitOfTime.SECONDS,
                    mode=NumberSelectorMode.BOX,
                )
            ),
            probatio.Coerce(int),
        ),
        probatio.Required(CONF_RESENDS, default=DEFAULT_RESENDS): probatio.All(
            NumberSelector(
                NumberSelectorConfig(min=1, max=10, step=1, mode=NumberSelectorMode.BOX)
            ),
            probatio.Coerce(int),
        ),
    }
)


def _title(address: str) -> str:
    """Return a name that tells several Connects apart."""
    return human_readable_name(None, "GraviTrax Connect", address)


class GravitraxConnectConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a Connect."""

    VERSION = 1

    def __init__(self) -> None:
        """Start without a Connect."""
        self._address = ""

    @staticmethod
    @callback
    @override
    def async_get_options_flow(config_entry: ConfigEntry) -> GravitraxOptionsFlow:
        """Return the options flow."""
        return GravitraxOptionsFlow()

    @override
    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a Connect that Home Assistant discovered."""
        self._address = discovery_info.address
        await self.async_set_unique_id(self._address)
        self._abort_if_unique_id_configured()
        self.context["title_placeholders"] = {"name": _title(self._address)}
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm the discovered Connect and test the connection."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if error := await self._async_test():
                errors["base"] = error
            else:
                return self._create()
        return self.async_show_form(
            step_id="confirm",
            description_placeholders={"name": _title(self._address)},
            errors=errors,
        )

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose one of the Connects in range and test the connection."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(self._address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            if error := await self._async_test():
                errors["base"] = error
            else:
                return self._create()
        else:
            # The name may only be part of the answer to an active scan.
            await bluetooth.async_request_active_scan(self.hass)

        configured = self._async_current_ids(include_ignore=False)
        addresses = {
            info.address
            for info in bluetooth.async_discovered_service_info(self.hass)
            if info.name == LOCAL_NAME and info.address not in configured
        }
        if self._address:
            # Keep the choice, even if the Connect went out of range meanwhile.
            addresses.add(self._address)
        if not addresses:
            return self.async_abort(reason="no_devices_found")

        schema = probatio.Schema(
            {
                probatio.Required(CONF_ADDRESS): probatio.In(
                    {address: _title(address) for address in sorted(addresses)}
                )
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    async def _async_test(self) -> str | None:
        """Try to connect. Return the key of the error, if there is one."""
        try:
            await async_test_connection(self.hass, self._address, _title(self._address))
        except LinkError as err:
            _LOGGER.debug("Connection test failed: %s", err)
            return "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected error in the connection test")
            return "unknown"
        return None

    @callback
    def _create(self) -> ConfigFlowResult:
        return self.async_create_entry(
            title=_title(self._address), data={CONF_ADDRESS: self._address}
        )


class GravitraxOptionsFlow(OptionsFlow):
    """Change how signals are sent, and what programs may use at home."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and save the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        schema = probatio.Schema(
            {
                probatio.Required(CONF_ALL_THINGS, default=False): BooleanSelector(),
                probatio.Optional(CONF_AREAS, default=list): AreaSelector(
                    AreaSelectorConfig(entity=[*home.FILTER], multiple=True)
                ),
                probatio.Optional(CONF_THINGS, default=list): home.async_selector(
                    self.hass
                ),
                probatio.Required(CONF_SHOW_PAGE, default=True): BooleanSelector(),
            }
        ).extend(OPTIONS_SCHEMA.schema)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                schema, self.config_entry.options
            ),
            description_placeholders={
                "count": str(len(home.async_everything(self.hass)))
            },
        )

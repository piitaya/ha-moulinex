"""Coordinator for the Moulinex integration."""

from typing import override

from aiomoulinex import (
    Appliance,
    ApplianceAdded,
    ApplianceRemoved,
    ApplianceState,
    ApplianceUpdated,
    AuthenticationFailed,
    ConnectionLost,
    ConnectionRestored,
    Event as MoulinexEvent,
    MoulinexAuthenticationError,
    MoulinexClient,
    MoulinexError,
    Region,
    Tokens,
    TokensUpdated,
)

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_REGION, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util.ssl import get_default_context

from .const import CONF_TOKENS, DOMAIN, LOGGER

type MoulinexConfigEntry = ConfigEntry[MoulinexDataUpdateCoordinator]


class MoulinexDataUpdateCoordinator(DataUpdateCoordinator[dict[str, ApplianceState]]):
    """Coordinator that receives the updates pushed by the Moulinex cloud."""

    config_entry: MoulinexConfigEntry

    def __init__(self, hass: HomeAssistant, entry: MoulinexConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(hass, LOGGER, config_entry=entry, name=DOMAIN)
        region = Region(entry.data[CONF_REGION])
        self.manufacturer = region.brand_name
        self.client = MoulinexClient(
            async_get_clientsession(hass),
            Tokens.from_dict(entry.data[CONF_TOKENS]),
            region,
            ssl_context=get_default_context(),
        )
        self._appliance_connected: dict[str, bool | None] = {}

    @override
    async def _async_setup(self) -> None:
        """Connect to the Moulinex cloud and listen to its events."""
        self.config_entry.async_on_unload(
            self.client.add_listener(self._async_handle_event)
        )
        self.config_entry.async_on_unload(
            self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._async_stop)
        )
        try:
            await self.client.connect()
        except MoulinexAuthenticationError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN,
                translation_key="authentication_failed",
            ) from err
        except MoulinexError as err:
            raise ConfigEntryNotReady(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
            ) from err
        self._async_remove_stale_devices()

    @override
    async def _async_update_data(self) -> dict[str, ApplianceState]:
        """Return the states the client keeps up to date."""
        return self.client.states

    @override
    async def async_shutdown(self) -> None:
        """Disconnect from the Moulinex cloud."""
        await super().async_shutdown()
        await self.client.disconnect()

    async def _async_stop(self, event: Event) -> None:
        """Disconnect when Home Assistant stops, entries are not unloaded then."""
        await self.client.disconnect()

    @callback
    def _async_handle_event(self, event: MoulinexEvent) -> None:
        """Handle an event of the client."""
        match event:
            case TokensUpdated(tokens):
                self.hass.config_entries.async_update_entry(
                    self.config_entry,
                    data={**self.config_entry.data, CONF_TOKENS: tokens.to_dict()},
                )
            case ConnectionLost():
                LOGGER.info("The connection to the Moulinex cloud is lost")
                self.async_update_listeners()
            case ConnectionRestored():
                LOGGER.info("The connection to the Moulinex cloud is back")
                self.async_update_listeners()
            case AuthenticationFailed():
                self.config_entry.async_start_reauth(self.hass)
            case ApplianceUpdated(appliance, state):
                self._async_log_appliance_connection(appliance, state)
                self._async_update_firmware(appliance, state)
                self.async_set_updated_data(self.client.states)
            case ApplianceAdded():
                self.async_set_updated_data(self.client.states)
            case ApplianceRemoved(appliance):
                self._appliance_connected.pop(appliance.thing_uuid, None)
                self._async_remove_stale_devices()
                self.async_set_updated_data(self.client.states)

    @callback
    def _async_log_appliance_connection(
        self, appliance: Appliance, state: ApplianceState
    ) -> None:
        """Log once when an appliance goes offline and once when it is back."""
        connected = state.shadow.connected
        previous = self._appliance_connected.get(appliance.thing_uuid)
        self._appliance_connected[appliance.thing_uuid] = connected
        if connected is False and previous is not False:
            LOGGER.info("%s is offline", appliance.name)
        elif connected and previous is False:
            LOGGER.info("%s is back online", appliance.name)

    @callback
    def _async_update_firmware(
        self, appliance: Appliance, state: ApplianceState
    ) -> None:
        """Show a new firmware version on the device page."""
        if (version := state.shadow.firmware.ui_version) is None:
            return
        device_registry = dr.async_get(self.hass)
        device = device_registry.async_get_device_by_identifier(
            (DOMAIN, appliance.thing_uuid), self.config_entry.entry_id
        )
        if device and device.sw_version != version:
            device_registry.async_update_device(device.id, sw_version=version)

    @callback
    def _async_remove_stale_devices(self) -> None:
        """Remove the devices of the appliances that left the account."""
        if not (appliances := self.client.appliances):
            return
        device_registry = dr.async_get(self.hass)
        for device in dr.async_entries_for_config_entry(
            device_registry, self.config_entry.entry_id
        ):
            if not any(
                domain == DOMAIN and appliance_id in appliances
                for domain, appliance_id in device.identifiers
            ):
                device_registry.async_remove_device(device.id)

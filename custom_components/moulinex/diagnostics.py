"""Diagnostics support for the Moulinex integration."""

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_EMAIL
from homeassistant.core import HomeAssistant

from .const import CONF_TOKENS
from .coordinator import MoulinexConfigEntry

TO_REDACT = {CONF_EMAIL, CONF_TOKENS, "thing_uuid"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: MoulinexConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    client = entry.runtime_data.client
    return async_redact_data(
        {
            "entry_data": dict(entry.data),
            "connected": client.connected,
            "appliances": [
                {
                    "appliance": asdict(appliance),
                    "state": asdict(state)
                    if (state := client.states.get(appliance_id))
                    else None,
                }
                for appliance_id, appliance in client.appliances.items()
            ],
        },
        TO_REDACT,
    )

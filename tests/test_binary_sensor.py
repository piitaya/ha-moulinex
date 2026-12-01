"""Tests for the Moulinex binary sensor platform."""

from unittest.mock import MagicMock, patch

from aiomoulinex import ApplianceState, ConnectionLost, MoulinexConnectionError
import pytest
from pytest_homeassistant.common import MockConfigEntry, snapshot_platform
from syrupy.assertion import SnapshotAssertion

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import push_event, push_state, setup_integration
from .conftest import COOKEO_ID, load_shadow

CONNECTIVITY_ENTITY_ID = "binary_sensor.cookeo_touch_wifi_connectivity"


@pytest.mark.usefixtures("mock_moulinex_client")
async def test_all_entities(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Snapshot every Moulinex binary sensor entity."""
    with patch("custom_components.moulinex.PLATFORMS", [Platform.BINARY_SENSOR]):
        await setup_integration(hass, mock_config_entry)

    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)


async def test_off_while_appliance_is_offline(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The connectivity sensor stays available and turns off with the appliance."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(CONNECTIVITY_ENTITY_ID).state == STATE_ON

    push_state(
        mock_moulinex_client,
        COOKEO_ID,
        ApplianceState(shadow=load_shadow("shadow_get_accepted.json")),
    )

    assert hass.states.get(CONNECTIVITY_ENTITY_ID).state == STATE_OFF


async def test_unavailable_while_connection_is_lost(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The connectivity sensor is unavailable while the cloud is not reached."""
    await setup_integration(hass, mock_config_entry)

    mock_moulinex_client.connected = False
    push_event(mock_moulinex_client, ConnectionLost(MoulinexConnectionError("timeout")))

    assert hass.states.get(CONNECTIVITY_ENTITY_ID).state == STATE_UNAVAILABLE

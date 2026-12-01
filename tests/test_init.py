"""Tests for the Moulinex integration setup."""

from dataclasses import replace
from unittest.mock import MagicMock

from aiomoulinex import (
    Appliance,
    ApplianceAdded,
    ApplianceRemoved,
    ApplianceState,
    AuthenticationFailed,
    Firmware,
    MoulinexAuthenticationError,
    MoulinexConnectionError,
    MoulinexError,
    TokensUpdated,
)
import pytest
from pytest_homeassistant.common import MockConfigEntry
from syrupy.assertion import SnapshotAssertion

from custom_components.moulinex.const import CONF_TOKENS, DOMAIN
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from . import push_event, push_state, setup_integration
from .conftest import COMPANION_ID, COOKEO_ID, build_tokens, load_status

NEW_APPLIANCE_ID = "99999999-0000-0000-0000-000000000000"
COOKEO_ENTITY_ID = "sensor.cookeo_touch_wifi"
COMPANION_ENTITY_ID = "sensor.i_companion_touch_xl"


async def test_setup_unload(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The integration connects on setup and disconnects on unload."""
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED
    mock_moulinex_client.connect.assert_awaited_once()

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED
    mock_moulinex_client.add_listener.return_value.assert_called_once()
    mock_moulinex_client.disconnect.assert_awaited_once()


async def test_disconnect_when_home_assistant_stops(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The client is disconnected when Home Assistant stops."""
    await setup_integration(hass, mock_config_entry)

    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()

    mock_moulinex_client.disconnect.assert_awaited_once()


@pytest.mark.parametrize(
    "exception",
    [
        pytest.param(MoulinexConnectionError("timeout"), id="cannot_connect"),
        pytest.param(MoulinexError("unexpected"), id="unexpected_answer"),
    ],
)
async def test_setup_retries_when_cloud_fails(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    exception: Exception,
) -> None:
    """The setup is retried when the cloud can not be reached."""
    mock_moulinex_client.connect.side_effect = exception

    await setup_integration(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    mock_moulinex_client.add_listener.return_value.assert_called_once()


async def test_events_received_while_connecting(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The tokens and states the client sends while it connects are used."""
    tokens = build_tokens(refresh_token="refresh-2")
    state = replace(
        mock_moulinex_client.states[COOKEO_ID],
        status=load_status("status_cooking.json"),
    )

    async def connect() -> None:
        push_event(mock_moulinex_client, TokensUpdated(tokens))
        push_state(mock_moulinex_client, COOKEO_ID, state)

    mock_moulinex_client.connect.side_effect = connect

    await setup_integration(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert mock_config_entry.data[CONF_TOKENS] == tokens.to_dict()
    assert hass.states.get(COOKEO_ENTITY_ID).state == "cooking"


@pytest.mark.usefixtures("mock_moulinex_client")
async def test_devices(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Snapshot the device of every appliance."""
    await setup_integration(hass, mock_config_entry)

    assert (
        sorted(
            dr.async_entries_for_config_entry(
                device_registry, mock_config_entry.entry_id
            ),
            key=lambda device: sorted(device.identifiers),
        )
        == snapshot
    )


async def test_setup_starts_reauth_when_tokens_refused(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The user is asked to log in again when the tokens are refused on setup."""
    mock_moulinex_client.connect.side_effect = MoulinexAuthenticationError("refused")

    await setup_integration(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_renewal_refused_starts_reauth(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The user is asked to log in again when the tokens can not be renewed."""
    await setup_integration(hass, mock_config_entry)

    push_event(
        mock_moulinex_client,
        AuthenticationFailed(MoulinexAuthenticationError("refused")),
    )
    await hass.async_block_till_done()

    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_renewed_tokens_are_stored(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The tokens renewed by the client are stored in the config entry."""
    await setup_integration(hass, mock_config_entry)
    tokens = build_tokens(refresh_token="refresh-2")

    push_event(mock_moulinex_client, TokensUpdated(tokens))

    assert mock_config_entry.data[CONF_TOKENS] == tokens.to_dict()


async def test_appliance_added(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """An appliance linked to the account shows up without a reload."""
    await setup_integration(hass, mock_config_entry)
    appliance = Appliance(
        name="Cookeo Mini", thing_type="COO001", thing_uuid=NEW_APPLIANCE_ID
    )
    mock_moulinex_client.appliances = {
        **mock_moulinex_client.appliances,
        NEW_APPLIANCE_ID: appliance,
    }
    mock_moulinex_client.states = {
        **mock_moulinex_client.states,
        NEW_APPLIANCE_ID: ApplianceState(),
    }

    push_event(mock_moulinex_client, ApplianceAdded(appliance))
    await hass.async_block_till_done()

    assert device_registry.async_get_device_by_identifier(
        (DOMAIN, NEW_APPLIANCE_ID), mock_config_entry.entry_id
    )
    assert hass.states.get("sensor.cookeo_mini") is not None


async def test_appliance_removed(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """An appliance removed from the account is removed with its entities."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(COMPANION_ENTITY_ID) is not None
    appliance = mock_moulinex_client.appliances[COMPANION_ID]
    mock_moulinex_client.appliances = {
        COOKEO_ID: mock_moulinex_client.appliances[COOKEO_ID]
    }
    mock_moulinex_client.states = {COOKEO_ID: mock_moulinex_client.states[COOKEO_ID]}

    push_event(mock_moulinex_client, ApplianceRemoved(appliance))
    await hass.async_block_till_done()

    assert not device_registry.async_get_device_by_identifier(
        (DOMAIN, COMPANION_ID), mock_config_entry.entry_id
    )
    assert device_registry.async_get_device_by_identifier(
        (DOMAIN, COOKEO_ID), mock_config_entry.entry_id
    )
    assert hass.states.get(COMPANION_ENTITY_ID) is None


@pytest.mark.usefixtures("mock_moulinex_client")
async def test_stale_device_removed_on_setup(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """A device whose appliance left the account is removed on setup."""
    mock_config_entry.add_to_hass(hass)
    device_registry.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={(DOMAIN, NEW_APPLIANCE_ID)},
    )

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert not device_registry.async_get_device_by_identifier(
        (DOMAIN, NEW_APPLIANCE_ID), mock_config_entry.entry_id
    )
    assert device_registry.async_get_device_by_identifier(
        (DOMAIN, COOKEO_ID), mock_config_entry.entry_id
    )


async def test_devices_kept_when_account_looks_empty(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """The devices are kept when the cloud returns no appliance at all."""
    mock_config_entry.add_to_hass(hass)
    device_registry.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={(DOMAIN, COOKEO_ID)},
    )
    mock_moulinex_client.appliances = {}
    mock_moulinex_client.states = {}

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert device_registry.async_get_device_by_identifier(
        (DOMAIN, COOKEO_ID), mock_config_entry.entry_id
    )


async def test_firmware_update(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """A new firmware version is shown on the device, an unknown one is ignored."""
    await setup_integration(hass, mock_config_entry)
    state = mock_moulinex_client.states[COOKEO_ID]

    push_state(mock_moulinex_client, COOKEO_ID, ApplianceState(status=state.status))

    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, COOKEO_ID), mock_config_entry.entry_id
    )
    assert device is not None
    assert device.sw_version == "5.0.54"

    push_state(
        mock_moulinex_client,
        COOKEO_ID,
        replace(
            state,
            shadow=replace(state.shadow, firmware=Firmware(ui_version="5.1.0")),
        ),
    )

    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, COOKEO_ID), mock_config_entry.entry_id
    )
    assert device is not None
    assert device.sw_version == "5.1.0"

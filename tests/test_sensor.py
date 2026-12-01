"""Tests for the Moulinex sensor platform."""

from dataclasses import replace
from unittest.mock import MagicMock, patch

from aiomoulinex import (
    PROGRAMS,
    ApplianceState,
    ConnectionLost,
    ConnectionRestored,
    CookingMode,
    CookingState,
    MoulinexConnectionError,
)
import pytest
from pytest_homeassistant.common import MockConfigEntry, snapshot_platform
from syrupy.assertion import SnapshotAssertion

from custom_components.moulinex.const import DOMAIN
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.translation import async_get_translations

from . import push_event, push_state, setup_integration
from .conftest import COOKEO_ID, load_shadow, load_status

STATE_ENTITY_ID = "sensor.cookeo_touch_wifi"
PROGRESS_ENTITY_ID = "sensor.cookeo_touch_wifi_progress"
MODE_ENTITY_ID = "sensor.cookeo_touch_wifi_mode"
OPERATION_START_ENTITY_ID = "sensor.cookeo_touch_wifi_cooking_started"
END_TIME_ENTITY_ID = "sensor.cookeo_touch_wifi_estimated_end"
TARGET_TEMPERATURE_ENTITY_ID = "sensor.cookeo_touch_wifi_target_temperature"
RECIPE_ENTITY_ID = "sensor.cookeo_touch_wifi_recipe"
RECIPE_STEP_ENTITY_ID = "sensor.cookeo_touch_wifi_recipe_step"


@pytest.mark.usefixtures("mock_moulinex_client")
async def test_all_entities(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Snapshot every Moulinex sensor entity."""
    with patch("custom_components.moulinex.PLATFORMS", [Platform.SENSOR]):
        await setup_integration(hass, mock_config_entry)

    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)


async def test_library_values_are_translated(hass: HomeAssistant) -> None:
    """Every state, mode and program the library can return has a translation."""
    translations = await async_get_translations(hass, "en", "entity", {DOMAIN})
    prefix = f"component.{DOMAIN}.entity.sensor"

    assert (
        {f"{prefix}.state.state.{state}" for state in CookingState}
        | {f"{prefix}.mode.state.{mode}" for mode in CookingMode}
        | {
            f"{prefix}.program.state.{program}"
            for programs in PROGRAMS.values()
            for program in programs.values()
        }
    ) <= translations.keys()


async def test_push_update(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A status pushed by the appliance replaces the previous one."""
    await setup_integration(hass, mock_config_entry)
    state = mock_moulinex_client.states[COOKEO_ID]

    push_state(
        mock_moulinex_client,
        COOKEO_ID,
        replace(state, status=load_status("status_cooking.json")),
    )

    assert hass.states.get(STATE_ENTITY_ID).state == "cooking"
    assert hass.states.get(PROGRESS_ENTITY_ID).state == STATE_UNKNOWN


@pytest.mark.parametrize(
    ("fixture", "expected"),
    [
        pytest.param(
            "status_pressure_cooking.json",
            {
                STATE_ENTITY_ID: "cooking",
                MODE_ENTITY_ID: "manual",
                OPERATION_START_ENTITY_ID: "2026-11-25T18:37:51+00:00",
                END_TIME_ENTITY_ID: "2026-11-25T18:45:51+00:00",
                RECIPE_ENTITY_ID: STATE_UNKNOWN,
                RECIPE_STEP_ENTITY_ID: STATE_UNKNOWN,
            },
            id="pressure_cooking",
        ),
        pytest.param(
            "status_recipe_cooking.json",
            {
                STATE_ENTITY_ID: "cooking",
                MODE_ENTITY_ID: "recipe",
                OPERATION_START_ENTITY_ID: "2026-11-20T17:44:25+00:00",
                END_TIME_ENTITY_ID: STATE_UNKNOWN,
                RECIPE_ENTITY_ID: "Velouté de légumes",
                RECIPE_STEP_ENTITY_ID: "2",
            },
            id="recipe",
        ),
    ],
)
async def test_status_values(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    fixture: str,
    expected: dict[str, str],
) -> None:
    """The sensors show the values of the status the appliance pushed."""
    await setup_integration(hass, mock_config_entry)
    state = mock_moulinex_client.states[COOKEO_ID]

    push_state(
        mock_moulinex_client, COOKEO_ID, replace(state, status=load_status(fixture))
    )

    # The appliance writes its times in UTC with a +01 offset that is not true
    assert {
        entity_id: hass.states.get(entity_id).state for entity_id in expected
    } == expected


async def test_target_temperature(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The target temperature of the program is shown."""
    await setup_integration(hass, mock_config_entry)
    state = mock_moulinex_client.states[COOKEO_ID]

    push_state(
        mock_moulinex_client,
        COOKEO_ID,
        replace(state, status=replace(state.status, temperature=160)),
    )

    assert hass.states.get(TARGET_TEMPERATURE_ENTITY_ID).state == "160"


async def test_unavailable_while_connection_is_lost(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Sensors are unavailable while the connection to the cloud is lost."""
    await setup_integration(hass, mock_config_entry)

    mock_moulinex_client.connected = False
    push_event(mock_moulinex_client, ConnectionLost(MoulinexConnectionError("timeout")))

    assert hass.states.get(STATE_ENTITY_ID).state == STATE_UNAVAILABLE
    assert caplog.text.count("The connection to the Moulinex cloud is lost") == 1

    mock_moulinex_client.connected = True
    push_event(mock_moulinex_client, ConnectionRestored())

    assert hass.states.get(STATE_ENTITY_ID).state == "warming"
    assert caplog.text.count("The connection to the Moulinex cloud is back") == 1


async def test_unavailable_while_appliance_is_offline(
    hass: HomeAssistant,
    mock_moulinex_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Sensors are unavailable while the cloud does not reach the appliance."""
    await setup_integration(hass, mock_config_entry)
    online = mock_moulinex_client.states[COOKEO_ID]
    offline = ApplianceState(shadow=load_shadow("shadow_get_accepted.json"))

    push_state(mock_moulinex_client, COOKEO_ID, offline)
    push_state(mock_moulinex_client, COOKEO_ID, offline)

    assert hass.states.get(STATE_ENTITY_ID).state == STATE_UNAVAILABLE
    assert caplog.text.count("Cookeo Touch Wifi is offline") == 1

    # The appliance is back, and has not answered the status request yet
    push_state(mock_moulinex_client, COOKEO_ID, replace(offline, shadow=online.shadow))

    assert hass.states.get(STATE_ENTITY_ID).state == STATE_UNKNOWN
    assert caplog.text.count("Cookeo Touch Wifi is back online") == 1

    push_state(
        mock_moulinex_client,
        COOKEO_ID,
        replace(online, status=load_status("status_idle.json")),
    )

    assert hass.states.get(STATE_ENTITY_ID).state == "idle"

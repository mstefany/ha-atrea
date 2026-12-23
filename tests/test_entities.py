"""Test the entities against a captured unit."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from atrea_modbus.rd5 import AtreaRD5, OperatingMode
from modbus_connection import IllegalDataAddressError, ModbusTimeoutError
from modbus_connection.mock import MockModbusUnit
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.atrea_modbus.const import CONF_CLIMATE_SETS_SEASON, DOMAIN
from custom_components.atrea_modbus.diagnostics import (
    async_get_config_entry_diagnostics,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .conftest import SERIAL, Writes

P = "atrea_duplex_r_5"
CLIMATE = f"climate.{P}"


def state(hass: HomeAssistant, entity_id: str) -> str:
    found = hass.states.get(entity_id)
    assert found is not None, entity_id
    return found.state


async def call(
    hass: HomeAssistant, domain: str, service: str, entity_id: str, **data: object
) -> None:
    await hass.services.async_call(
        domain, service, {"entity_id": entity_id, **data}, blocking=True
    )


async def test_device_and_states(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), loaded.entry_id)
    assert len(devices) == 1
    device = devices[0]
    assert device.identifiers == {(DOMAIN, SERIAL)}
    assert device.manufacturer == "Atrea"
    assert device.model == "DUPLEX R_5"
    assert device.sw_version == "2.03.41"

    climate = hass.states.get(CLIMATE)
    assert climate is not None
    assert climate.state == "heat"
    assert climate.attributes["current_temperature"] == 22.5
    assert climate.attributes["temperature"] == 22.5
    assert climate.attributes["preset_mode"] == "circulation_with_ventilation"
    assert climate.attributes["fan_mode"] == "norm_max"
    assert "night_precooling" not in climate.attributes["preset_modes"]

    assert state(hass, f"sensor.{P}_outdoor_air_temperature") == "6.9"
    assert state(hass, f"sensor.{P}_supply_air_flow") == "422"
    assert state(hass, f"sensor.{P}_heat_storage_top_temperature") == "47.1"
    assert state(hass, f"sensor.{P}_current_season") == "heating"
    assert state(hass, f"binary_sensor.{P}_filter_change") == "on"
    assert state(hass, f"binary_sensor.{P}_fault") == "off"
    assert state(hass, f"select.{P}_operating_mode") == "circulation_with_ventilation"
    assert state(hass, f"select.{P}_power_level") == "norm_max"
    assert state(hass, f"select.{P}_season") == "heating"
    assert state(hass, f"switch.{P}_weekly_program") == "off"
    assert state(hass, f"switch.{P}_heat_storage_electric_heater_2") == "on"
    assert state(hass, f"number.{P}_heat_storage_top_target_temperature") == "48.0"


async def test_heater_the_unit_controls_has_an_output_and_no_switch(
    hass: HomeAssistant,
    unit: MockModbusUnit,
    loaded: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    heater = f"{P}_heat_storage_electric_heater"
    # Input 1 blocks its heater, input 2 is set up for photovoltaic power.
    assert hass.states.get(f"switch.{heater}_1") is None
    assert state(hass, f"switch.{heater}_2") == "on"
    assert state(hass, f"binary_sensor.{heater}_1_output") == "off"
    assert state(hass, f"binary_sensor.{heater}_2_output") == "on"

    # The functions change in the service menu, and the user reloads.
    unit.holding[12923], unit.holding[12924] = 3, 0
    assert await hass.config_entries.async_reload(loaded.entry_id)
    await hass.async_block_till_done()
    assert state(hass, f"switch.{heater}_1") == "off"
    assert hass.states.get(f"switch.{heater}_2") is None
    assert entity_registry.async_get(f"switch.{heater}_2") is None


async def test_heater_switches_of_a_unit_that_does_not_tell_the_function(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    with patch.object(AtreaRD5, "heater_takes_requests", return_value=None):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert state(hass, f"switch.{P}_heat_storage_electric_heater_1") == "off"
    assert state(hass, f"switch.{P}_heat_storage_electric_heater_2") == "on"


async def test_heater_outputs_of_the_rg_board(
    hass: HomeAssistant, unit: MockModbusUnit, entry: MockConfigEntry
) -> None:
    unit.discrete[10210] = True
    unit.discrete[10212] = False
    unit.coil[10220], unit.coil[10221] = True, False
    unit.coil[10230], unit.coil[10231] = False, True
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    output = f"binary_sensor.{P}_heat_storage_electric_heater"
    assert state(hass, f"{output}_1_output") == "on"
    assert state(hass, f"{output}_2_output") == "off"


async def test_unit_without_heat_storage_has_no_storage_entities(
    hass: HomeAssistant, unit: MockModbusUnit, entry: MockConfigEntry
) -> None:
    unit.discrete[10212] = False
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(f"sensor.{P}_heat_storage_top_temperature") is None
    assert hass.states.get(f"switch.{P}_heat_storage_electric_heater_1") is None
    assert hass.states.get(CLIMATE) is not None


async def test_r5_unit_without_two_zones_has_a_power_number(
    hass: HomeAssistant, unit: MockModbusUnit, entry: MockConfigEntry, writes: Writes
) -> None:
    unit.coil[10509] = False
    unit.holding[10714] = 2
    unit.holding[10715] = 2
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(f"select.{P}_power_level") is None
    climate = hass.states.get(CLIMATE)
    assert climate is not None
    assert "fan_modes" not in climate.attributes
    assert state(hass, f"number.{P}_power_level") == "2"
    await call(hass, "number", "set_value", f"number.{P}_power_level", value=3)
    assert ("holding", 10708, [3]) in writes


async def test_setup_retries_when_the_unit_is_silent(
    hass: HomeAssistant, unit: MockModbusUnit, entry: MockConfigEntry
) -> None:
    unit.fail_requests(ModbusTimeoutError())
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state.name == "SETUP_RETRY"


async def test_climate_writes(
    hass: HomeAssistant, loaded: MockConfigEntry, writes: Writes
) -> None:
    await call(hass, "climate", "set_temperature", CLIMATE, temperature=21.5)
    assert writes == [("holding", 10710, [215])]
    assert hass.states.get(CLIMATE).attributes["temperature"] == 21.5

    writes.clear()
    await call(hass, "climate", "set_preset_mode", CLIMATE, preset_mode="ventilation")
    # The power follows the mode: Norm/Max becomes ventilation Max.
    assert writes == [("holding", 10709, [2]), ("holding", 10708, [12])]
    assert hass.states.get(CLIMATE).attributes["preset_mode"] == "ventilation"
    assert hass.states.get(CLIMATE).attributes["fan_mode"] == "ventilation_max"

    writes.clear()
    await call(hass, "climate", "set_hvac_mode", CLIMATE, hvac_mode="off")
    assert writes == [("holding", 10709, [0])]
    assert state(hass, CLIMATE) == "off"

    # Switching on returns to the mode the unit had before.
    writes.clear()
    await call(hass, "climate", "turn_on", CLIMATE)
    assert writes == [("holding", 10709, [2])]
    assert state(hass, CLIMATE) == "heat"

    # By default the climate entity does not change the season.
    assert hass.states.get(CLIMATE).attributes["hvac_modes"] == ["off", "heat"]
    writes.clear()
    with pytest.raises(ServiceValidationError):
        await call(hass, "climate", "set_hvac_mode", CLIMATE, hvac_mode="cool")
    assert writes == []


async def test_climate_changes_the_season_when_allowed(
    hass: HomeAssistant, entry: MockConfigEntry, writes: Writes
) -> None:
    hass.config_entries.async_update_entry(
        entry, options={CONF_CLIMATE_SETS_SEASON: True}
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(CLIMATE).attributes["hvac_modes"] == [
        "off",
        "heat",
        "cool",
        "heat_cool",
    ]
    # Cool is the non-heating season.
    await call(hass, "climate", "set_hvac_mode", CLIMATE, hvac_mode="cool")
    assert writes == [("holding", 11401, [1])]
    assert state(hass, CLIMATE) == "cool"
    assert state(hass, f"select.{P}_season") == "non_heating"


async def test_night_precooling_gets_its_level_before_the_mode(
    hass: HomeAssistant, unit: MockModbusUnit, entry: MockConfigEntry, writes: Writes
) -> None:
    unit.holding[11401] = unit.input[11401] = 1
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await call(
        hass, "climate", "set_preset_mode", CLIMATE, preset_mode="night_precooling"
    )
    # A combined level in night precooling stops the fans of a real unit.
    assert writes == [("holding", 10708, [12]), ("holding", 10709, [5])]
    assert hass.states.get(CLIMATE).attributes["fan_mode"] == "ventilation_max"


async def test_mode_set_on_the_panel_is_a_valid_preset(
    hass: HomeAssistant, unit: MockModbusUnit, entry: MockConfigEntry
) -> None:
    # Night precooling requested in the heating season, from the panel.
    unit.holding[10709] = unit.holding[10705] = unit.holding[10715] = 5
    unit.holding[10708] = unit.holding[10704] = unit.holding[10714] = 11
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    climate = hass.states.get(CLIMATE)
    assert climate.attributes["preset_mode"] == "night_precooling"
    assert "night_precooling" in climate.attributes["preset_modes"]


async def test_power_number_follows_the_fan_regulation(
    hass: HomeAssistant, unit: MockModbusUnit, entry: MockConfigEntry
) -> None:
    unit.holding[10510] = 0
    unit.holding[10708] = unit.holding[10704] = unit.holding[10714] = 50
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    power = hass.states.get(f"number.{P}_power")
    assert power is not None
    assert power.attributes["min"] == 12
    assert power.state == "50"


async def test_weekly_program_makes_a_change_temporary(
    hass: HomeAssistant, unit: MockModbusUnit, entry: MockConfigEntry, writes: Writes
) -> None:
    for address in range(10700, 10704):
        unit.holding[address] = 1
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, f"switch.{P}_weekly_program") == "on"

    await call(hass, "climate", "set_temperature", CLIMATE, temperature=20)
    assert writes == [("holding", 10710, [200]), ("holding", 10702, [2])]


async def test_mode_the_unit_does_not_accept_is_refused(
    hass: HomeAssistant, loaded: MockConfigEntry, writes: Writes
) -> None:
    with pytest.raises(HomeAssistantError):
        await call(
            hass,
            "select",
            "select_option",
            f"select.{P}_operating_mode",
            option="night_precooling",
        )
    assert writes == []


async def test_other_writes(
    hass: HomeAssistant, loaded: MockConfigEntry, writes: Writes
) -> None:
    await call(
        hass, "select", "select_option", f"select.{P}_season", option="t_oda_plus"
    )
    await call(hass, "switch", "turn_off", f"switch.{P}_heat_storage_electric_heater_2")
    await call(
        hass,
        "number",
        "set_value",
        f"number.{P}_heat_storage_top_target_temperature",
        value=50,
    )
    await call(hass, "button", "press", f"button.{P}_reset_filter_change_interval")
    await call(hass, "switch", "turn_on", f"switch.{P}_weekly_program")
    assert writes == [
        ("holding", 11401, [3]),
        ("holding", 12915, [0]),
        ("holding", 12925, [500]),
        ("coil", 10007, [True]),
        ("holding", 10700, [1, 1, 1, 1]),
    ]
    assert state(hass, CLIMATE) == "heat_cool"
    assert state(hass, f"switch.{P}_weekly_program") == "on"


async def test_failing_part_makes_only_its_entities_unavailable(
    hass: HomeAssistant, loaded: MockConfigEntry, unit: MockModbusUnit
) -> None:
    unit.fail_read(11100, IllegalDataAddressError(), register_type="discrete")
    await loaded.runtime_data.readings.async_refresh()
    await hass.async_block_till_done()
    assert state(hass, f"binary_sensor.{P}_fault") == "unavailable"
    assert state(hass, CLIMATE) == "heat"


async def test_room_temperature_is_sent_to_the_unit(
    hass: HomeAssistant, entry: MockConfigEntry, writes: Writes
) -> None:
    hass.states.async_set(
        "sensor.room",
        "21.36",
        {"unit_of_measurement": "°C", "device_class": "temperature"},
    )
    hass.config_entries.async_update_entry(
        entry, options={"indoor_temperature_entity": "sensor.room"}
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert ("holding", 10214, [214]) in writes

    # A sensor without a value is not sent, so the unit raises its own fault.
    writes.clear()
    hass.states.async_set("sensor.room", "unavailable")
    await entry.runtime_data.readings.async_refresh()
    assert writes == []

    # When the sensor has a value again, it goes out without waiting for a poll.
    hass.states.async_set(
        "sensor.room",
        "22.0",
        {"unit_of_measurement": "°C", "device_class": "temperature"},
    )
    await hass.async_block_till_done()
    assert writes == [("holding", 10214, [220])]

    # Other changes wait for the poll.
    writes.clear()
    hass.states.async_set(
        "sensor.room",
        "22.4",
        {"unit_of_measurement": "°C", "device_class": "temperature"},
    )
    await hass.async_block_till_done()
    assert writes == []

    # After unloading, the sensor is no longer followed.
    assert await hass.config_entries.async_unload(entry.entry_id)
    hass.states.async_set("sensor.room", "unavailable")
    hass.states.async_set(
        "sensor.room",
        "23.0",
        {"unit_of_measurement": "°C", "device_class": "temperature"},
    )
    await hass.async_block_till_done()
    assert writes == []


async def test_outdoor_temperature_is_sent_in_celsius(
    hass: HomeAssistant, unit: MockModbusUnit, entry: MockConfigEntry
) -> None:
    fahrenheit = {"unit_of_measurement": "°F", "device_class": "temperature"}
    hass.states.async_set("sensor.outdoor", "50.0", fahrenheit)
    hass.config_entries.async_update_entry(
        entry, options={"outdoor_temperature_entity": "sensor.outdoor"}
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    readings = entry.runtime_data.readings
    bms = entry.runtime_data.device.bms_temperatures
    with (
        patch.object(
            type(entry.runtime_data.device.configuration),
            "outdoor_temperature_from_bms",
            True,
        ),
        patch.object(bms, "write") as write,
    ):
        await readings.async_refresh()
        write.assert_awaited_once_with("outdoor_air", 10.0)

        # Neither a text nor a value outside the range of the unit is sent.
        write.reset_mock()
        for value in ("warm", "nan", "999"):
            hass.states.async_set("sensor.outdoor", value, fahrenheit)
            await readings.async_refresh()
        hass.states.async_remove("sensor.outdoor")
        await readings.async_refresh()
        write.assert_not_awaited()


async def test_failing_send_is_logged_once(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level("INFO")
    hass.states.async_set("sensor.room", "21.0", {"unit_of_measurement": "°C"})
    hass.config_entries.async_update_entry(
        entry, options={"indoor_temperature_entity": "sensor.room"}
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    runtime_data = entry.runtime_data
    with patch.object(
        runtime_data.device.bms_temperatures, "write", side_effect=ModbusTimeoutError()
    ):
        await runtime_data.readings.async_refresh()
        await runtime_data.readings.async_refresh()
    assert caplog.text.count("could not send a temperature") == 1
    # The readings themselves did not fail.
    assert state(hass, CLIMATE) == "heat"
    await runtime_data.readings.async_refresh()
    assert caplog.text.count("temperatures are sent to the unit again") == 1


async def test_changed_options_apply_at_once(
    hass: HomeAssistant, loaded: MockConfigEntry, writes: Writes
) -> None:
    hass.states.async_set("sensor.room", "21.0", {"unit_of_measurement": "°C"})
    result = await hass.config_entries.options.async_init(loaded.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"indoor_temperature_entity": "sensor.room", CONF_CLIMATE_SETS_SEASON: True},
    )
    await hass.async_block_till_done()
    assert ("holding", 10214, [210]) in writes
    assert "cool" in hass.states.get(CLIMATE).attributes["hvac_modes"]


async def test_unit_that_goes_silent_and_comes_back(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    unit: MockModbusUnit,
    caplog: pytest.LogCaptureFixture,
) -> None:
    readings = loaded.runtime_data.readings
    unit.fail_requests(ModbusTimeoutError())
    await readings.async_refresh()
    await readings.async_refresh()
    await hass.async_block_till_done()
    assert state(hass, CLIMATE) == "unavailable"
    errors = [record for record in caplog.records if record.levelname == "ERROR"]
    assert len(errors) == 1
    assert "The unit did not answer" in errors[0].getMessage()

    unit.fail_requests(None)
    await readings.async_refresh()
    await hass.async_block_till_done()
    assert state(hass, CLIMATE) == "heat"


async def test_failing_part_is_logged_once(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    unit: MockModbusUnit,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level("INFO")
    readings = loaded.runtime_data.readings
    unit.fail_read(11100, IllegalDataAddressError(), register_type="discrete")
    await readings.async_refresh()
    await readings.async_refresh()
    assert caplog.text.count("alarms failed to refresh") == 1
    unit.fail_read(11100, None, register_type="discrete")
    await readings.async_refresh()
    assert caplog.text.count("alarms is available again") == 1


async def test_refused_write_raises(
    hass: HomeAssistant, loaded: MockConfigEntry, unit: MockModbusUnit
) -> None:
    unit.fail_write(12925, IllegalDataAddressError())
    with pytest.raises(HomeAssistantError) as error:
        await call(
            hass,
            "number",
            "set_value",
            f"number.{P}_heat_storage_top_target_temperature",
            value=50,
        )
    assert error.value.translation_key == "write_failed"


async def test_fan_mode_and_combined_temperature_call(
    hass: HomeAssistant, loaded: MockConfigEntry, writes: Writes
) -> None:
    await call(hass, "climate", "set_fan_mode", CLIMATE, fan_mode="min_max")
    assert hass.states.get(CLIMATE).attributes["fan_mode"] == "min_max"
    await call(hass, "climate", "turn_off", CLIMATE)
    assert state(hass, CLIMATE) == "off"
    # A temperature with an HVAC mode switches the unit on as well.
    writes.clear()
    await call(
        hass,
        "climate",
        "set_temperature",
        CLIMATE,
        temperature=20,
        hvac_mode="heat",
    )
    assert writes == [("holding", 10709, [3]), ("holding", 10710, [200])]


async def test_switching_on_when_the_last_mode_is_not_accepted(
    hass: HomeAssistant, loaded: MockConfigEntry, writes: Writes
) -> None:
    await call(hass, "climate", "turn_off", CLIMATE)
    writes.clear()
    with (
        patch.object(
            type(loaded.runtime_data.device), "available_modes", (OperatingMode.OFF,)
        ),
        patch.object(loaded.runtime_data.device, "async_set_mode") as set_mode,
    ):
        await call(hass, "climate", "turn_on", CLIMATE)
    set_mode.assert_awaited_once_with(OperatingMode.VENTILATION)


@pytest.mark.parametrize(
    ("outputs", "action"),
    [
        ({"sc_relay": True}, "cooling"),
        ({"yv2": True}, "heating"),
        ({"m1": 5.0}, "fan"),
        ({"m1": 0.5}, "idle"),
    ],
)
async def test_hvac_action(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    outputs: dict[str, float | bool],
    action: str,
) -> None:
    quiet = dict.fromkeys(("sc_relay", "yv2", "sa2", "se", "oc1", "m1", "m2"))
    device = loaded.runtime_data.device
    with patch.object(device, "outputs", SimpleNamespace(**quiet | outputs)):
        loaded.runtime_data.readings.async_update_listeners()
        assert hass.states.get(CLIMATE).attributes["hvac_action"] == action


async def test_values_the_unit_does_not_give(
    hass: HomeAssistant, unit: MockModbusUnit, loaded: MockConfigEntry
) -> None:
    # Not an operating mode, not a season mode, not a known forced state.
    device = loaded.runtime_data.device
    control = SimpleNamespace(
        requested_mode=None,
        requested_temperature=None,
        requested_power=None,
        mode=None,
        forced_state=999,
        follows_schedule=None,
    )
    with (
        patch.object(device, "control", control),
        patch.object(type(device), "r5_power", None),
    ):
        loaded.runtime_data.readings.async_update_listeners()
        assert state(hass, CLIMATE) == "unknown"
        assert state(hass, f"sensor.{P}_forced_state") == "unknown"
        assert state(hass, f"sensor.{P}_current_operating_mode") == "unknown"
        control.forced_state = None
        control.requested_mode = OperatingMode.OFF
        loaded.runtime_data.readings.async_update_listeners()
        assert state(hass, f"sensor.{P}_forced_state") == "unknown"
        assert hass.states.get(CLIMATE).attributes["preset_mode"] is None


async def test_no_part_of_the_unit_answers(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    readings = loaded.runtime_data.readings
    report = SimpleNamespace(updated=set(), failed={"sensors": ModbusTimeoutError()})
    with patch.object(readings, "_poll", return_value=report):
        await readings.async_refresh()
    assert not readings.last_update_success
    assert readings.last_exception.translation_key == "update_failed"
    assert state(hass, CLIMATE) == "unavailable"


async def test_temperature_call_does_not_change_the_season(
    hass: HomeAssistant, loaded: MockConfigEntry, writes: Writes
) -> None:
    with pytest.raises(ServiceValidationError):
        await call(
            hass,
            "climate",
            "set_temperature",
            CLIMATE,
            temperature=20,
            hvac_mode="cool",
        )
    assert writes == []


async def test_stopped_unit_has_the_action_off(
    hass: HomeAssistant, loaded: MockConfigEntry, writes: Writes
) -> None:
    await call(hass, "climate", "turn_off", CLIMATE)
    quiet = SimpleNamespace(m1=0, m2=0)
    with patch.object(loaded.runtime_data.device, "outputs", quiet):
        loaded.runtime_data.readings.async_update_listeners()
        assert hass.states.get(CLIMATE).attributes["hvac_action"] == "off"


async def test_diagnostics_of_a_silent_unit(
    hass: HomeAssistant, loaded: MockConfigEntry, unit: MockModbusUnit
) -> None:
    unit.fail_requests(ModbusTimeoutError())
    result = await async_get_config_entry_diagnostics(hass, loaded)
    assert result["registers"] is None
    assert result["read_error"]


async def test_diagnostics_leave_the_production_number_out(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    result = await async_get_config_entry_diagnostics(hass, loaded)
    assert result["firmware"] == "2.03.41"
    assert 12300 not in result["registers"]["holding"]
    assert result["registers"]["holding"][10715] == 3
    assert SERIAL not in str(result)

"""Fixtures: a Home Assistant with a recorder, a Weheat heat pump (device + sensors as the Weheat integration makes
them) or a Quatt Duo (devices + sensors as the Quatt integration makes them), an OpenTherm thermostat, a price sensor,
and Roost set up on them.

The dashboard card is served through Home Assistant's web server and frontend, which are not part of a test run:
they are stood in for with mocks."""
from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.frontend import DATA_EXTRA_JS_URL_ES5, DATA_EXTRA_MODULE_URL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

import custom_components.roost  # noqa: F401,E402 - Home Assistant finds custom integrations through this package; a test
#                                  module that imports nothing of Roost (test_config_flow) would otherwise run without it

DOMAIN = "roost"
THERMOSTAT = "climate.living_room"
PRICE = "sensor.electricity_price"
WEHEAT_SENSORS = {   # translation_key -> (state, unit, device_class)
    "heat_pump_state": ("standby", None, "enum"),
    "energy_output_heating": ("8000.0", "kWh", "energy"),
    "electricity_used_heating": ("1800.0", "kWh", "energy"),
    "energy_output_defrost": ("-100.0", "kWh", "energy"),
    "electricity_used_defrost": ("4.0", "kWh", "energy"),
    "electricity_used_dhw": ("1000.0", "kWh", "energy"),
    "electricity_used_indoor_unit": ("900.0", "kWh", "energy"),
    "outside_temperature": ("6.0", "°C", "temperature"),
    "power_input": ("10", "W", "power"),
    "power_output": ("0", "W", "power"),
    "thermostat_room_temperature": ("20.6", "°C", "temperature"),
    "thermostat_water_setpoint": ("10", "°C", "temperature"),
}
QUATT_SENSORS = {   # (device, key) -> (state, unit, device_class), unique_id "<hub>:<device>:<key>"
    ("cic", "qc.supervisoryControlMode"): ("0", None, None),
    ("cic", "computedHeatPower"): ("0", "W", "power"),
    ("cic", "computedPower"): ("0", "W", "power"),
    ("cic", "computedPowerInput"): ("12", "W", "power"),
    ("cic", "computedQuattCop"): ("0", "CoP", None),
    ("heatpump_1", "hp1.powerInput"): ("6", "W", "power"),
    ("heatpump_1", "hp1.temperatureOutside"): ("6.0", "°C", "temperature"),
    ("heatpump_1", "hp1.temperatureWaterIn"): ("24.0", "°C", "temperature"),
    ("heatpump_1", "hp1.temperatureWaterOut"): ("24.5", "°C", "temperature"),
    ("heatpump_2", "hp2.powerInput"): ("6", "W", "power"),
    ("heatpump_2", "hp2.temperatureWaterOut"): ("24.5", "°C", "temperature"),
    ("thermostat", "thermostat.otFtControlSetpoint"): ("10", "°C", "temperature"),
    ("thermostat", "thermostat.otFtRoomSetpoint"): ("20.5", "°C", "temperature"),
    ("thermostat", "thermostat.otFtRoomTemperature"): ("20.6", "°C", "temperature"),
}
HUB = "cic-1234"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """A recorder (it has to start before Home Assistant itself) and the integration from custom_components."""
    return


def local_noon():
    """Today 12:00 local time (UTC): tests that count over minutes or hours from it stay on one day, whenever they run
    (the test time zone is US/Pacific: 'now' late in the evening there crossed midnight)."""
    return dt_util.as_utc(dt_util.now().replace(hour=12, minute=0, second=0, microsecond=0))


def prices(hass: HomeAssistant, base: float = 0.30) -> None:
    start = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    rates = [{"start": (start + timedelta(hours=i)).isoformat(), "end": (start + timedelta(hours=i + 1)).isoformat(),
              "value": base + (0.2 if 8 <= i <= 11 else 0.0)} for i in range(36)]
    hass.states.async_set(PRICE, str(base), {"unit_of_measurement": "EUR/kWh", "rates": rates})


def thermostat(hass: HomeAssistant, target: float = 20.5, room: float = 20.6) -> None:
    hass.states.async_set(THERMOSTAT, "heat", {"temperature": target, "current_temperature": room, "hvac_modes": ["heat", "off"]})


def _web(hass: HomeAssistant) -> None:
    hass.http = MagicMock()
    hass.http.async_register_static_paths = AsyncMock()
    hass.config.components.update({"http", "frontend", "lovelace"})
    hass.data[DATA_EXTRA_MODULE_URL] = set()
    hass.data[DATA_EXTRA_JS_URL_ES5] = set()


@pytest.fixture
async def weheat(hass: HomeAssistant) -> str:
    """A Weheat heat pump device with its sensors, as the Weheat integration creates them. Returns the device id."""
    _web(hass)
    wh = MockConfigEntry(domain="weheat", title="Weheat cloud", data={"token": {}})
    wh.add_to_hass(hass)
    dev = dr.async_get(hass).async_get_or_create(config_entry_id=wh.entry_id, identifiers={("weheat", "hp-1")},
                                                 name="Blackbird P80 heat pump", model="Blackbird P80 heat pump")
    reg = er.async_get(hass)
    for key, (state, unit, dc) in WEHEAT_SENSORS.items():
        ent = reg.async_get_or_create("sensor", "weheat", f"hp-1_{key}", config_entry=wh, device_id=dev.id,
                                      translation_key=key, suggested_object_id=f"heat_pump_{key}")
        attrs = {"device_class": dc}
        if unit:
            attrs["unit_of_measurement"] = unit
        hass.states.async_set(ent.entity_id, state, attrs)
    thermostat(hass)
    prices(hass)
    return dev.id


@pytest.fixture
async def quatt(hass: HomeAssistant) -> str:
    """A Quatt Duo with its devices and sensors, as the Quatt integration creates them. Returns the CIC's device id."""
    _web(hass)
    qe = MockConfigEntry(domain="quatt", title="Quatt", unique_id=HUB, data={"ip_address": "192.0.2.10"})
    qe.add_to_hass(hass)
    dev_reg, reg = dr.async_get(hass), er.async_get(hass)
    devices = {d: dev_reg.async_get_or_create(config_entry_id=qe.entry_id, identifiers={("quatt", HUB if d == "cic" else f"{HUB}_{d}")},
                                              name=d.upper() if d == "cic" else d.replace("_", " ").title(), model="—")
               for d in ("cic", "heatpump_1", "heatpump_2", "thermostat")}
    for (d, key), (state, unit, dc) in QUATT_SENSORS.items():
        ent = reg.async_get_or_create("sensor", "quatt", f"{HUB}:{d}:{key}", config_entry=qe, device_id=devices[d].id,
                                      suggested_object_id=f"{d}_{key.replace('.', '_').lower()}")
        attrs = {"device_class": dc} if dc else {}
        if unit:
            attrs["unit_of_measurement"] = unit
        hass.states.async_set(ent.entity_id, state, attrs)
    thermostat(hass)
    prices(hass)
    return devices["cic"].id


async def setup_roost(hass: HomeAssistant, device_id: str, options: dict | None = None,
                      data: dict | None = None) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title="Roost", unique_id=device_id,
                            data={"heat_pump": device_id, "thermostat": THERMOSTAT, "import_price": PRICE,
                                  "import_weheat_history": False, "weather_source": "open_meteo", **(data or {})},
                            options=options or {})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.fixture
async def climate_calls(hass: HomeAssistant):
    return async_mock_service(hass, "climate", "set_temperature")


@pytest.fixture
async def entry(hass: HomeAssistant, weheat: str, climate_calls) -> MockConfigEntry:
    assert await async_setup_component(hass, "websocket_api", {})
    return await setup_roost(hass, weheat)


@pytest.fixture
async def quatt_entry(hass: HomeAssistant, quatt: str, climate_calls) -> MockConfigEntry:
    assert await async_setup_component(hass, "websocket_api", {})
    return await setup_roost(hass, quatt, data={"brand": "quatt"})

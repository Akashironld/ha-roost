"""Quatt: which entities of the Quatt integration (home-assistant-quatt) Roost reads, what the CIC's state means, and the
heat pump's hours rebuilt from Home Assistant's long-term statistics of those entities. Pure Python.

The Quatt CIC has no energy meters, only power: the heat it delivers (flow rate × the water's temperature rise, or what
the outdoor units report) and the electricity they take. Home Assistant keeps an hourly mean, minimum and maximum of
each for as long as the recorder keeps statistics (forever, by default), so the mean of an hour in kW is that hour's
energy in kWh. That is the year of history Roost learns from, without a login of its own.

Seconds of space heating per hour are estimated from the electricity the units took: an hour
whose lowest reading stayed above RUN_KW ran the whole hour; otherwise the mean against the highest reading gives the
share it ran. From the moment Roost runs it counts the seconds itself from the CIC's state ("heating_s_live").

A Quatt Duo has two outdoor units in series: the second one's outlet is the water that goes to the house.
"""
from __future__ import annotations

from collections.abc import Iterable

# role -> keys of the Quatt integration, first found wins; an entity's unique_id ends in ":<key>"
# (the integration builds it as "<hub>:<device>:<key>")
QUATT: dict[str, tuple[str, ...]] = {
    "state": ("qc.supervisoryControlMode",),
    "power_out": ("computedHeatPower", "computedPower"),     # heat to the house (W): measured flow × ΔT, else reported
    "power_out_hp": ("computedPower",),                      # heat the outdoor units report themselves (W)
    "power_in": ("computedPowerInput",),                     # electricity of all outdoor units (W)
    "power_in_hp1": ("hp1.powerInput",),
    "power_in_hp2": ("hp2.powerInput",),                     # only a Duo has it
    "outdoor": ("hp1.temperatureOutside", "temperatureOutside"),
    "cop": ("computedQuattCop", "computedCop"),
    "thermostat_room": ("thermostat.otFtRoomTemperature",),
    "thermostat_setpoint": ("thermostat.otFtRoomSetpoint",),
    "water_setpoint": ("thermostat.otFtControlSetpoint",),   # the water temperature the OpenTherm thermostat asks for
    "water_out": ("flowMeter.waterSupplyTemperature", "hp2.temperatureWaterOut", "hp1.temperatureWaterOut"),
    "water_in": ("hp1.temperatureWaterIn",),
    "flow_rate": ("qc.flowRateFiltered",),
    "boiler_power": ("boiler.computedBoilerHeatPower", "boilerPower"),
    "units": ("numberOfHeatPumps",),                         # remote API (optional)
    "rated_hp1": ("heatPumps.0.ratedPower",),                # remote API: what the unit can give now (W)
    "rated_hp2": ("heatPumps.1.ratedPower",),
}
REQUIRED = ("state", "power_out", "power_in")                # without these Roost cannot follow the heat pump

# what Roost reads from the statistics per hour: role -> statistic types
STAT_ROLES = {
    "power_out": ("mean",), "power_in": ("mean", "min", "max"), "water_out": ("mean",), "water_in": ("mean",),
    "water_setpoint": ("mean", "max"), "thermostat_room": ("mean",), "thermostat_setpoint": ("mean",),
    "outdoor": ("mean",), "boiler_power": ("mean", "max"),
}

# qc.supervisoryControlMode (home-assistant-quatt const.SupervisoryControlMode)
STANDBY_CODES = {0, 1}
HEATING_CODES = {2, 3}                       # heat pump on (3: with the boiler)
BOILER_CODES = {3, 4, 96}                    # a gas boiler on
COOLING_CODES = {5, 6}
FAULT_CODES = {99, 400}
TEXT_STATES = {"standby": 0, "standby - heating": 1, "heating - heatpump only": 2, "heating - heatpump + boiler": 3,
               "heating - boiler only": 4, "chill circulation": 5, "chill cooling": 6}

IMPORT_VERSION = 3                           # 2: electricity without the standby; 3: the maximum output from the rated power
LIVE_KEEP_DAYS = 14                          # the hours Roost counted itself, kept in its store until the history file has them
RUN_KW = 0.15                                # an outdoor unit taking more than this is running (standby is ~10-20 W)
OT_DEMAND_MIN = 15.0                         # a control setpoint above this: the thermostat asks for heat
BOILER_KW = 0.3                              # heat from a gas boiler above this: it ran
BAD_LOW, BAD_HIGH = 0.5, 95.0


def device_entry_ids(dev) -> list[str]:
    """The config entries a device belongs to: one since Home Assistant 2026 (config_entry_id), a set before."""
    one = getattr(dev, "config_entry_id", None)
    return [one] if one else list(getattr(dev, "config_entries", ()))


def key_of(unique_id: str | None) -> str | None:
    """The Quatt key at the end of a unique_id ("<hub>:<device>:<key>")."""
    if not unique_id or ":" not in unique_id:
        return None
    return unique_id.rsplit(":", 1)[1]


def resolve(entities: Iterable[tuple[str | None, str]]) -> dict[str, str]:
    """(unique_id, entity_id) of the Quatt integration's entities -> {role: entity_id}."""
    by_key: dict[str, str] = {}
    for uid, eid in entities:
        k = key_of(uid)
        if k and k not in by_key:
            by_key[k] = eid
    out = {}
    for role, keys in QUATT.items():
        for k in keys:
            if k in by_key:
                out[role] = by_key[k]
                break
    return out


def is_quatt(roles: dict[str, str]) -> bool:
    return all(r in roles for r in REQUIRED)


def units(roles: dict[str, str], reported: float | None = None) -> int:
    """Outdoor units: what the remote API says, else 2 when the second unit's sensors exist."""
    if reported is not None and reported >= 1:
        return int(reported)
    return 2 if "power_in_hp2" in roles else 1


def code(state: str | None) -> int | None:
    """The CIC's supervisory control mode as a number (the sensor gives the code; the text version as a fallback)."""
    if state is None:
        return None
    s = str(state).strip()
    try:
        return int(float(s))
    except ValueError:
        return TEXT_STATES.get(s.lower())


def pump_state(state: str | None, power_in_kw: float | None = None) -> str | None:
    """Roost's words for what the unit does: heating | standby | boiler | cooling | fault | other (None: unknown).
    Heating needs the units running too: the CIC says 'heating' while it waits for a unit to start."""
    c = code(state)
    if c is None:
        return None
    if c in HEATING_CODES:
        return "heating" if power_in_kw is None or power_in_kw > RUN_KW else "standby"
    if c in STANDBY_CODES:
        return "standby"
    if c in BOILER_CODES:
        return "boiler"
    if c in COOLING_CODES:
        return "cooling"
    if c in FAULT_CODES:
        return "fault"
    return "other"


def heating_seconds(mean_kw: float | None, min_kw: float | None, max_kw: float | None) -> float | None:
    """Seconds the units ran in an hour, from the hourly mean / min / max of their electricity (kW)."""
    if mean_kw is None:
        return None
    if max_kw is None:
        return 3600.0 if mean_kw > RUN_KW else 0.0
    if max_kw <= RUN_KW:
        return 0.0
    if min_kw is not None and min_kw > RUN_KW:
        return 3600.0                                   # never stopped
    # it ran part of the hour at about its highest reading (a little lower: it modulates)
    return round(max(0.0, min(3600.0, 3600.0 * mean_kw / (0.85 * max_kw))), 0)


def _temp(v: float | None) -> float | None:
    return v if v is not None and BAD_LOW < v < BAD_HIGH else None


def _outdoor(v: float | None) -> float | None:
    return v if v is not None and -45.0 < v < 50.0 else None


STANDBY_MIN_HOURS = 24      # hours standing still all hour needed to measure the standby


def standby_kw(pin: dict[int, dict], k: float = 1.0) -> float | None:
    """What the outdoor units take while they stand still (kW): the median of the hours they did not run at all."""
    idle = sorted(v["mean"] * k for v in pin.values()
                  if v.get("mean") is not None and v.get("max") is not None and v["max"] * k <= RUN_KW)
    return round(idle[len(idle) // 2], 4) if len(idle) >= STANDBY_MIN_HOURS else None


def hours_from_stats(stats: dict[str, dict[int, dict]], kw: dict[str, float], standby: float | None = None) -> dict[int, dict]:
    """Long-term statistics per role ({role: {hour ts: {"mean", "min", "max"}}}) and the factor to kW per power role (1: in kW already)
    -> {hour ts: {...}} with the keys history.build_rows reads (q, e, heating_s, flow, ...). standby: what the units take
    standing still (kW), as measured over a longer time (standby_kw); taken out of the electricity."""
    out: dict[int, dict] = {}
    pin, pout = stats.get("power_in") or {}, stats.get("power_out") or {}
    k_in, k_out = kw.get("power_in", 1.0), kw.get("power_out", 1.0)
    if standby is None:                                 # not known yet: measured from these hours (0 when too few)
        standby = standby_kw(pin, k_in) or 0.0
    for t in sorted(set(pin) | set(pout)):
        i, o = pin.get(t) or {}, pout.get(t) or {}
        if i.get("mean") is None or o.get("mean") is None:
            continue                                    # both or nothing: an hour with half the energy misleads
        e, q = max(0.0, i["mean"] * k_in), max(0.0, o["mean"] * k_out)
        secs = heating_seconds(e, i["min"] * k_in if i.get("min") is not None else None,
                               i["max"] * k_in if i.get("max") is not None else None) or 0.0
        # electricity for heating only, as a heat pump's own meter counts it: without the standby of the time it did not run
        idle = standby * (3600.0 - secs) / 3600.0
        h = {"q": round(q, 4), "e": round(max(0.0, e - idle), 4), "dhw_e": 0.0, "dhw_s": 0.0, "heating_s": secs}
        if idle > 0:
            h["standby_e"] = round(min(e, idle), 4)
        out[t] = h
    for t, h in out.items():
        def mean(role: str, t: int = t) -> float | None:
            return ((stats.get(role) or {}).get(t) or {}).get("mean")
        flow, ret = _temp(mean("water_out")), _temp(mean("water_in"))
        if flow is not None and h["heating_s"] > 0:
            h["flow"] = round(flow, 2)
        if ret is not None and h["heating_s"] > 0:
            h["ret"] = round(ret, 2)
        ws = (stats.get("water_setpoint") or {}).get(t) or {}
        if ws.get("max") is not None and ws["max"] > OT_DEMAND_MIN:
            h["th_water"] = round(ws.get("mean") or ws["max"], 1)       # an OpenTherm thermostat asked for water
        room, sp, out_t = _temp(mean("thermostat_room")), _temp(mean("thermostat_setpoint")), _outdoor(mean("outdoor"))
        if room is not None:
            h["room"] = round(room, 2)
        if sp is not None:
            h["sp"] = round(sp, 2)
        if out_t is not None:
            h["sensor_out"] = round(out_t, 1)
        b = (stats.get("boiler_power") or {}).get(t) or {}
        kb = kw.get("boiler_power", 1.0)
        if b.get("max") is not None and b["max"] * kb > BOILER_KW:
            h["boiler_s"] = round(min(3600.0, 3600.0 * (b.get("mean") or 0.0) / b["max"]), 0)
    return out


def energy_hours(hours: dict[int, dict]) -> dict[int, dict]:
    """The unit's hours (hours_from_stats) as the meters the card's Energy tab reads (energy_table.ENERGY): the heat to
    the house, the electricity for heating and, with the standby, all the outdoor units took. A Quatt makes no hot
    water and has no indoor unit, so those stay out."""
    return {t: {"heat": h["q"], "elec": h["e"], "elec_total": round(h["e"] + h.get("standby_e", 0.0), 4)}
            for t, h in hours.items()}


def merge_hours(have: dict[int, dict], new: dict[int, dict]) -> None:
    """Add hours from the statistics to the ones kept, field by field; what Roost counted itself stays."""
    for t, v in new.items():
        have.setdefault(t, {}).update(v)


class LiveHour:
    """Seconds per state in the current hour, counted from the CIC (more exact than the estimate from statistics)."""

    def __init__(self) -> None:
        self.hour: int | None = None
        self.heating_s = 0.0
        self.boiler_s = 0.0
        self.seen_s = 0.0

    def state(self) -> list:
        """The hour in progress, saved so a restart within it goes on counting (see quatt_sync.QuattSync.stored)."""
        return [self.hour, round(self.heating_s), round(self.boiler_s), round(self.seen_s)]

    def restore(self, d: list | None) -> None:
        if not d or len(d) != 4 or d[0] is None:
            return
        self.hour, self.heating_s, self.boiler_s, self.seen_s = int(d[0]), float(d[1]), float(d[2]), float(d[3])

    def feed(self, t: float, dt: float, state: str | None) -> tuple[int, dict] | None:
        """One tick: dt seconds in `state`. Returns (hour ts, fields) when an hour closed with most of it seen."""
        hour = int(t // 3600 * 3600)
        closed = None
        if self.hour is not None and hour != self.hour:
            if self.seen_s >= 3000:
                closed = (self.hour, {"heating_s_live": round(min(3600.0, self.heating_s * 3600 / self.seen_s)),
                                      **({"boiler_s": round(self.boiler_s * 3600 / self.seen_s)} if self.boiler_s else {})})
            self.heating_s = self.boiler_s = self.seen_s = 0.0
        self.hour = hour
        if state is not None and dt > 0:
            self.seen_s += dt
            if state == "heating":
                self.heating_s += dt
            elif state == "boiler":
                self.boiler_s += dt
        return closed


RATED_BIN = 2.0              # °C per outdoor bin for the maximum-output line
RATED_MIN_BINS = 4           # bins with enough hours needed to draw it
RATED_MIN_HOURS = 5
RATED_FIT_MAX = 10.0         # °C: the line is fitted where the house heats; milder the rating flattens off (the cap)
RATED_FLOOR_T = -20.0        # °C: below the coldest hours seen the line may go on down to here


def rated_total(hp1: float | None, hp2: float | None, n_units: int) -> float | None:
    """What all outdoor units can give together (kW): both rated, else the first one's times the number of units (they
    are the same unit, and a sensor of the second may be disabled)."""
    if hp1 is None or hp1 <= 0:
        return None
    if hp2 is not None and hp2 > 0 and n_units >= 2:
        return hp1 + hp2
    return hp1 * max(1, n_units)


def pmax_line(samples: list[tuple[float, float]]) -> tuple[float, float, float, float] | None:
    """(outdoor °C, kW the units can give) per hour -> the maximum-output line (a, b, lo, hi): pmax = a + b · T_out,
    clamped to [lo, hi]. Fitted to the median of each outdoor bin (so a few odd hours do not tilt it), over the heating
    range; hi is the rating in mild weather, lo lets the line go on down below the coldest hours seen. None when the
    hours cover too few temperatures."""
    bins: dict[int, list[float]] = {}
    for t, kw in samples:
        if kw is not None and kw > 0 and -30.0 < t < 40.0:
            bins.setdefault(int(t // RATED_BIN), []).append(kw)
    pts = []
    for bin_, v in bins.items():
        if len(v) >= RATED_MIN_HOURS:
            v.sort()
            pts.append(((bin_ + 0.5) * RATED_BIN, v[len(v) // 2]))
    if len(pts) < RATED_MIN_BINS:
        return None
    ys = [y for _, y in pts]
    cold = [p for p in pts if p[0] <= RATED_FIT_MAX]
    if len(cold) >= RATED_MIN_BINS:
        pts = cold                                           # steep in the cold, flat in mild weather: fit the cold part
    n = len(pts)
    mx, my = sum(x for x, _ in pts) / n, sum(y for _, y in pts) / n
    sxx = sum((x - mx) ** 2 for x, _ in pts)
    b = sum((x - mx) * (y - my) for x, y in pts) / sxx if sxx > 0 else 0.0
    b = max(0.0, b)                                          # never less at a milder temperature
    a = my - b * mx
    lo = max(0.5 * min(ys), a + b * RATED_FLOOR_T)          # colder than seen: on down the line, within reason
    return round(a, 2), round(b, 3), round(min(lo, min(ys)), 2), round(max(ys), 2)

"""A Quatt heat pump, Home Assistant's side: which entities of the Quatt integration to read, the electricity it takes
(it has no energy meter: its power counted up), the seconds per state Roost counts itself, the import from Home
Assistant's long-term statistics (quatt.hours_from_stats), the nightly refresh and the heating curve advice. The pure
part is in quatt.py.

QuattSync is held by RoostManager as `wh` in place of WeheatSync (weheat_sync.py), with the same methods. The unit's
hours and the import's progress are kept in the same bundle (core/weheat.py, `host.weheat`); a Quatt has no login, no
settings to read and no fixed data from a cloud."""
from __future__ import annotations

import logging
import traceback
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any

from homeassistant.components.recorder import get_instance, statistics
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from . import check, curve, history, quatt
from .const import CONF_HEAT_PUMP, CONF_IMPORT_ON_SETUP, WEHEAT_IMPORT_DAYS
from .core import weheat as cweheat
from .util import num as _f
from .weheat_sync import WeheatHost

_LOGGER = logging.getLogger(f"{__package__}.manager")   # the name the runtime logs under (log settings, bug reports)

STAT_UNITS = {"power": "kW", "temperature": "°C"}      # statistics converted to these, whatever the sensors use
IMPORT_CHUNK_DAYS = 31
HIST_KEY = "pump"                                       # the unit's hours in the history store
TICK_MAX_S = 600                                        # a gap longer than this between ticks counts nothing


def _now_iso() -> str:
    return dt_util.now().isoformat(timespec="seconds")


class QuattSync:
    # the repair notices whose text names the Weheat app: Quatt's own (strings.json, issues)
    ISSUE_TEXTS = {"not_following": "not_following_quatt", "no_lever": "no_lever_quatt", "weheat_missing": "quatt_missing"}

    def __init__(self, host: WeheatHost) -> None:
        self.host = host
        self.importing = False
        self.info: dict = {}                    # the unit as the Quatt entities show it (outdoor units, boiler, standby)
        self.live = quatt.LiveHour()            # seconds per state in this hour, counted from the CIC
        self.live_hours: dict[int, dict] = {}   # the hours Roost counted itself, the last days
        self.elec_kwh = 0.0                     # the heating electricity counted up from the power (its own meter)
        self._elec_at: float | None = None
        self._live_at: float | None = None

    # ------------------------------------------------------------ the entities, the meters, the store
    def resolve(self) -> tuple[dict[str, str], str | None]:
        """The Quatt integration's entities by role (quatt.QUATT), from the config entry of the chosen CIC device, and
        the heat pump's name (a Duo when it has two outdoor units)."""
        h = self.host
        dev_id = h.conf.get(CONF_HEAT_PUMP)
        dev = dr.async_get(h.hass).async_get(dev_id) if dev_id else None
        if dev is None:
            return {}, None
        reg = er.async_get(h.hass)
        found: list[tuple[str | None, str]] = []
        for entry_id in quatt.device_entry_ids(dev):
            found += [(e.unique_id, e.entity_id) for e in er.async_entries_for_config_entry(reg, entry_id)
                      if e.platform == "quatt" and not e.disabled_by]
        ent = quatt.resolve(found)
        n = quatt.units(ent, h.read.num(ent.get("units")))
        model = getattr(dev, "model", None)
        return ent, "Quatt Duo" if n >= 2 else (model if model and model != "—" else "Quatt")

    def found(self) -> bool:
        return quatt.is_quatt(self.host.ent)

    def pump_state(self) -> str | None:
        """The CIC's state in Roost's words (quatt.pump_state): heating only while the outdoor units run."""
        h = self.host
        st = h.read.state(h.ent.get("state"))
        return quatt.pump_state(st.state if st else None, h.read.kw(h.ent.get("power_in")))

    def elec_parts(self, t: float) -> list[float | None]:
        """The unit's electricity as a meter (core/meters.count_cost): the power counted up while it heats, as a heat
        pump's own meter for heating counts it (not the standby in between). A power reading that is briefly
        unavailable adds nothing; no power entity: no meter."""
        h = self.host
        if not h.ent.get("power_in"):
            return []
        kw = h.read.kw(h.ent.get("power_in")) if self.pump_state() == "heating" else None
        if kw is not None and self._elec_at is not None and 0 < t - self._elec_at <= TICK_MAX_S:
            self.elec_kwh += max(0.0, kw) * (t - self._elec_at) / 3600
        if t != self._elec_at:
            self._elec_at = t
        return [round(self.elec_kwh, 6)]

    def track(self, t: float) -> None:
        """Each tick: the seconds the unit heats in this hour (more exact than the estimate from the statistics)."""
        h = self.host
        dt = min(float(TICK_MAX_S), max(0.0, t - self._live_at)) if self._live_at is not None else 0.0
        self._live_at = t
        state = self.pump_state()
        if state == "boiler" and (h.read.kw(h.ent.get("boiler_power")) or 0.0) <= quatt.BOILER_KW:
            state = "standby"           # the CIC asks for a boiler that gives no heat (none there, or removed): not a hybrid
        closed = self.live.feed(t, dt, state)
        if closed:
            ts, fields = closed
            self.merge({ts: fields})
            self.live_hours.setdefault(ts, {}).update(fields)

    def restore(self, data: dict, hist: dict, events: Any) -> cweheat.Weheat:
        """Back after a restart. The hours Roost counted itself are kept in the small store too (saved all the time; the
        history file only by the import and at night)."""
        self.info = data.get("quatt_info") or {}
        self.live_hours = {int(k): v for k, v in (data.get("live_hours") or {}).items()}
        self.live.restore(data.get("quatt_live"))
        self.elec_kwh = float(data.get("quatt_elec_kwh") or 0.0)
        hours = {int(k): v for k, v in (hist.get(HIST_KEY) or {}).items()}
        quatt.merge_hours(hours, self.live_hours)
        return cweheat.Weheat(hours=hours, settings={"control": "opentherm"}, import_info=data.get("import", {}),
                              boiler_hours=history.boiler_hours(hours))

    def stored(self) -> dict:
        cut = dt_util.utcnow().timestamp() - quatt.LIVE_KEEP_DAYS * 86400
        return {"import": self.host.weheat.import_info, "quatt_info": self.info, "quatt_live": self.live.state(),
                "quatt_elec_kwh": round(self.elec_kwh, 6),
                "live_hours": {str(k): v for k, v in self.live_hours.items() if k > cut}}

    def stored_history(self) -> dict:
        return {HIST_KEY: {str(k): v for k, v in self.host.weheat.hours.items()}}

    def merge(self, rows: dict[int, dict]) -> None:
        """Hours from the statistics added to the ones kept, field by field: what Roost counted itself stays."""
        self.host.weheat = cweheat.merge(self.host.weheat, rows)

    def _set(self, **changes: Any) -> None:
        self.host.weheat = replace(self.host.weheat, **changes)

    # ------------------------------------------------------------ the first run
    def check_login(self) -> None:
        """No login: Roost reads the Quatt integration's entities and Home Assistant's statistics."""

    def login(self) -> tuple[str | None, str | None]:
        """No cloud to ask (the card's control method comes from Weheat only)."""
        return None, None

    def ask_login(self, why: str) -> None:
        """Nothing to log in to."""

    async def async_first_pump_info(self) -> None:
        await self.async_pump_info()

    def start_import(self) -> bool:
        """The import to start after the first run. False: none."""
        h = self.host
        info = h.weheat.import_info
        if h.conf.get(CONF_IMPORT_ON_SETUP) and not info.get("done"):
            h.spawn(self.async_import(WEHEAT_IMPORT_DAYS), "import from the statistics")
        elif info.get("done") and info.get("version", 1) < quatt.IMPORT_VERSION:
            # imported by an older version that read the statistics differently: read them again (seconds)
            h.spawn(self.async_import(WEHEAT_IMPORT_DAYS), "import from the statistics (newer version)")
        else:
            return False
        return True

    # ------------------------------------------------------------ the unit
    async def async_pump_info(self) -> None:
        """What Roost knows of the unit from the Quatt entities: the number of outdoor units, a gas boiler."""
        h = self.host
        was = cweheat.hybrid(h.weheat)
        n = quatt.units(h.ent, h.read.num(h.ent.get("units")))
        self.info = {**self.info, "units": n, "boiler_entity": bool(h.ent.get("boiler_power")), "at": _now_iso()}
        if cweheat.hybrid(h.weheat) != was:
            h.event("hybrid", hybrid=cweheat.hybrid(h.weheat), hours=h.weheat.boiler_hours)

    # ------------------------------------------------------------ history from the statistics
    async def _async_stats_hours(self, start: datetime, end: datetime, measure_standby: bool = True) -> dict[int, dict]:
        """The unit's hours in [start, end) from Home Assistant's long-term statistics of the Quatt entities.
        measure_standby: measure the units' standby from these hours and keep it (the import; not a quick read)."""
        h = self.host
        ids = {role: h.ent[role] for role in quatt.STAT_ROLES if h.ent.get(role)}
        if not ids:
            return {}
        types = {t for role in ids for t in quatt.STAT_ROLES[role]}
        raw = await get_instance(h.hass).async_add_executor_job(
            statistics.statistics_during_period, h.hass, start, end, set(ids.values()), "hour", STAT_UNITS, types)
        by_role: dict[str, dict[int, dict]] = {}
        for role, eid in ids.items():
            rows = {}
            for r in raw.get(eid, []):
                s = r["start"]
                ts = int(s.timestamp() if isinstance(s, datetime) else float(s))
                rows[ts] = {k: _f(r.get(k)) for k in ("mean", "min", "max")}
            by_role[role] = rows
        # the units' standby: measured where enough idle hours are in the window, else as measured before
        sb = quatt.standby_kw(by_role.get("power_in") or {}) if measure_standby else None
        if sb is not None:
            self.info["standby_kw"] = sb
        return quatt.hours_from_stats(by_role, {"power_in": 1.0, "power_out": 1.0, "boiler_power": 1.0},
                                      standby=sb if sb is not None else self.info.get("standby_kw", 0.0))

    async def async_energy_hours(self, start: datetime, end: datetime) -> dict[int, dict]:
        """The card's Energy tab (energy_ws.py): a Quatt has no energy meters, so its hours come from the power
        statistics, counted as the import counts them (quatt.energy_hours)."""
        return quatt.energy_hours(await self._async_stats_hours(start, end, measure_standby=False))

    def import_progress(self) -> tuple[int, int, datetime | None]:
        """A running import: months in, months in all, expected end (local time)."""
        i = self.host.weheat.import_info
        if not self.importing:
            return i.get("months_done", i.get("months", 0)), i.get("months", 0), None
        end = check.import_done_at(i, dt_util.now().timestamp())
        return i.get("months_done", 0), i.get("months", 0), dt_util.as_local(datetime.fromtimestamp(end, tz=timezone.utc))

    async def async_import(self, days: int = WEHEAT_IMPORT_DAYS, logs_only: bool = False) -> None:
        """Read the heat pump's history from Home Assistant's long-term statistics (newest month first), then learn.
        logs_only: for the same call as Weheat's; the statistics are read whole either way (seconds)."""
        h = self.host
        if self.importing:
            return
        if not quatt.is_quatt(h.ent):
            h._resolve_pump()
        if not quatt.is_quatt(h.ent):
            self._set(import_info={"status": "no Quatt heat pump found"})
            h._notify()
            return
        self.importing = True
        end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        start = end - timedelta(days=days)
        months = max(1, -(-days // IMPORT_CHUNK_DAYS))
        self._set(import_info={"status": "importing", "from": start.isoformat(), "to": end.isoformat(), "months_done": 0,
                               "months": months, "hours": 0, "month_s": check.ETA_MONTH_STATS_S, "at": _now_iso()})
        h._notify()
        try:
            hi = end
            while hi > start:
                lo = max(start, hi - timedelta(days=IMPORT_CHUNK_DAYS))
                rows = await self._async_stats_hours(lo, hi)
                self.merge(rows)
                info = h.weheat.import_info
                self._set(import_info={**info, "months_done": info["months_done"] + 1, "hours": info["hours"] + len(rows),
                                       "at": _now_iso()})
                h._notify()
                hi = lo
            await h._async_save_history()
            hours, info = h.weheat.hours, h.weheat.import_info
            first = min(hours) if hours else None
            h.event("import", hours=info["hours"], months=info["months_done"])
            self._set(import_info={"status": "done", "done": True, "version": quatt.IMPORT_VERSION, "hours": info["hours"],
                                   "months": info["months_done"],
                                   "from": first and datetime.fromtimestamp(first, tz=timezone.utc).isoformat(),
                                   "to": info["to"], "at": _now_iso()})
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("Roost: import from the statistics failed")
            self._set(import_info={**h.weheat.import_info, "status": f"failed: {err}"})
            h.event("error", where="import", error=repr(err)[:200], trace=traceback.format_exc(limit=4)[-800:])
        finally:
            self.importing = False
        await h.async_save()
        if h.weheat.import_info.get("done"):
            await self._async_rated_pmax()
            await h.learner.async_learn()
        h._notify()

    async def async_refresh(self) -> None:
        """The hours since the last import, from the statistics (nightly, before learning)."""
        h = self.host
        await self.async_pump_info()
        await self._async_rated_pmax()
        w = h.weheat
        if not w.import_info.get("done") or self.importing or not quatt.is_quatt(h.ent):
            return
        end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        # from the newest hour the statistics filled: an hour Roost counted itself has only its seconds (and is always
        # the last hour), so it does not count (28-12-2026: the refresh read the last 3 hours only, every night)
        filled = [t for t, v in w.hours.items() if "q" in v]
        last = max(filled) if filled else end.timestamp() - 30 * 86400
        start = max(end - timedelta(days=30), datetime.fromtimestamp(last - 3 * 3600, tz=timezone.utc))
        try:
            rows = await self._async_stats_hours(start, end)
        except Exception as err:  # noqa: BLE001 - learn with what there is
            _LOGGER.debug("Roost: refresh from the statistics skipped: %s", err)
            return
        self.merge(rows)
        h.event("refresh", hours=len(rows))
        await h._async_save_history()

    async def async_curve(self, rows: list) -> None:
        """The flow temperature the house needs per outdoor temperature (nightly, after learning): a Quatt has no
        heating curve of its own to set, the advice is for the thermostat's water temperature. Kept as it was when
        there is too little data."""
        h = self.host
        hours = h.weheat.hours
        adv = await h.hass.async_add_executor_job(curve.advise, rows, curve.flows_from_hours(hours),
                                                  curve.emitter_profile(h.conf)[1], h.settings().comfort,
                                                  h.pump.q_min or 0.0, curve.QUATT_X, curve.opentherm_from_hours(hours))
        if adv is not None:
            h.curve_advice = adv

    async def _async_rated_pmax(self, days: int = 365) -> None:
        """The maximum output line from what Quatt rates the outdoor units at (ratedPower, remote API) against the outdoor
        temperature, from the statistics: what the units can give, not the most the house ever asked of them. Learning
        still raises it when whole hours give more. Kept as it was without the rated power (local API only)."""
        h = self.host
        if not h.ent.get("rated_hp1") or not h.ent.get("outdoor"):
            return
        ids = {r: h.ent[r] for r in ("rated_hp1", "rated_hp2", "outdoor") if h.ent.get(r)}
        end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        try:
            raw = await get_instance(h.hass).async_add_executor_job(
                statistics.statistics_during_period, h.hass, end - timedelta(days=days), end, set(ids.values()), "hour",
                STAT_UNITS, {"mean"})
        except Exception as err:  # noqa: BLE001 - keep the line there is
            _LOGGER.debug("Roost: rated power not read: %s", err)
            return
        by = {r: {(s["start"].timestamp() if isinstance(s["start"], datetime) else float(s["start"])): _f(s.get("mean"))
                  for s in raw.get(eid, [])} for r, eid in ids.items()}
        n = quatt.units(h.ent, h.read.num(h.ent.get("units")))
        samples = [(t_out, quatt.rated_total(by["rated_hp1"].get(t), by.get("rated_hp2", {}).get(t), n))
                   for t, t_out in by["outdoor"].items() if t_out is not None]
        line = await h.hass.async_add_executor_job(quatt.pmax_line, samples)
        if line is None:
            return
        p = h.pump
        old = (p.pmax_a, p.pmax_b, p.pmax_lo, p.pmax_hi)
        p.pmax_a, p.pmax_b, p.pmax_lo, p.pmax_hi = line
        self.info["pmax_rated"] = list(line)
        if tuple(line) != old:
            h.event("pmax_rated", line=list(line), was=list(old), units=n)

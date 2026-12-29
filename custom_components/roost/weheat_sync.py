"""A Weheat heat pump, Home Assistant's side: the Weheat integration's entities and meters, Roost's Weheat login and
the heat pump's history (the import in months, the nightly refresh), the unit's settings and fixed data, the heating
curve advice. What is kept and how is in core/weheat.py.

WeheatSync (held by RoostManager as `wh`; for a Quatt QuattSync in its place, quatt_sync.py, with the same methods)
reaches the rest of Roost only through WeheatHost: the Weheat bundle (read and replaced, never held over an await),
events, notices, saving, learning."""
from __future__ import annotations

import logging
import time
import traceback
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from . import check, curve, history
from .const import CONF_HEAT_PUMP, CONF_IMPORT_ON_SETUP, WEHEAT, WEHEAT_IMPORT_DAYS
from .core import weheat as cweheat
from .mgr_common import WEHEAT_FIELDS
from .weheat_api import (
    WeheatLoginNeeded,
    WeheatUnavailable,
    async_fetch_history,
    async_fetch_months,
    async_pump_info,
    async_settings,
    heat_pump_id,
)

_LOGGER = logging.getLogger(f"{__package__}.manager")   # the name it always had (log settings, bug reports)


class WeheatHost(Protocol):
    """What the Weheat side needs of the manager: no more."""
    hass: Any
    entry: Any
    weheat: cweheat.Weheat                   # read and replaced
    ent: dict[str, str]                      # the unit's entities by role (from resolve)
    read: Any                                # entity states as numbers (reader.py)
    card: Any                                # card.login_refused(t): Weheat refused the login
    care: Any                                # care.notify_user
    curve_advice: Any                        # written: the heating curve advice

    @property
    def conf(self) -> dict: ...
    @property
    def pump(self) -> Any: ...
    def settings(self) -> Any: ...
    def event(self, kind: str, **data: Any) -> None: ...
    def spawn(self, coro, name: str, background: bool = True) -> Any: ...
    def _notify(self) -> None: ...
    def _resolve_pump(self) -> None: ...
    async def async_save(self) -> None: ...
    async def _async_save_history(self) -> None: ...
    learner: Any                             # learner.async_learn


def _now_iso() -> str:
    return dt_util.now().isoformat(timespec="seconds")


class WeheatSync:
    ISSUE_TEXTS: dict[str, str] = {}        # a repair notice's text when not its own key (QuattSync: Quatt's words)

    def __init__(self, host: WeheatHost) -> None:
        self.host = host
        self.importing = False

    # ------------------------------------------------------------ the entities, the meters, the store
    def resolve(self) -> tuple[dict[str, str], str | None]:
        """The Weheat integration's entities of the chosen heat pump by role (const.WEHEAT, by their translation_key),
        and the heat pump's name."""
        h = self.host
        reg = er.async_get(h.hass)
        dev_id = h.conf.get(CONF_HEAT_PUMP)
        dev = dr.async_get(h.hass).async_get(dev_id) if dev_id else None
        # a child device (a sub-device of a device) has no model of its own: getattr gives what DeviceEntry would
        name = getattr(dev, "model", None) or dev.name if dev else None
        by_key = {e.translation_key: e.entity_id for e in er.async_entries_for_device(reg, dev_id, include_disabled_entities=False)} if dev_id else {}
        return {role: by_key[key] for role, key in WEHEAT.items() if key in by_key}, name

    def found(self) -> bool:
        """The heat pump's entities are there (else a repair notice)."""
        return bool(self.host.ent)

    def pump_state(self) -> str | None:
        """The unit's state as the Weheat integration gives it (Roost's words are Weheat's)."""
        st = self.host.read.state(self.host.ent.get("state"))
        return st.state if st else None

    def elec_parts(self, t: float) -> list[float | None]:
        """The readings of each electricity meter of the unit (core/meters.count_cost)."""
        h = self.host
        return [h.read.num(h.ent.get(k)) for k in ("elec", "elec_defrost") if h.ent.get(k)]

    def track(self, t: float) -> None:
        """Each tick: nothing to count of its own (Weheat's logs have the seconds per state)."""

    def restore(self, data: dict, hist: dict, events: Any) -> cweheat.Weheat:
        return cweheat.Weheat.restore(data, hist, events)

    def stored(self) -> dict:
        return self.host.weheat.stored()

    def stored_history(self) -> dict:
        return self.host.weheat.stored_history()

    # ------------------------------------------------------------ the first run
    def check_login(self) -> None:
        if not self.host.entry.data.get("token"):
            self.ask_login("not logged in to Weheat yet")     # installed before 0.5.3, or setup without a login

    async def async_first_pump_info(self) -> None:
        if not self.host.weheat.pump:
            await self.async_pump_info()

    def start_import(self) -> bool:
        """The import to start (or carry on with) after the first run. False: none."""
        h = self.host
        info = h.weheat.import_info
        if not info.get("done") and info.get("oldest"):
            # an import in months was cut off by a restart: carry on with the older months
            h.spawn(self.async_import(WEHEAT_IMPORT_DAYS), "weheat import (resumed)")
        elif info.get("done") and info.get("fields", 1) < WEHEAT_FIELDS:
            # imported by an older version: read the hourly logs again for the newer fields (setpoint, flow
            # temperature); the energy per hour is there already
            h.spawn(self.async_import(WEHEAT_IMPORT_DAYS, logs_only=True), "weheat import (new fields)")
        elif h.conf.get(CONF_IMPORT_ON_SETUP) and not info.get("done"):
            h.spawn(self.async_import(WEHEAT_IMPORT_DAYS), "weheat import")
        else:
            return False
        return True

    # ------------------------------------------------------------ the Weheat login and history

    def login(self) -> tuple[str | None, str | None]:
        """(Weheat heat pump id, config entry whose login reads the API: Roost's own)."""
        h = self.host
        pump, _ = heat_pump_id(h.hass, h.conf.get(CONF_HEAT_PUMP))
        return pump, h.entry.entry_id

    def ask_login(self, why: str) -> None:
        """No Weheat login, or Weheat refused it: Home Assistant shows 'Reconfigure / re-authenticate' for Roost."""
        h = self.host
        h.event("login_needed", why=why[:200])
        h.card.login_refused(time.time())
        h.care.notify_user("login")
        h.entry.async_start_reauth(h.hass)

    def merge(self, rows: dict[int, dict]) -> None:
        self.host.weheat = cweheat.merge(self.host.weheat, rows)

    def import_progress(self) -> tuple[int, int, datetime | None]:
        """A running Weheat import: months in, months in all, expected end (local time)."""
        i = self.host.weheat.import_info
        if not self.importing:
            return i.get("months_done", i.get("months", 0)), i.get("months", 0), None
        end = check.import_done_at(i, dt_util.now().timestamp(), logs_only=bool(i.get("logs_only")))
        return i.get("months_done", 0), i.get("months", 0), dt_util.as_local(datetime.fromtimestamp(end, tz=timezone.utc))

    def _set(self, **changes: Any) -> None:
        self.host.weheat = replace(self.host.weheat, **changes)

    async def async_energy_hours(self, start: datetime, end: datetime) -> dict[int, dict]:
        """Hours for the card's Energy tab beyond the meters' own statistics (energy_ws.py): none, a Weheat's meters
        have statistics of their own."""
        return {}

    async def async_refresh(self) -> None:
        """The hours since the last import, from Weheat (read-only), so learning and the self-check use the unit's own
        meters and states. Skipped quietly when the Weheat login is not available."""
        h = self.host
        pump, weheat_entry = self.login()
        if not pump or not weheat_entry:
            return
        got = await async_settings(h.hass, weheat_entry, pump)          # how it is controlled, its heating curve
        if got is not None:
            self._set(settings={**got, "at": _now_iso()})
        await self.async_pump_info()
        w = h.weheat
        if not w.import_info.get("done") or not w.hours or self.importing:
            return
        end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        start = max(end - timedelta(days=30), datetime.fromtimestamp(max(w.hours) - 3 * 3600, tz=timezone.utc))
        try:
            logs, energy, calls = await async_fetch_history(h.hass, weheat_entry, pump, start, end,
                                                            note=lambda **k: h.event("weheat_call", **k),
                                                            last_calls=w.last)
            h.event("weheat_refresh", calls=calls, hours=len(logs))
        except WeheatLoginNeeded as err:
            self.ask_login(str(err))
            return
        except Exception as err:  # noqa: BLE001 - learn with what there is
            _LOGGER.debug("Roost: Weheat refresh skipped: %s", err)
            return
        self.merge(history.weheat_hours(logs, energy))
        await h._async_save_history()

    async def async_pump_info(self) -> None:
        """The unit's fixed data from Weheat (model, gas boiler, hot water tank); kept as it was when Weheat does not
        answer."""
        h = self.host
        pump, weheat_entry = self.login()
        if not pump or not weheat_entry:
            return
        got = await async_pump_info(h.hass, weheat_entry, pump)
        if got is not None:
            was = cweheat.hybrid(h.weheat)
            self._set(pump={**got, "at": _now_iso()})
            if cweheat.hybrid(h.weheat) != was:
                h.event("hybrid", hybrid=cweheat.hybrid(h.weheat), boiler_type=got.get("boiler_type"), hours=h.weheat.boiler_hours)

    async def async_import(self, days: int = WEHEAT_IMPORT_DAYS, logs_only: bool = False) -> None:
        """Read the heat pump's history from Weheat (read-only), then learn. logs_only: the hours are there already
        (with their energy), only fields of the hourly logs are new: no energy logs, so a year takes half an hour
        instead of hours."""
        h = self.host
        if self.importing:
            return
        pump, weheat_entry = self.login()
        if not pump or not weheat_entry:
            self._set(import_info={"status": "no Weheat heat pump found"})
            return
        self.importing = True
        w = h.weheat
        plan = cweheat.plan_import(w.import_info, w.hours, days, logs_only,
                                   dt_util.utcnow().replace(minute=0, second=0, microsecond=0), WEHEAT_FIELDS)
        self._set(import_info=plan.info)
        h._notify()
        learned_once = plan.resumed

        async def on_month(logs: list, energy: list, oldest: datetime) -> None:
            nonlocal learned_once
            rows = history.weheat_hours(logs, energy)
            self.merge(rows)
            await h._async_save_history()
            self._set(import_info=cweheat.month_done(h.weheat.import_info, oldest, len(rows), _now_iso()))
            await h.async_save()                 # a restart carries on from here
            h._notify()
            if not learned_once:                    # the newest month is in: learn from it now, the rest follows
                learned_once = True
                h.spawn(h.learner.async_learn(), "learning after the first month")
        try:
            calls = await async_fetch_months(h.hass, weheat_entry, pump, plan.start, plan.end, on_month,
                                             lambda **k: h.event("weheat_call", **k), w.last,
                                             energy_logs=not plan.logs_only)
            info, hours = h.weheat.import_info, h.weheat.hours
            first = min(hours) if hours else None
            h.event("import", hours=info["hours"], calls=calls, months=info["months_done"])
            self._set(import_info=cweheat.import_done(info, calls, WEHEAT_FIELDS, _now_iso(),
                                                      first and datetime.fromtimestamp(first, tz=timezone.utc).isoformat()))
        except WeheatUnavailable as err:
            # keeps how far it got
            self._set(import_info={**h.weheat.import_info, "status": f"waiting for the Weheat login ({err})"})
            h.event("import_waiting", error=str(err)[:200])
            if isinstance(err, WeheatLoginNeeded):
                self.ask_login(str(err))
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("Roost: Weheat import failed")
            self._set(import_info={**h.weheat.import_info, "status": f"failed: {err}"})
            h.event("error", where="import", error=repr(err)[:200], trace=traceback.format_exc(limit=4)[-800:])
        finally:
            self.importing = False
        await h.async_save()
        if h.weheat.import_info.get("done"):
            await h.learner.async_learn()
        h._notify()

    async def async_curve(self, rows: list) -> None:
        """The heating curve advice from the house's heat loss, the emitters and the unit's flow temperatures (nightly,
        after learning). Kept as it was when there is too little data."""
        h = self.host
        if not h.weheat.settings:                    # not asked yet (first night after an update): ask now
            pump, weheat_entry = self.login()
            got = await async_settings(h.hass, weheat_entry, pump) if pump and weheat_entry else None
            if got is not None:
                self._set(settings={**got, "at": _now_iso()})
        hours = h.weheat.hours
        flows = curve.flows_from_hours(hours)
        adv = await h.hass.async_add_executor_job(curve.advise, rows, flows, curve.emitter_profile(h.conf)[1],
                                                  h.settings().comfort, h.pump.q_min or 0.0, curve.WEHEAT_X,
                                                  curve.opentherm_from_hours(hours))
        if adv is not None:
            h.curve_advice = adv

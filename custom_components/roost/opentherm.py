"""OpenTherm steering: from the planned heat output to a flow temperature for an OpenTherm master. Pure Python.

Roost asks the heat pump for a flow temperature through an OpenTherm master in Home Assistant (first: the elvinhome
THRM ONE with its own firmware). The master is the safety layer: it keeps limits, a soft start and a minimum run and
off time, and falls back to its own heating curve when Roost stops writing. The agreement with the master:

- Roost writes the flow setpoint (a `number`) at least every LEASE_S, also when the value is the same; 0 = no heat
  demand. A master that hears nothing for its command timeout (THRM ONE: 15 min) takes over on its heating curve.
- Roost watches the master's state (a `sensor`): anything but the "steered by Home Assistant" value while Roost
  steers is a notice.
- Roost sets the master's control mode (a `select`) to Home Assistant when it starts steering and back to the heating
  curve when it stops.

What the plan chose is a heat output per hour (planner.plan_ot). The flow that gives it comes from the emitter
(curve.py: Q = k · (flow − room)^n). Two things correct that within the hour:

- **heat feedback**: the heat the unit makes (its power_output) against the level planned; the flow moves by 0.5 °C
  at most every TRIM_EVERY_S, at most ±TRIM_MAX, not in the first TRIM_AFTER_S after a start (the start peak);
- **k learned**: the heat measured at the flow measured slowly corrects the emitter's k (k_factor), so the trim goes
  back towards zero and the next hours start closer.

Rules from measurements on a Weheat P80 (20-11-2026):
- it cannot run below ~2.8 kW (900 rpm). Asked for a flow it cannot keep that low, the flow overshoots, the unit
  stops itself and then rests ~60 min. So while it runs Roost never asks below the flow of the lowest output, and on
  the lowest level, once running steadily, GUARD below the flow it makes: it settles at its own lowest speed (long and
  low), whatever that is for this make, and Roost learns that output (otlearn.py);
- the first 15-20 min after a start are expensive: on only at the turn of the hour (unless the room is below its hard
  minimum), never off within MIN_RUN_S of a start (the master would keep it running anyway), and not off when the
  plan heats again the next hour (a stop costs the master's minimum off time and the unit's rest: an hour).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .reasons import Reason
from .util import fill

LEASE_S = 240            # write at least this often (the agreement says 5 min; a tick is 2 min)
TRIM_EVERY_S = 600
TRIM_AFTER_S = 1200
TRIM_MAX = 2.0
TRIM_DEADBAND = 0.4      # kW: heat this close to the level planned is right
GUARD = 0.5              # °C: on the lowest level, at most this below the flow the unit makes
MIN_RUN_S = 1800
MIN_OFF_S = 3600.0          # the master's minimum off time when it does not say (THRM ONE: 60 min)
BRIDGE_GRACE_S = 900       # a stop this much short of the off time is still made: the restart comes at most this late
K_RATE = 0.03            # share per tick the emitter's k moves towards what is measured
K_LIMITS = (0.6, 1.6)
URGENT_K = 0.3           # room this far below its hard minimum: start at once (also when the plan says off)
NO_PLAN_S = 3600         # without a plan or a room reading this long: stop writing, the master falls back
LOW_FLOOR = 0.6          # lowest level: never below the flow of this share of q_min (a stale or odd flow reading)
LOW_BAND = 1.0           # kW: on the lowest level the unit is at its own lowest output while it makes at most this more
UPSET_KW = (0.3, 1.5)    # kW: heat below the first (a defrost), or more than the second above the level with its flow
                         # above the flow asked (it speeds up on its own): no trim, no learning of k, no following up
SETTLE_S = 900           # after such an upset, this long before the heat and flow count again
WINDUP = 1.0             # °C: the flow asked is this far from the flow made: the unit has not caught up, trim no further
DEFAULT_K, DEFAULT_N = 0.3, 1.1     # floor heating, ~2.8 kW at 10 °C flow above the room (author's P80, 20-11)
MAX_DT = 5.0             # K: the flow asked at most this far above the return (0 = no limit). 18-12-2026 17:29: comfort
                         # up 0.4 K, the plan 6.6 kW, its flow 40 °C (the limit); the unit made 10.7 kW at ~9 K over a
                         # floor that holds ~2 K at 3.4 kW. The return is the floor's own temperature: asked at most
                         # MAX_DT above it, the flow climbs with the floor instead of jumping to the limit
MCP_RATE = 0.05          # share per tick the heat per K of the water (kW/K = mass flow × c) moves towards what is measured
MCP_LIMITS = (0.3, 5.0)  # kW/K: 0.26-4.3 m³/h; outside: a reading in transit (a start, a defrost), not the water
MCP_DEFAULT = 1.15       # kW/K until measured: ~1.0 m³/h, the lowest a P80 ran (18-12-2026); low = a larger ΔT allowed
MCP_MIN_DT = 2.0         # K: flow - return at least this to learn from (sensors in 0.1 K: ±5 % at 2 K)


@dataclass
class OTSettings:
    q_min: float = 2.8
    min_flow: float = 20.0
    max_flow: float = 40.0
    step: float = 0.5
    min_run_s: float = MIN_RUN_S     # the master's minimum run time (read from it when known)
    min_off_s: float = MIN_OFF_S     # the master's minimum off time (read from it when known)
    k: float = DEFAULT_K
    n: float = DEFAULT_N
    max_dt: float = MAX_DT           # K: flow at most this above the return (0: no limit)


@dataclass
class OTMemory:
    level: float = 0.0               # the level steered now (kW, 0 = off)
    flow: float = 0.0                # the flow asked now (0 = no demand); in shadow mode: what would be asked
    last_write: float | None = None
    ran_at: float | None = None             # the unit was last seen running while asked on ...
    ran_since: float | None = None          # ... and since when, this run
    level_hour: int | None = None    # the hour (epoch h) the level last went on or off
    on_since: float | None = None
    trim: float = 0.0
    trim_at: float | None = None
    k_factor: float = 1.0
    bad_since: float | None = None   # the master's state not "steered by HA" since
    ok_at: float | None = None       # last round with a plan and a room reading
    low_at: float | None = None      # lowest level: when the flow last moved with the unit's own flow
    upset_at: float | None = None    # last defrost or speed-up of its own (UPSET_KW)
    mcp: float | None = None         # kW/K: the heat the water carries per K between flow and return (measured)

    def as_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict | None) -> "OTMemory":
        return fill(cls(), d)


@dataclass
class OTDecision:
    flow: float          # flow asked (°C), 0 = no heat demand
    level: float         # heat output it is meant to give (kW)
    write: bool          # send it now (active mode only)
    why: Reason

    def as_dict(self) -> dict:
        return {"flow": self.flow, "level": self.level, "write": self.write, "why": self.why.as_dict()}


def flow_for(level: float, room: float, k: float, n: float) -> float:
    """The flow that makes `level` kW into a room at `room` °C (EN 442 emitter)."""
    if level <= 0:
        return 0.0
    return room + (level / max(1e-3, k)) ** (1 / n)


def level_for(flow: float, room: float, k: float, n: float) -> float:
    """The heat (kW) emitters give at a flow: the inverse of flow_for (the simulator's house uses it)."""
    return 0.0 if flow <= room else k * (flow - room) ** n


FLOW_HYST = 0.75       # steps the flow worked out must move from the one asked before it is asked anew (same level)


def _round(v: float, step: float) -> float:
    return round(round(v / step) * step, 2)


RUN_GAP_S = 900          # not seen running this long while asked on: it has to start (again); a defrost is shorter
HOLD_AFTER_S = 900       # a run this old holds its flow through a defrost; before it, little heat is just the start
REST_GRACE_S = 600       # asked on this long with the CH bit still off: the unit rests, it is not starting


def decide(now: float, planned: float | None, room: float | None, hard_min: float, mem: OTMemory, cs: OTSettings,
           active: bool, measured_kw: float | None = None, measured_flow: float | None = None, running: bool = False,
           pump_max_flow: float | None = None, paused_min: float | None = None,
           next_level: float | None = None, return_temp: float | None = None, start_now: bool = False,
           resting: bool = False) -> OTDecision:
    """What to ask the master now. planned: the plan's heat output for this hour (kW) or None (no plan).
    measured_kw / measured_flow / running: what the unit does now. pump_max_flow: the highest flow the unit accepts
    (OpenTherm ID 49). paused_min: changed by hand, minutes left. next_level: the plan's level for the next hour (None:
    not known, or off for a reason that must act now, as an open window). return_temp: the water coming back from the
    house now (None: not known, or hot water: then no ΔT limit). Updates mem (also in shadow mode, as if sent)."""
    hour = int(now // 3600)
    if paused_min is not None:
        return OTDecision(mem.flow, mem.level, False, Reason("paused", {"min": round(paused_min)}))
    cold = room is not None and room < hard_min - URGENT_K
    if (planned is None or room is None) and not cold:
        # nothing to go on: keep the last request a while (a plan comes back within minutes), then stop writing so the
        # master falls back on its own heating curve after its command timeout
        keep = mem.ok_at is not None and now - mem.ok_at < NO_PLAN_S
        return OTDecision(mem.flow, mem.level, keep and _lease_due(now, mem, active), Reason("no_plan" if planned is None else "no_room"))
    assert room is not None             # without a room only a cold room (which has one) gets this far
    if planned is not None:
        mem.ok_at = now
    level, why = planned or 0.0, Reason("following")
    if cold and level <= 0:
        level, why = cs.q_min, Reason("urgent")            # below the hard minimum: heat, whatever the plan says
    on, want_on = mem.level > 0, level > 0
    if on != want_on:
        # start_now: "warm up" by hand: the heat now, not at the turn of the hour (18-12-2026: pressed at 20:56,
        # nothing until 21:00, so it seemed to do nothing)
        urgent = want_on and (cold or start_now)
        if not on and not urgent and mem.level_hour == hour:
            level, why = 0.0, Reason("ot_wait_hour")
        elif on and resting and (mem.on_since is None or now - mem.on_since >= REST_GRACE_S):
            pass        # asked on, but the unit rests (its own wait after a stop): a stop costs nothing, no minimum run
                        # or waiting for the hour (18-12-2026 21:15-21:45: 29.5 °C asked while the pump rested). Not
                        # in the first minutes after asking on: a unit needs those to start (its CH bit lags)
        elif on and mem.on_since is not None and now - mem.on_since < cs.min_run_s:
            mins = (cs.min_run_s - (now - mem.on_since)) / 60
            level, why = cs.q_min, Reason("min_run", {"min": round(mins)})
        elif on and next_level is not None and next_level > 0 and 3600 - now % 3600 < cs.min_off_s - BRIDGE_GRACE_S:
            # off only for the rest of this hour and on again the next, with less of the hour left than the master's
            # minimum off time: no stop (21-11-2026 10:58 a 2-minute "off" kept it off till 11:59). A whole planned
            # hour off is made (the planner counted its start and rest; 28-11-2026 17:00 it ran on while the card
            # said off, review 01-12-2026)
            level, why = cs.q_min, Reason("ot_bridge")
        elif on and mem.level_hour == hour and room >= hard_min:
            level, why = cs.q_min, Reason("ot_wait_hour")
        elif urgent:
            why = Reason("urgent") if cold else why
    if (level > 0) != on:
        mem.level_hour = hour
        mem.on_since = now if level > 0 else None
        mem.trim, mem.trim_at = 0.0, None
    elif level > 0 and abs(level - mem.level) > 1e-6:
        mem.trim, mem.trim_at = 0.0, None
    # Has the unit started? Until it runs the ΔT limit would keep it off: 21-12-2026 23:01 a cold floor (return 17) made
    # the request 21.5 °C and the Weheat stood still, while every start before it was asked 28 °C or more and came
    # within minutes. So the usual flow until it runs, the limit from then on
    if level <= 0:
        mem.ran_at = mem.ran_since = None
    elif running:
        if mem.ran_at is None or mem.ran_since is None or now - mem.ran_at > RUN_GAP_S:
            mem.ran_since = now
        mem.ran_at = now
    starting = level > 0 and (mem.ran_at is None or now - mem.ran_at > RUN_GAP_S)
    held = mem.ran_since is not None and now - mem.ran_since >= HOLD_AFTER_S
    # the ΔT limit: the flow at most max_dt above the return, or the ΔT the level itself needs at the water's measured
    # mass flow when that is more (frost: the plan's level is what holds the room, opentherm never starves it); none
    # when the room is below its hard minimum
    dt_cap = None
    if cs.max_dt > 0 and return_temp is not None and not cold:
        dt_cap = return_temp + max(cs.max_dt, level / (mem.mcp or MCP_DEFAULT) if level > 0 else 0.0)
    k = cs.k * mem.k_factor
    if level > 0 and running and measured_kw is not None and (measured_kw < UPSET_KW[0] or (
            measured_kw > max(level, cs.q_min) + UPSET_KW[1] and measured_flow is not None and mem.flow > 0
            and measured_flow > mem.flow + WINDUP)):
        # a defrost (no heat) or the unit speeding up on its own (far more heat, its flow above the flow asked): its
        # heat and flow say nothing about the emitter or the flow asked (21-11-2026: k learned up to 1.37, the trim
        # pushed the flow up). More heat at the flow asked is the emitter's k being off: that is learned
        mem.upset_at = now
    settled = mem.upset_at is None or now - mem.upset_at >= SETTLE_S
    if running and settled and measured_kw is not None and measured_flow is not None and return_temp is not None \
            and mem.on_since is not None and now - mem.on_since >= TRIM_AFTER_S and measured_flow - return_temp >= MCP_MIN_DT:
        # the heat the water carries per K (its mass flow): how much heat a ΔT of max_dt lets through (planner's cap)
        m = measured_kw / (measured_flow - return_temp)
        if MCP_LIMITS[0] <= m <= MCP_LIMITS[1]:
            mem.mcp = round(m if mem.mcp is None else mem.mcp + MCP_RATE * (m - mem.mcp), 3)
    if level > 0 and running and settled and measured_kw is not None and measured_flow is not None \
            and mem.on_since is not None and now - mem.on_since >= TRIM_AFTER_S and measured_flow > room + 1:
        # what the emitter really gives: k moves slowly towards it
        k_seen = measured_kw / (measured_flow - room) ** cs.n
        f = min(K_LIMITS[1], max(K_LIMITS[0], k_seen / cs.k))
        mem.k_factor = round(mem.k_factor + K_RATE * (f - mem.k_factor), 4)
        if level > cs.q_min + 1e-6 and (mem.trim_at is None or now - mem.trim_at >= TRIM_EVERY_S):
            err = measured_kw - level
            # anti-windup: no further up while the unit has not reached the flow asked (or down while it is above it);
            # a gap that keeps growing makes it speed up on its own after ~20 min
            up_ok = mem.flow <= measured_flow + WINDUP and (dt_cap is None or mem.flow < dt_cap - cs.step / 2)
            down_ok = mem.flow >= measured_flow - WINDUP
            if err < -TRIM_DEADBAND and up_ok:
                mem.trim = min(TRIM_MAX, mem.trim + cs.step)
                mem.trim_at = now
            elif err > TRIM_DEADBAND and down_ok:
                mem.trim = max(-TRIM_MAX, mem.trim - cs.step)
                mem.trim_at = now
    hi = min(cs.max_flow, pump_max_flow) if pump_max_flow else cs.max_flow
    if level > 0:
        steady = running and measured_flow is not None and mem.on_since is not None and now - mem.on_since >= TRIM_AFTER_S
        if level <= cs.q_min + 1e-6 and steady and measured_flow is not None:
            # lowest level, running: just below the flow it makes, so it settles at its own lowest speed, whatever that
            # is for this unit (and Roost learns it, otlearn.py); never more than GUARD below, or it would stop itself.
            # Never below the flow of LOW_FLOOR × q_min: a reading that follows the request down (or is stale) must not
            # walk it down until the unit stops
            flow = _follow_low(now, max(measured_flow - GUARD, flow_for(LOW_FLOOR * cs.q_min, room, k, cs.n)),
                               level, measured_kw, measured_flow, settled, mem, cs)
        else:
            floor = flow_for(cs.q_min, room, k, cs.n) + 1.0   # never below what its lowest output makes
            if dt_cap is not None and return_temp is not None and not starting:
                # ...in steady state. Just after a start the water is cold: that floor is ~10 K above the return (20-12-2026
                # 21:01: 31 °C asked at a return of 20.2, ΔT limit 4). Not above the ΔT limit, but never below what the
                # lowest output adds to the return now (so it does not stop itself); it climbs with the return
                low = max(dt_cap, return_temp + cs.q_min / (mem.mcp or MCP_DEFAULT) + 1.0)
                if running and measured_flow is not None:
                    low = max(low, measured_flow - GUARD)   # never below what it makes now: it starts at ~7 kW and
                                                            # would stop itself (review 21-12-2026)
                if not settled and mem.flow > 0 and held:
                    low = max(low, mem.flow)    # a defrost drops the return for minutes: held, not lowered
                floor = min(floor, low)
            want = free = flow_for(level, room, k, cs.n) + mem.trim
            if dt_cap is not None and want > dt_cap:
                # not above the return + max_dt: the flow climbs as the floor warms. During and just after a defrost the
                # return drops for minutes: held, not lowered (the unit would stop below the flow it makes)
                cap = dt_cap if settled or mem.flow <= 0 or not held else max(dt_cap, mem.flow)
                want = min(want, cap)
            flow = max(want, floor)
            if why.code == "following" and flow < free - cs.step / 2:      # really asked less because of the limit
                why = Reason("ot_dt_limit", {"dt": round(cs.max_dt, 1)})
            if level <= cs.q_min + 1e-6 and running and measured_flow is not None and measured_flow - GUARD > flow:
                # the start: do not stop it either, but only follow its flow up while it runs at its lowest output
                flow = _follow_low(now, measured_flow - GUARD, level, measured_kw, measured_flow, settled, mem, cs,
                                   base=flow)
        raw = max(cs.min_flow, min(hi, flow))
        # the same level: keep the flow asked until the new one is clearly another step. k_factor moves a little each
        # tick, and a value near the middle of two steps flipped the request back and forth (03-12-2026: 29.5/30.0
        # six times in 12 minutes, 50-60 writes a day); a trim moves a whole step and still goes through
        if level == mem.level and mem.flow > 0 and cs.min_flow <= mem.flow <= hi and abs(raw - mem.flow) < FLOW_HYST * cs.step:
            flow = mem.flow
        else:
            flow = _round(raw, cs.step)
    else:
        flow = 0.0
    changed = flow != mem.flow
    mem.level, mem.flow = level, flow
    write = active and (changed or _lease_due(now, mem, True))
    return OTDecision(flow, level, write, why)


def take_over(now: float, mem: OTMemory, running: bool, cs: OTSettings, flow_now: float | None = None) -> None:
    """Roost starts steering (shadow or the heating curve before): from what the unit does now, not from the shadow's
    own idea of it. A unit that runs counts as just started (the minimum run and on/off only at the turn of the hour
    then hold); one that does not, as off. 21-11-2026 08:58: the shadow had the hour off while the curve ran the unit
    at its lowest speed; Roost wrote 0 at once, asked again at 09:00, and the master's minimum off time kept it still
    for an hour."""
    hour = int(now // 3600)
    mem.trim, mem.trim_at, mem.low_at = 0.0, None, None
    if running:
        mem.level = mem.level if mem.level > 0 else cs.q_min
        mem.on_since, mem.level_hour = now, hour
        if flow_now is not None and flow_now > 0:
            mem.flow = _round(max(cs.min_flow, min(cs.max_flow, flow_now)), cs.step)
    else:
        mem.level, mem.flow, mem.on_since, mem.level_hour = 0.0, 0.0, None, None
        mem.ran_at = mem.ran_since = None       # it has to start: the usual flow until it runs


def _follow_low(now: float, want: float, level: float, measured_kw: float | None, measured_flow: float, settled: bool,
                mem: OTMemory, cs: OTSettings, base: float | None = None) -> float:
    """The lowest level's flow next to the flow the unit makes (`want`: GUARD below it). The unit regulates on the flow
    asked, so following its flow up is a loop that feeds itself: asked above what it makes it speeds up, its flow rises,
    the flow asked follows (21-11-2026: 33 -> 38.5 °C in 13 min at 9.7 kW on a 2.8 kW level). So:
    - up only while it makes about the level (its lowest output, LOW_BAND) and has settled, one step per round (its
      heat reading lags a minute or two): a warm floor at the lowest speed gives a higher flow, asking less stops it;
    - else not up (held);
    - down by one step per TRIM_EVERY_S at most (a reading that follows the request down, or a flow still rising
      after a start: dropping at once would leave it above the flow asked at its lowest speed, and it stops);
    - during and SETTLE_S after a defrost: held.
    base: the flow worked out without the unit's flow (the start), never asked below it."""
    prev = mem.flow if mem.flow > 0 else (base or 0.0)
    floor = base or 0.0
    moved = mem.low_at is None or now - mem.low_at >= TRIM_EVERY_S
    if prev <= 0:
        return want
    if want > prev + 1e-6:
        at_low = measured_kw is not None and measured_kw <= max(level, cs.q_min) + LOW_BAND
        if at_low and settled:
            return max(floor, min(want, prev + cs.step))
        return max(floor, prev)
    if want < prev - 1e-6:
        if not settled:
            return max(floor, prev)                   # a defrost: its flow drops for minutes, hold
        if moved:
            mem.low_at = now
            return max(floor, want, prev - cs.step)
        return max(floor, prev)
    return max(floor, prev)


def _lease_due(now: float, mem: OTMemory, active: bool) -> bool:
    return active and (mem.last_write is None or now - mem.last_write >= LEASE_S)


def watch(now: float, state: str | None, ok: str, steering: bool, mem: OTMemory, grace_s: float = 300) -> str | None:
    """The master's state while Roost steers: None when fine, else the state (also 'unavailable'), once it has been so
    for grace_s (a write just made takes a control round of the master to show)."""
    if not steering or state == ok:
        mem.bad_since = None
        return None
    mem.bad_since = mem.bad_since or now
    return (state or "unavailable") if now - mem.bad_since >= grace_s else None

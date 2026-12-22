"""Does a setpoint Roost writes reach the heat pump? Pure Python.

Issue #11: a climate entity made with a template can offer a target temperature and still only show the thermostat.
Setting it does nothing, and what Home Assistant knows of the entity does not tell. What does tell is the heat pump: it
reports the room setpoint its thermostat gives it. When that was the same as the climate entity's before a write and
has not moved half an hour later, the write went nowhere. Twice in a row: Roost cannot steer with this entity.
Never counted: a heat pump that does not report a (changing) setpoint, an on/off or cloud thermostat, a log of the heat
pump older than the write, a setpoint changed by someone else meanwhile.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .util import fill

WAIT_S = 1800           # a write must show in the heat pump's own log within this long
MIN_STEP = 0.5          # °C: a smaller change says too little
SURE_STEP = 1.0         # °C: from here on it must show, also on a thermostat that rounds to whole degrees
SAME = 0.3              # °C: the climate entity and the heat pump show the same setpoint
MISSES = 2              # so many writes in a row without effect
METHODS = ("heating_curve", "opentherm", "opentherm_smart")     # the heat pump then has a thermostat that sends its setpoint


@dataclass
class Effect:
    entity: str | None = None           # the climate entity this is about
    seen: list | None = None            # two different setpoints the heat pump reported: it does report them
    at: float | None = None             # a write waiting for its effect: when, from, to
    old: float | None = None
    new: float | None = None
    misses: int = 0

    def as_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict | None) -> "Effect":
        return fill(cls(), d)

    @property
    def dead(self) -> bool:
        return self.misses >= MISSES

    def watch(self, entity: str | None, reported: float | None) -> None:
        """Every tick: the setpoint the heat pump reports. Another climate entity chosen: start afresh."""
        if entity != self.entity:
            self.entity, self.at, self.misses = entity, None, 0
        if reported is not None and len(self.seen or []) < 2 and all(abs(reported - x) >= SAME for x in self.seen or []):
            self.seen = [*(self.seen or []), reported]

    def forget(self) -> None:
        """The user changed the mode: judge afresh (in shadow mode no write could ever take the notice away)."""
        self.at, self.misses = None, 0

    def wrote(self, t: float, reported: float | None, old: float | None, new: float) -> None:
        """Roost set the climate entity from `old` to `new`."""
        self.at = None
        if reported is None or old is None or abs(new - old) < MIN_STEP or abs(reported - old) > SAME:
            return
        self.at, self.old, self.new = t, old, new

    def check(self, reported: float | None, log_at: float, method: str | None, shown: float | None) -> None:
        """log_at: until when the heat pump's setpoint is known (its last log, and its entity read since); shown: the climate entity's setpoint now."""
        if self.at is None or self.old is None or self.new is None or reported is None:
            return
        if abs(reported - self.old) > SAME:         # it moved: the write arrived (or the thermostat itself did something)
            self.at, self.misses = None, 0
        elif shown is not None and min(abs(shown - self.old), abs(shown - self.new)) > SAME:
            self.at = None                          # someone else set it meanwhile
        elif log_at - self.at >= WAIT_S:
            self.at = None
            # a half degree the climate entity did not take over may have been rounded away by a real thermostat
            took = shown is not None and abs(shown - self.new) <= SAME
            if method in METHODS and len(self.seen or []) >= 2 and (took or abs(self.new - self.old) >= SURE_STEP):
                self.misses += 1

"""Issue #11: a climate entity that only shows the thermostat (effect.py)."""
import os
import sys
sys.path.insert(0, os.path.dirname(__file__))
from core import load, run_all  # noqa: E402

effect = load("effect")
W = effect.WAIT_S


def _write(e, t, old, new, after, method="opentherm", shown=None):
    e.wrote(t, old, old, new)
    e.check(old, t + 600, method, new)              # too early to tell
    e.check(after, t + W + 60, method, new if shown is None else shown)


def _seen(e):
    e.watch("climate.x", 20.0)
    e.watch("climate.x", 21.0)
    return e


def test_a_display_only_entity_is_found_after_two_writes():
    e = _seen(effect.Effect())
    _write(e, 0, 20.0, 21.0, 20.0)
    assert not e.dead and e.misses == 1
    _write(e, 9000, 20.0, 21.0, 20.0, shown=20.0)    # the entity fell back to what the thermostat has
    assert e.dead
    assert effect.Effect.from_dict(e.as_dict()).dead
    e.watch("climate.real", 20.0)                    # another entity chosen: afresh
    assert not e.dead


def test_a_real_thermostat_is_never_blamed():
    e = _seen(effect.Effect())
    _write(e, 0, 20.0, 21.0, 20.0)
    _write(e, 9000, 20.0, 21.0, 21.0)                # it arrived: the one before was a hiccup
    assert e.misses == 0 and e.at is None


def test_a_thermostat_that_rounds_to_whole_degrees_is_not_blamed():
    """Half a degree more, rounded back by the thermostat: nothing moved, and nothing is wrong."""
    e = _seen(effect.Effect())
    for t in (0, 9000, 18000):
        _write(e, t, 20.0, 20.5, 20.0, shown=20.0)
    assert e.misses == 0
    _write(e, 27000, 20.0, 20.5, 20.0, shown=20.5)     # it says it took it over, and the heat pump saw nothing
    assert e.misses == 1
    e.forget()
    assert e.misses == 0 and e.at is None


def test_what_cannot_be_judged_does_not_count():
    def miss(e, **kw):
        for t in (0, 9000, 18000):
            _write(e, t, kw.get("old", 20.0), kw.get("new", 21.0), 20.0, method=kw.get("method", "opentherm"), shown=kw.get("shown"))
        return e.misses
    assert miss(_seen(effect.Effect())) == 3
    assert miss(_seen(effect.Effect()), method="on_off") == 0       # sends no setpoint
    assert miss(_seen(effect.Effect()), method=None) == 0
    assert miss(_seen(effect.Effect()), new=20.3) == 0              # too small a step
    assert miss(_seen(effect.Effect()), shown=18.0) == 0            # someone set it by hand meanwhile
    one = effect.Effect()
    one.watch("climate.x", 20.0)
    assert miss(one) == 0                                           # the heat pump never showed a second setpoint
    e = _seen(effect.Effect())
    e.wrote(0, 18.0, 20.0, 21.0)                                    # the heat pump showed something else already
    assert e.at is None
    e.wrote(0, None, 20.0, 21.0)
    assert e.at is None
    e.wrote(0, 20.0, 20.0, 21.0)
    e.check(20.0, 0.0, "opentherm", 21.0)                           # a log from before the write: keep waiting
    assert e.at == 0 and e.misses == 0


if __name__ == "__main__":
    run_all(globals())

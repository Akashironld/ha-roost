"""The electric element in the indoor unit: seen, counted, and charged to Roost only when Roost caused it."""
import os
import sys
from dataclasses import replace

sys.path.insert(0, os.path.dirname(__file__))
from core import load, run_all  # noqa: E402

meters = load("core.meters")
lookback = load("lookback")


def _tick(m, t, on, indoor, day="2026-12-21", price=0.4):
    c = meters.count_cost(m, day, [], indoor, price)
    return meters.track_heater(c.meters, m, t, 120.0, on, price)


def test_the_element_is_what_the_indoor_meter_moved_beyond_its_pumps():
    h = _tick(meters.Meters(cost_day="2026-12-21", last_indoor=900.0), 0, False, 900.01)
    m = h.meters
    assert m.heater_kwh == 0 and h.kwh == 0
    kwh = 0.0
    for i in range(1, 31):                      # an hour: on for the first half, the meter moves every 10 minutes
        t, on = i * 120, i <= 15
        ind = 900.01 + (0.35 * (i // 5) if i <= 15 else 1.05 + 0.02 * ((i - 15) // 5))
        h = _tick(m, t, on, round(ind, 4))
        m, kwh = h.meters, kwh + h.kwh
    assert m.heater_s == 15 * 120
    assert abs(m.heater_kwh - 3 * (0.35 - 0.025)) < 0.01 and abs(kwh - m.heater_kwh) < 1e-9
    assert abs(m.heater_cost - m.heater_kwh * 0.4) < 1e-9
    assert abs(m.kwh_today - m.indoor_kwh_today) < 1e-9 and m.heater_kwh < m.indoor_kwh_today      # counted once in today's cost
    back = meters.Meters.restore({**m.stored()})
    assert abs(back.heater_kwh - m.heater_kwh) < 1e-3 and back.heater_s == m.heater_s
    n = _tick(m, 86400, False, 901.2, day="2026-12-22").meters
    assert n.heater_s == 0 and n.heater_yday[0] == 1800
    assert meters.heater_view(n, False)["yesterday_min"] == 30
    assert _tick(m, 3 * 86400, False, 901.2, day="2026-12-24").meters.heater_yday == (0.0, 0.0, 0.0)      # that is not yesterday


def test_pumps_alone_and_an_unread_element_are_not_the_element():
    m = meters.Meters(cost_day="2026-12-21", last_indoor=900.0, indoor_at=0.0)
    assert _tick(m, 3600, False, 902.0).meters.heater_kwh == 0       # never on: whatever the meter does
    assert _tick(m, 3600, None, 902.0).meters.heater_kwh == 0
    assert _tick(replace(m, heater_on_at=0.0), 7200, False, 902.0).meters.heater_kwh == 0       # on too long ago


def _entries(sp, aux, **kw):
    return [{"ts": i * 3600, "T": 20.0, "sp_t": s, "mode": "active", "dhw": 0.0, "p_imp": 0.4,
             **({"aux_s": 600, "e_aux": a / 0.4, "aux_cost": a} if a else {}), **kw} for i, (s, a) in enumerate(zip(sp, aux, strict=True))]


def test_only_an_element_after_roosts_own_raise_is_charged():
    f = lookback.heater_after_raise
    assert f(_entries([19, 20, 20, 20], [0.3, 0.2, 0.1, 0])) == 0.5     # raised in hour 0: hours 0 and 1
    assert f(_entries([20, 20, 20, 20], [0.3, 0.2, 0.1, 0.4])) == 0
    assert f(_entries([20, 19, 19, 19], [0.3, 0.2, 0.1, 0])) == 0
    for kw in ({"dhw": 0.5}, {"mode": "shadow"}, {"ot": True}):
        assert f(_entries([19, 20, 20, 20], [0.3, 0.2, 0, 0], **kw)) == 0
    gap = _entries([19, 20, 20], [0.3, 0, 0])
    gap[1]["ts"] += 3600
    assert f(gap) == 0
    st = lookback.day_stats(_entries([19, 20, 20], [0.3, 0, 0]), 20.0)
    assert st["heater"] == {"min": 10, "kwh": 0.75, "cost": 0.3}
    assert "heater" not in lookback.day_stats(_entries([19, 20], [0, 0]), 20.0)


def test_the_days_saving_pays_for_it():
    chl = load("core.hourlog")
    bd = {"saving": 0.5, "cost": 2.0, "b_cost": 2.5, "parts": {"less_kwh": 0.5, "end": 0.0}, "hours": []}
    q = {"valid": True, "status": "validated_estimate", "reasons": []}
    e = _entries([19, 20, 20], [0.3, 0, 0])
    logs = chl.day_closed(chl.Logs(), "2026-12-21", e, (2.0, 2.5, bd), q, 20.0, 0)
    assert logs.saving_days["2026-12-21"] == 0.2 and logs.saving_detail["2026-12-21"]["parts"]["heater"] == -0.3
    d = logs.saving_detail["2026-12-21"]
    assert abs(d["b_cost"] - d["cost"] - d["saving"]) < 1e-9 and abs(sum(d["parts"].values()) - d["saving"]) < 1e-9
    assert abs(logs.day_stats["2026-12-21"]["model_saving"] - 0.2) < 1e-9
    by_hand = chl.day_closed(chl.Logs(), "2026-12-21", e, (2.0, 2.5, bd), q, 20.0, 1)
    assert by_hand.saving_days["2026-12-21"] == 0.5


if __name__ == "__main__":
    run_all(globals())

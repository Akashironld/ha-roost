"""heatpump.learn_low: what a lower speed gains or loses in COP, above and in frost, learned per unit (28-11-2026)."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
from core import load, run_all  # noqa: E402

model = load("model")
heatpump = load("heatpump")


def _rows(mild: float, frost: float, n: int = 400, seed: int = 3, q_noise: float = 0.0):
    """Whole hours below Q_REF with a COP of the model plus the two slopes (and some noise); a whole-hour bonus too."""
    rnd = random.Random(seed)
    m = heatpump.HeatPumpModel.for_profile("generic")
    out = []
    for i in range(n):
        t = rnd.uniform(-5.0, 10.0)
        q = rnd.uniform(2.2, 3.4)
        d, f = heatpump.Q_REF - q, heatpump.frost_share(t)
        cop = m.alpha + m.beta * t + 0.2 + (mild * (1 - f) + frost * f) * d + rnd.gauss(0, 0.1)
        qm = q + rnd.gauss(0, q_noise)                 # the heat meter's error: in the COP and in the speed at once
        out.append(model.HourRow(ts=i * 3600, T=20.0, T_out=t - 1.0, Q=qm, E=q / cop, T_out_sensor=t, heating_s=3600))
    return m, out


def test_the_two_slopes_are_learned_and_the_whole_hour_bonus_is_not_one():
    m, rows = _rows(0.15, -0.5)
    mild, frost, n, n_cold = heatpump.learn_low(rows, m, prior_hours=5)
    assert n == 400 and n_cold > 100
    assert abs(mild - 0.15) < 0.06 and abs(frost + 0.5) < 0.06


def test_a_heat_meter_error_does_not_turn_the_slopes():
    # review 28-11: the measured heat is in both the COP and the speed, so its error pulls the slope (selection bias,
    # as with otlearn's cop_low). At a meter error of 0.1 kW (about 3 %) it stays within 0.15 per kW
    m, rows = _rows(0.15, -0.5, n=800, q_noise=0.1)
    mild, frost, _n, _c = heatpump.learn_low(rows, m, prior_hours=5)
    assert abs(mild - 0.15) < 0.15 and abs(frost + 0.5) < 0.15, (mild, frost)


def test_the_planner_never_counts_a_cop_below_the_floor():
    # review 28-11: a learned lowest output far down and a strong frost slope must not give a COP at or below 0
    planner = load("planner")
    from test_planner_control import HOUSE, hours
    hp = heatpump.HeatPumpModel.for_profile("p80")
    hp.low_frost = -1.2
    s = planner.Settings(ot=True)
    sim = planner.Simulator(HOUSE, hp, s)
    h = hours(-10.0)[0]
    T, E, cost, kwh, heat, pen = sim.hour(20.0, 0.0, 0.6, h)
    assert kwh > 0 and kwh < heat / heatpump.COP_MIN + 1e-9 + s.ot_run_kw


def test_the_start_values_hold_without_enough_hours():
    m, rows = _rows(0.15, -0.5, n=20)
    assert heatpump.learn_low(rows, m) is None                       # too few whole hours
    warm = [r for r in _rows(0.15, -0.5)[1] if r.T_out_sensor > 3.0]
    got = heatpump.learn_low(warm, m)
    assert got is not None and got[1] == m.low_frost and got[3] < heatpump.LOW_MIN_FROST   # no cold hours: frost kept


def test_partial_hours_hot_water_and_defrost_do_not_count():
    m, rows = _rows(0.15, -0.5, n=100)
    from dataclasses import replace
    bad = [replace(r, heating_s=1800) for r in rows] + [replace(r, dhw_s=900) for r in rows] + \
        [replace(r, Qd=0.5) for r in rows]
    assert heatpump.learn_low(bad, m) is None


def test_the_planner_counts_it_by_temperature():
    m = heatpump.HeatPumpModel.for_profile("p80")
    assert m.low_frost < 0 < m.low_mild                              # the P80 starts from its measured turn
    assert heatpump.HeatPumpModel.for_profile("generic").low_frost == 0.0   # others: no frost gain until measured
    assert m.cop_low_at(5.0) == m.low_mild and abs(m.cop_low_at(-3.0) - m.low_frost) < 1e-9
    assert abs(m.cop_low_at(0.5) - (m.low_mild + m.low_frost) / 2) < 1e-9     # halfway through the frost band
    m.low_mild = 0.1
    assert m.cop_low_at(5.0) == 0.1                                  # no floor: what the unit showed (28-11-2026)
    m.low_frost = 0.4
    assert m.cop_low_at(-5.0) == 0.1                                 # frost never gains more than mild weather


def test_a_learned_mild_slope_stays_within_its_limits():
    m, rows = _rows(-0.4, -0.5)
    mild, frost, _n, _c = heatpump.learn_low(rows, m, prior_hours=5)
    assert mild == heatpump.LOW_LIMITS["mild"][0] and frost < 0


if __name__ == "__main__":
    run_all(globals())


def test_a_start_cost_keeps_a_one_cent_stop_out_of_the_plan():
    # 28-11-2026: on, off one hour for 0.5-2 ct/kWh cheaper later, on again: with a start of 0.0 kWh learned and no gain
    # of a lower speed that stop was free. The start's own cost (ot_start_eur) keeps it out; a real price gap still wins
    planner = load("planner")
    from test_planner_control import HOUSE
    hp = heatpump.HeatPumpModel.for_profile("p80")
    hp.low_mild = hp.low_frost = 0.0

    def starts(prices, eur):
        s = planner.Settings(ot=True, ot_start_kwh=0.0, ot_start_eur=eur, ot_q_min=2.4)
        hrs = [planner.HourIn(t_out=2.0, wind=3, rad=0.0, p_grid=p, p_own=p, day=True, hour=(19 + i) % 24)
               for i, p in enumerate(prices)]
        p = planner.plan_ot(HOUSE, hp, s, hrs, 20.0, 0.0, 3.0, report=len(hrs))
        lv = [x.level or 0.0 for x in p.hours]
        return sum(1 for a, b in zip([3.0] + lv, lv) if a == 0 and b > 0)

    flat = [0.363, 0.354, 0.349, 0.346, 0.331, 0.327, 0.330, 0.331] * 3
    assert starts(flat, 0.05) <= starts(flat, 0.0)
    assert starts(flat, 0.05) <= 2

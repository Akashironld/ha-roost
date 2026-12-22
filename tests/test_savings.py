"""Savings must be an explicitly validated estimate, including the cases reported in issue #5."""
import os
import sys
from dataclasses import replace

sys.path.insert(0, os.path.dirname(__file__))
from core import load, run_all  # noqa: E402

savings, planner, model, heatpump = (load(n) for n in ("savings", "planner", "model", "heatpump"))
START = 1_800_000_000 // 3600 * 3600


def observed_day(n=24, actual=4.0, simulated=None, saving=-0.15):
    entries = [{"ts": START + i * 3600, "T": 20.5, "T_end": 20.5, "e": actual / n} for i in range(n)]
    bd = {"saving": saving, "kwh": actual if simulated is None else simulated, "short": 0.0, "b_short": 0.0,
          "hours": [{"t": 20.5} for _ in entries]}
    return entries, bd


def test_actual_0134_kwh_is_not_a_valid_308_kwh_day():
    """A real 23 October: meter 0.134 kWh, replay 3.08 kWh, displayed saving -0.188 EUR."""
    entries, bd = observed_day(actual=0.134, simulated=3.08, saving=-0.188)
    quality = savings.assess_day(entries, bd, 24, START, True)
    published = savings.publish(bd, quality)
    assert quality["reasons"] == ["energy_mismatch"]
    assert published["saving"] is None and published["model_saving"] == -0.188
    assert quality["measured_kwh"] == 0.134 and quality["modeled_kwh"] == 3.08


def test_no_heating_is_not_a_valid_positive_model_saving():
    """20 October: the same protection applies to a positive estimate from nonexistent heating."""
    entries, bd = observed_day(actual=0.0, simulated=1.87, saving=0.04)
    quality = savings.assess_day(entries, bd, 24, START, True)
    assert not quality["valid"] and savings.publish(bd, quality)["saving"] is None


def test_valid_negative_saving_is_not_clamped_to_zero():
    entries, bd = observed_day(saving=-0.35)
    quality = savings.assess_day(entries, bd, 24, START, True)
    assert quality["valid"] and quality["status"] == "validated_estimate"
    assert savings.publish(bd, quality)["saving"] == -0.35


def test_temperature_uses_hour_end_and_can_reject_a_bad_replay():
    entries, bd = observed_day()
    for e in entries:
        e["T"] = 19.0       # these are starts; explicit observed ends take precedence
    assert savings.assess_day(entries, bd, 24, START, True)["valid"]
    for e in entries:
        e["T_end"] = 21.2
    assert "temperature_mismatch" in savings.assess_day(entries, bd, 24, START, True)["reasons"]


def test_complete_short_and_long_local_days_and_duplicate_hour():
    for n in (23, 24, 25):
        entries, bd = observed_day(n)
        assert savings.assess_day(entries, bd, n, START, True)["valid"]
        entries[-1]["ts"] = entries[-2]["ts"]
        assert "incomplete_day" in savings.assess_day(entries, bd, n, START, True)["reasons"]


def test_missing_meter_data_and_context_are_not_silently_zero():
    entries, bd = observed_day()
    entries[3].pop("e")
    q = savings.assess_day(entries, bd, 24, START, False)
    assert {"missing_measurements", "missing_context"} <= set(q["reasons"])


def test_nonfinite_measurements_are_not_accepted():
    entries, bd = observed_day()
    entries[3]["e"] = float("nan")
    assert "missing_measurements" in savings.assess_day(entries, bd, 24, START, True)["reasons"]
    entries, bd = observed_day()
    bd["kwh"] = None
    assert "energy_mismatch" in savings.assess_day(entries, bd, 24, START, True)["reasons"]


def test_extra_rooms_and_unequal_comfort_are_not_a_valid_reference():
    assert savings.comparison(0, 0)["valid"]
    assert savings.comparison(0, 0, extra_rooms=4)["reasons"] == ["extra_rooms"]
    assert savings.comparison(9.47, 6.62)["reasons"] == ["comfort_mismatch"]
    entries, bd = observed_day()
    assert savings.assess_day(entries, bd, 24, START, True, settings_changed=True)["reasons"] == ["settings_changed"]


def test_replay_propagates_pump_output_and_uses_observed_mean_setpoints():
    house = model.HouseModel()
    hp = heatpump.HeatPumpModel(follow=0.1)
    entries = [{"ts": START + i * 3600, "T": 20.5, "E": 1.0, "w": 0.0,
                "sp": 21.5 if i < 6 else 19.0, "t_out": 5.0, "p_grid": 0.3, "day": True} for i in range(24)]
    slow = planner.replay_day(house, hp, planner.Settings(), entries)
    fast = planner.replay_day(house, replace(hp, follow=1.0), planner.Settings(), entries)
    assert abs(slow[0] - fast[0]) > 0.01
    means = [{**e, "sp_mean": 20.5} for e in entries]
    replaced = [{**e, "sp": 20.5} for e in entries]
    assert planner.replay_day(house, hp, planner.Settings(), means) == planner.replay_day(house, hp, planner.Settings(), replaced)



def test_what_if_a_day_with_eco_and_the_top_of_the_range():
    """25-11-2026, the comfort range: a day over, planned again in hindsight with eco and the top changed."""
    house, hp = model.HouseModel(), heatpump.HeatPumpModel()
    entries = [{"ts": START + i * 3600, "T": 20.5, "E": 1.0, "w": 0.0, "sp": 20.0, "t_out": 3.0, "hour": i, "day": 7 <= i < 23,
                "p_grid": 0.45 if 17 <= i < 21 else 0.18 if 11 <= i < 15 else 0.28} for i in range(24)]
    for ot in (False, True):
        s = planner.Settings(comfort=20.0, day_min=19.5, night_min=18.0, store_max=23.0)
        r = planner.what_if_day(house, hp, s, entries, ot=ot)
        assert r["base"] == {"night_min": 18.0, "store_max": 23.0, "comfort": 20.0}
        assert set(r) == {"base", "eco_down", "eco_up", "top_down", "top_off"}
        assert r["top_off"]["cost"] > 0.1                  # no storing before an expensive evening costs money
        r = planner.what_if_day(house, hp, replace(s, store_max=20.0), entries, ot=ot)
        assert "top_off" not in r and "top_down" not in r  # nothing to store already: no change to show
    assert planner.what_if_day(house, hp, planner.Settings(), []) is None


def _ot_day(house, hp, s, extra_kw):
    """A day over OpenTherm (levels in kW) in a house that loses extra_kw more than the model says, as measured."""
    sim = planner.Simulator(house, hp, s)
    levels = [3.3 if i < 6 or 13 <= i < 17 or i >= 20 else 0.0 for i in range(24)]
    T, E, w, out = 20.2, 0.0, 0.0, []
    for i, lv in enumerate(levels):
        p = 0.5 if 16 <= i < 20 else 0.35
        h = planner.HourIn(t_out=7.0, wind=3.0, rad=0.0, p_grid=p, p_own=p, day=7 <= i < 22, hour=i,
                           extra_kw=-extra_kw)
        out.append({"ts": START + i * 3600, "T": round(T, 2), "E": E, "w": w, "sp": lv, "t_out": 7.0, "wind": 3.0,
                    "p_grid": h.p_grid, "day": h.day, "hour": i, "ot": {"level": lv}})
        T, E, *_ = sim.hour(T, E, lv, h, w)
        w = sim.w_end
    out[-1]["T_end"] = round(T, 2)
    return out


def test_replay_calibrates_the_house_to_the_measured_day():
    """03-12-2026: on mild days the house model was 0.5-0.6 °C too warm, so the steady thermostat looked 0.5-1 €
    cheaper. Over OpenTherm the day is replayed in the house as measured: the steady heat the model missed is found
    from the room and given to both alternatives, so the comparison is the one in the real house."""
    house, hp = model.HouseModel(), heatpump.HeatPumpModel()
    s = planner.Settings(ot=True)
    entries = _ot_day(house, hp, s, 0.7)
    r, b, bd = planner.replay_day(house, hp, s, entries)
    assert abs(bd["calib_kw"] + 0.7) <= 0.05, bd["calib_kw"]
    assert bd["calib_mae"][0] > 0.3 and bd["calib_mae"][1] < 0.05, bd["calib_mae"]
    # the same comparison as in a model that knew the extra loss
    knew = model.HouseModel(internal=model.HouseModel().internal - 0.7)
    r2, b2, _ = planner.replay_day(knew, hp, s, _ot_day(knew, hp, s, 0.0))
    assert abs((b - r) - (b2 - r2)) < 0.05, (b - r, b2 - r2)
    q = savings.assess_day(entries, bd, 24, START, True)
    assert "temperature_mismatch" not in q["reasons"] and q["calib_kw"] == bd["calib_kw"]
    # a house further off than the calibration may go is not compared
    far = _ot_day(house, hp, s, 3.0)
    _, _, bd = planner.replay_day(house, hp, s, far)
    assert bd["calib_kw"] == -planner.CALIB_MAX_KW
    assert "calibration_limit" in savings.assess_day(far, bd, 24, START, True)["reasons"]
    # in shadow mode the levels are only what Roost would have asked: something else heated the house
    _, _, bd = planner.replay_day(house, hp, s, [{**e, "mode": "shadow"} for e in entries])
    assert bd["calib_kw"] == 0.0
    # the what-ifs run in the same house as the saving
    assert planner.what_if_day(house, hp, s, entries, ot=True, extra_kw=-0.7) != planner.what_if_day(house, hp, s, entries, ot=True)


def test_replay_with_the_thermostat_is_not_calibrated():
    """With the thermostat the setpoint, not the house, decides the room: no calibration there."""
    house, hp = model.HouseModel(), heatpump.HeatPumpModel()
    entries = [{"ts": START + i * 3600, "T": 20.5 - 0.02 * i, "E": 0.0, "w": 0.0, "sp": 20.0, "t_out": 6.0, "p_grid": 0.3,
                "day": True} for i in range(24)]
    _, _, bd = planner.replay_day(house, hp, planner.Settings(), entries)
    assert bd["calib_kw"] == 0.0 and bd["calib_mae"] is None


def test_the_steady_thermostat_pays_for_the_indoor_pumps_too():
    """21-12-2026: over OpenTherm only Roost paid for the indoor unit's pumps while heating, so the saving read
    € 0.15-0.30 a day too low; and the day's check compared them with the heat pump's own meter, which has none."""
    house, hp = model.HouseModel(), heatpump.HeatPumpModel()
    hours = [planner.HourIn(t_out=9.0, wind=3.0, rad=0.0, p_grid=0.35, p_own=0.35, day=True, hour=i) for i in range(24)]
    s = planner.Settings(ot=True, ot_q_min=3.0)
    out = {}
    for run in (0.0, 0.06):
        sim = planner.Simulator(house, hp, replace(s, ot_run_kw=run))
        out[run] = planner.comparable_steady(sim, hours, 20.0, 0.0, 0.0, house, 0.5)
    extra = out[0.06][1] - out[0.0][1]
    assert out[0.06][2:] == out[0.0][2:]                     # the same room, only more electricity
    assert 0.1 < extra < 0.06 * 24                           # it cycles: the pumps run part of the time
    assert abs(out[0.06][0] - out[0.0][0] - extra * 0.35) < 1e-9
    # frost: the pump runs anyway, nothing extra; and a thermostat plan is untouched
    cold = [replace(h, t_out=-2.0) for h in hours]
    a, b = (planner.comparable_steady(planner.Simulator(house, hp, replace(s, ot_run_kw=r)), cold, 20.0, 0.0, 0.0, house, 0.5) for r in (0.0, 0.06))
    assert a == b

    s = replace(s, ot_run_kw=0.06)
    bd = planner.replay_day(house, hp, s, _ot_day(house, hp, s, 0.0))[2]
    ran = sum(1 for h in bd["hours"] if h["sp"] > 0)
    assert abs(bd["indoor_kwh"] - 0.06 * ran) < 1e-6
    entries = [{"ts": START + i * 3600, "e": h["kwh"] - (0.06 if h["sp"] > 0 else 0.0), "T_end": h["t"]} for i, h in enumerate(bd["hours"])]
    q = savings.assess_day(entries, bd, 24, START, True)
    assert abs(q["energy_error_kwh"]) < 0.02 and q["modeled_kwh"] < bd["kwh"]

    # per hour: part of the time below the lowest output, all of it above, and never during hot water
    sim = planner.Simulator(house, hp, replace(s, ot=False))
    sim.base_run_kw = 0.06
    for sp, h in ((20.6, hours[0]), (24.0, hours[0]), (24.0, replace(hours[0], dhw=0.5))):
        _T, _E, _c, _e, q, _p = sim.hour(20.0, 0.0, sp, h)
        assert 0 < sim.indoor_kwh <= 0.06 * (1 - h.dhw) + 1e-9
        assert sim.indoor_kwh <= 0.06 * q / 3.0 + 1e-9
        if sp > 23:
            assert abs(sim.indoor_kwh - 0.06 * (1 - h.dhw)) < 1e-9


if __name__ == "__main__":
    run_all(dict(globals()))

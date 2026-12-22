// The card's own logic, without a browser: typed numbers, limits, reasons in every language, OpenTherm hours.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import test from "node:test";
import assert from "node:assert/strict";

const src = readFileSync(fileURLToPath(new URL("../custom_components/roost/frontend/roost-card.js", import.meta.url)), "utf8");
const elements = new Map();
const registry = { get: (name) => elements.get(name), define: (name, value) => elements.set(name, value) };
vm.runInNewContext(src, { HTMLElement: class {}, window: { customElements: registry }, console: { info() {} },
  setInterval() {}, clearInterval() {}, setTimeout() {}, clearTimeout() {}, Date, Intl });
const Card = elements.get("roost-card");

function card(lang = "nl", attrs = {}, states = {}) {
  const c = new Card();
  c._config = { language: lang, entity: "sensor.roost_planned_setpoint" };
  const all = Object.assign({ "sensor.roost_planned_setpoint": { state: "0", attributes: attrs } }, states);
  c._hass = { locale: { language: lang }, config: { currency: "EUR" }, states: all, callService: () => Promise.resolve() };
  c._render = () => {};
  return c;
}

test("every reason Roost gives has a text in all four languages", () => {
  const py = readFileSync(fileURLToPath(new URL("../custom_components/roost/reasons.py", import.meta.url)), "utf8");
  const codes = [...py.matchAll(/^\s+"([a-z][a-z0-9_]+)":\s*"/gm)].map((m) => m[1]);
  assert.ok(codes.length > 20);
  for (const lang of ["en", "nl", "de", "fr"]) {
    const c = card(lang);
    for (const code of codes) {
      const text = c._why(code, { kw: 1.3, q_min: 2.8, ct: 30, sp: 21, min: 20, at: 7, room: 20, state: "curve", dt: 5 }, "");
      assert.ok(text && !/\{\w+\}/.test(text), `${lang} ${code}: ${text}`);
    }
  }
  assert.match(card("nl")._why("ot_below_min", { kw: 1.3, q_min: 2.8 }, ""), /1,3 kW.*2,8 kW/);
  // the box's state in words, an unknown code as it is
  assert.match(card("nl")._why("ot_fallback", { state: "curve_ha_offline" }, ""), /\(Home Assistant is weg\)/);
  assert.match(card("nl")._why("ot_fallback", { state: "weird" }, ""), /\(weird\)/);
});

test("a typed setting snaps to its step and limits; garbage and an order the wrong way round are refused", () => {
  const c = card("nl", { comfort: 20.5, day_from: 7, day_to: 22 });
  const calls = [];
  c._hass.callService = (d, s, data) => { calls.push(data); return Promise.resolve(); };
  c._setTo("comfort", 21.3, true);
  assert.equal(c._pend.comfort.v, 21.5);
  c._setTo("comfort", 40, true);
  assert.equal(c._pend.comfort.v, 25);
  c._setTo("comfort", NaN, true);
  assert.ok(c._pend.comfort.err);
  c._setTo("day_from", 23, true);
  assert.ok(c._pend.day_from.err);
  c._setTo("day_to", 6, true);
  assert.ok(c._pend.day_to.err);
});

test("taps in a row add up from what is shown, not from the sensor", () => {
  const ot = { min_off_entity: "number.m_min_off_time", quiet_from: 22 };
  const c = card("nl", { opentherm: ot }, { "number.m_min_off_time": { state: "60.0", attributes: { min: 0, max: 120, step: 1 } } });
  for (let i = 0; i < 4; i++) c._step("ot_min_off", 1);
  assert.equal(c._pend.ot_min_off.v, 80);
  c._step("ot_min_off", -1);
  assert.equal(c._pend.ot_min_off.v, 75);
  for (let i = 0; i < 3; i++) c._step("ot_quiet_from", 1);
  assert.equal(c._pend.ot_quiet_from.v, 1);                  // 22 -> 23 -> 0 -> 1: hours go round
});

test("a value the sensor confirms is no longer pending", () => {
  const c = card("nl", { comfort: 21 });
  c._pend = { comfort: { v: 21, sent: true, at: Date.now() } };
  c._settle({ comfort: 21 });
  assert.equal(c._pend.comfort, undefined);
});

test("typed numbers: the comma, the point, spaces and units", () => {
  const c = card();
  const parse = (s) => { c._setTo("comfort", NaN); return s; };
  assert.ok(parse);
  const ctx = vm.createContext({});
  vm.runInContext(src.slice(src.indexOf("const parseNum"), src.indexOf("// Snaps a value")), ctx);
  const p = vm.runInContext("parseNum", ctx);
  assert.equal(p("20,5"), 20.5); assert.equal(p(" 20.5 "), 20.5); assert.equal(p("21 °C"), 21); assert.ok(isNaN(p("")));
  assert.ok(isNaN(p("abc")));
});

test("an OpenTherm hour shows its flow, never its heat output as a temperature", () => {
  const c = card();
  assert.equal(c._hset({ ot: true, sp_t: 2.8, flow: 34 }), 34);
  assert.equal(c._hsetTxt({ ot: true, sp_t: 0, flow: 0 }), "uit");
  assert.equal(c._hset({ sp_t: 20.5 }), 20.5);
  const ts = Math.floor(Date.now() / 3600000) * 3600 - 7200;
  c._range = 24;
  const s = { d: { comfort: 21, days: {} }, t0: ts - 3600 * 20, t1: ts + 7200, events: [],
    hours: [{ ts, T: 21, ot: true, sp_t: 2.8, sp_plan: 2.8, flow: 34, flow_meas: 31, q: 2.4, p_grid: 0.3, mode: "shadow" },
            { ts: ts + 3600, T: 21.2, ot: true, sp_t: 0, sp_plan: 0, flow: 0, q: 0, p_grid: 0.3, mode: "shadow" }] };
  const svg = c._histChart(s);
  assert.ok(!/>2°</.test(svg) && !/>3°</.test(svg), "no degree axis down at the heat output");
  assert.ok(svg.includes('class="offcol"') && svg.includes('class="hmeas"') && svg.includes('class="hwould"'));
  const items = c._histItems(s);
  assert.equal(items[0].what, "→ uit");
});

test("quiet hours switch off as well as on", () => {
  const sent = [];
  for (const on of [true, false]) {
    const c = card("nl", { opentherm: { quiet_on: on } });
    c._hass.callService = (d, s, data) => { sent.push(data); return Promise.resolve(); };
    const tap = c._taps().find((r) => r[0] === ".mini[data-otquiet]")[1];
    tap();
    assert.equal(c._pend.ot_quiet.v, !on);
    tap();                                         // a second tap before the sensor answered: back again
    assert.equal(c._pend.ot_quiet.v, on);
  }
});

test("the source is plain ASCII (wall tablets with an old browser or a wrong charset)", () => {
  assert.ok(!/[^\x00-\x7F]/.test(src));
});

test("shadow mode: the master's own curve next to what Roost asks; active mode: not", () => {
  const o = { flow_now: 28.9, curve_flow: 29.6, curve_flow_entity: "sensor.m_curve_flow" };
  const c = card("nl", { mode: "shadow", opentherm: o }, { "sensor.m_curve_flow": { state: "30.1", attributes: {} } });
  const txt = c._otNow(c._hass.states["sensor.roost_planned_setpoint"].attributes);
  assert.match(txt, /kastje 30,1°/);                // the live sensor before the attribute
  assert.match(txt, /28,9°/);
  assert.doesNotMatch(card("nl")._otNow({ mode: "active", opentherm: o }), /kastje/);
  assert.equal(card("nl")._otNow({ mode: "shadow", opentherm: { hot_water: true } }), "pomp maakt warm water");
});

test("learning shows how far it is", () => {
  const t = card("nl")._learnProgress({ learned: { steady: 18, starts: 1 }, learn_need: { steady: 72, starts: 3 } });
  assert.equal(t, "18 van 72 stabiele metingen · 1 van 3 starts");
});

test("the shadow summary counts what Roost would ask against what the unit did", () => {
  const c = card("nl"); c._range = 24;
  const h = (flow, sp_t, q) => ({ ot: true, mode: "shadow", flow, sp_t, q });
  const s = { hours: [h(34, 2.8, 2.4), h(0, 0, 2.5), h(30, 2.8, 0), h(0, 0, 0.1), { ot: false, mode: "shadow", sp_t: 20, q: 3 }] };
  assert.equal(c._shadowSum(s).replace(/<[^>]+>/g, ""),
    "Meekijken, laatste 24 h: Roost zou 2 u stoken (5,6 kWh warmte); de pomp stookte 2 u (5,0 kWh)");
  assert.equal(c._shadowSum({ hours: [{ ot: true, mode: "active", flow: 30, sp_t: 2.8, q: 2.8 }] }), "");
});

test("Roost asks other than the plan's flow: its correction within the hour is shown, in all four languages", () => {
  const a = { mode: "active", plan: [[30.0, 21.1, 0.59]], pump: { out_kw: 3.03 }, opentherm: { level: 3.33, flow_now: 29.3 } };
  const nl = card("nl")._otNow(a, 30.5);
  assert.match(nl, /plan 30,0°, \+0,5°: de pomp levert 3,0 van 3,3 kW/);
  for (const lang of ["en", "de", "fr"]) assert.match(card(lang)._otNow(a, 30.5), /3[.,]0.*3[.,]3 kW/);
  assert.doesNotMatch(card("nl")._otNow(a, 30.0), /plan/);                         // as planned: no line
  assert.doesNotMatch(card("nl")._otNow(Object.assign({}, a, { mode: "shadow" }), 30.5), /plan/);   // shadow: Roost asks nothing
  assert.match(card("nl")._otNow(Object.assign({}, a, { pump: { out_kw: 3.03, cop: 4.8 } }), 30.5), /pomp nu 29,3°, COP 4,8/);
  assert.doesNotMatch(nl, /COP/);                                                    // no COP (not heating): no COP
  assert.match(card("nl")._otNow(a, 29.5), /−0,5°/);                         // lower than the plan
});

test("the heating curve's outdoor axis is linear: the points at their own temperature, ticks every 5 degrees", () => {
  const a = { points: [[-20, 41], [9, 26], [15, 23], [20, 20], [25, 20]], cloud: [[0, 30], [5, 28]], room: 20,
    heat_loss_w_per_k: 147, emitter_w_per_k: 300, n: 1.1, cycling_from: 7 };
  const svg = card("en")._curveChart(a);
  const dots = [...svg.matchAll(/<circle cx="([\d.]+)" cy="[\d.]+" r="4"/g)].map((m) => parseFloat(m[1]));
  assert.equal(dots.length, 5);
  const L = 34, W = 440 - 34 - 14, at = (t) => L + (t + 20) / 45 * W;
  [-20, 9, 15, 20, 25].forEach((t, i) => assert.ok(Math.abs(dots[i] - at(t)) < 0.2, `${t}: ${dots[i]} vs ${at(t)}`));
  const ticks = [...svg.matchAll(/class="axis">(-?\d+)°<\/text>/g)].map((m) => +m[1]).filter((v) => v <= 25);
  assert.ok([-20, -15, -10, -5, 0, 5, 10, 15, 20, 25].every((t) => ticks.includes(t)), ticks.join(","));
});

test("an OpenTherm box Roost writes to: the control pill says Roost via OpenTherm, not what the step check guessed", () => {
  const base = { control_method: null, control_detected: "heating_curve", control_check: { steps: 10, gain: 0 } };
  const on = card("nl", { ...base, opentherm: { control: "opentherm", steering: true } });
  const s = on._ctrlState(on._hass.states["sensor.roost_planned_setpoint"].attributes);
  assert.equal(s.set, "roost"); assert.ok(s.ok); assert.ok(!s.mis);
  assert.match(on._ctrlPanel(on._hass.states["sensor.roost_planned_setpoint"].attributes), /Roost via OpenTherm.*het kastje volgt Roost/);
  assert.doesNotMatch(on._ctrlPanel(on._hass.states["sensor.roost_planned_setpoint"].attributes), /gemeld door de pomp/);
  // a real fallback of the box: a warning, amber
  const fb = card("nl", { ...base, opentherm: { control: "opentherm", steering: true, fallback: "curve_ha_offline" } });
  const p = fb._ctrlPanel(fb._hass.states["sensor.roost_planned_setpoint"].attributes);
  assert.match(p, /stooklijn bij terugval/); assert.match(p, /mdi:alert-outline/); assert.match(p, /panel amber/);
  assert.doesNotMatch(p, /getoetst|Nog niet getoetst/);
  // shadow/off: not steering by design, no warning
  const sh = card("nl", { ...base, opentherm: { control: "opentherm", steering: false, fallback: null } });
  const q = sh._ctrlPanel(sh._hass.states["sensor.roost_planned_setpoint"].attributes);
  assert.match(q, /Roost stuurt nu niet/); assert.doesNotMatch(q, /alert-outline|amber/);
  // settings keep what the pump itself reports
  const st = card("nl", { ...base, control_method: "opentherm", control_reported_at: "2026-12-13T10:00:00+00:00", opentherm: { control: "opentherm", steering: true } });
  assert.match(st._settingsAll(st._hass.states["sensor.roost_planned_setpoint"].attributes), /<b>OpenTherm<\/b>/);
  // without a box: the step check as before
  const th = card("nl", base);
  assert.equal(th._ctrlState(th._hass.states["sensor.roost_planned_setpoint"].attributes).det, "heating_curve");
});

test("the heating curve view: the points are for curve_room, shown for the comfort now (room)", () => {
  const adv = { points: [[-20, 40, null], [-10, 34, null], [0, 29, null], [9, 26, 30.8], [20, 20.5, null]], ua_kw: 0.15,
    k_kw: 0.5, n: 1.1, days: 30, hours: 300, reliable: true, out_min: -2, out_max: 12 };
  const view = (attrs, curveRoom) => {
    const c = card("en");
    c._sib = (k) => (k === "heating_curve" ? { state: "30", attributes: attrs } : null);
    if (curveRoom !== undefined) c._curveRoom = curveRoom;
    return c._curveView();
  };
  // comfort set to 21 today, the curve worked out at 20 last night == the old card looking at 20 + "what if 21"
  assert.equal(view({ ...adv, room: 21, curve_room: 20 }), view({ ...adv, room: 20 }, 21));
  assert.notEqual(view({ ...adv, room: 21, curve_room: 20 }), view({ ...adv, room: 20 }));
});

test("the box's own Max Delta T is the value the card sets; the notice switch goes to Roost", () => {
  const attrs = { opentherm: { max_dt: 5, max_dt_entity: "number.box_max_delta_t", warn_not_following: true, not_following: true } };
  const c = card("nl", attrs, { "number.box_max_delta_t": { state: "4.5", attributes: { min: 0, max: 15, step: 0.5 } } });
  const sp = c._spec("ot_max_dt", attrs);
  assert.equal(sp.eid, "number.box_max_delta_t");
  assert.equal(sp.cur, 4.5);
  const none = card("nl", { opentherm: { max_dt: 5 } })._spec("ot_max_dt", { opentherm: { max_dt: 5 } });
  assert.equal(none.eid, undefined);
  assert.equal(none.cur, 5);
  const html = c._otSettings(Object.assign({ comfort: 21 }, attrs));
  assert.ok(html.includes("data-otwarn") && html.includes("eigen stooklijn"), html.slice(0, 200));
});

test("over OpenTherm the settings say Roost steers, the box's own settings under it; enough samples without 'of 72'", () => {
  const ot = { control: "opentherm", steering: true, starts_planned: 1, learned: { steady: 159, starts: 7 }, learn_need: { steady: 72, starts: 8 } };
  for (const [lang, asked, start] of [["nl", /159 stabiele metingen . 7 van 8 starts/, /1 start gepland/], ["en", /159 steady samples . 7 of 8 starts/, /1 start planned/],
    ["de", /159 stabilen Messungen . 7 von 8/, /1 Start geplant/], ["fr", /\(159 /, /1 d\u00e9marrage pr\u00e9vu/]]) {
    const c = card(lang, { comfort: 20, store_max: 23, control: "opentherm", control_method: null, opentherm: ot });
    const h = c._settingsAll(c._hass.states["sensor.roost_planned_setpoint"].attributes);
    assert.match(h, /Roost via OpenTherm/, lang); assert.match(h, asked, lang); assert.match(h, start, lang);
    assert.doesNotMatch(h, /Nog niet bekend|Not known yet/, lang);
    assert.ok(h.indexOf('data-num="comfort"') < h.indexOf('data-k="otset"'), lang);
    assert.equal(h.split('data-k="otset"').length, 2, lang);
  }
  const less = card("nl", { opentherm: { ...ot, learned: { steady: 10, starts: 9 } } });
  assert.equal(less._learnProgress(less._hass.states["sensor.roost_planned_setpoint"].attributes.opentherm), "10 van 72 stabiele metingen \u00b7 9 starts");
});

test("money below zero has its minus in front, and no minus on a rounded zero", () => {
  const c = card("nl", {});
  assert.match(c._money(-0.66), /^\u2212\u2060\u20ac\s0,66$/);
  assert.doesNotMatch(c._money(-0.001), /\u2212|-/);
  assert.match(c._money(1.5), /^\u20ac\s1,50$/);
});

test("the plan table names the flow over OpenTherm and the setpoint with a thermostat", () => {
  const plan = [[30, 20.5, 0.7, 30, 30, 0], [0, 20.4, 0, 31, 31, 0]];
  const t = (extra) => { const c = card("nl", { plan, start: "2026-12-21T20:00:00+00:00", ...extra }); return c._tableAhead(c._hass.states["sensor.roost_planned_setpoint"].attributes); };
  assert.match(t({ opentherm: { control: "opentherm" } }), /<span>Aanvoer<\/span>/);
  assert.match(t({}), /<span>Setpoint<\/span>/);
});

test("the electric element in the heat pump's panel: only when it is on or ran", () => {
  const p = (heater, lang) => { const c = card(lang || "nl", { heater, pump_runs: {} }); return c._pumpPanel(c._hass.states["sensor.roost_planned_setpoint"].attributes); };
  const none = { on: false, today_min: 0, today_kwh: 0, today_cost: 0, yesterday_min: 0, yesterday_kwh: 0, yesterday_cost: 0 };
  assert.doesNotMatch(p(none), /element/); assert.doesNotMatch(p(undefined), /element/);
  const h = p({ ...none, on: true, today_min: 12, today_kwh: 1.9, today_cost: 0.7 });
  assert.match(h, /Elektrisch element/); assert.match(h, /nu aan/); assert.match(h, /vandaag .*12.*1,9 kWh/); assert.doesNotMatch(h, /gisteren \S*0 min/);
  assert.match(p({ ...none, yesterday_min: 30 }, "en"), /Electric element.*yesterday/);
  assert.match(p({ ...none, yesterday_min: 30 }, "de"), /Heizstab.*gestern/); assert.match(p({ ...none, yesterday_min: 30 }, "fr"), /hier/);
});

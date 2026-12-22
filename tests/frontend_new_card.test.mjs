// The new design of the card, without a browser: its sentence, blocks, switch, limits and texts.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import test from "node:test";
import assert from "node:assert/strict";

const src = readFileSync(fileURLToPath(new URL("../custom_components/roost/frontend/roost-card.js", import.meta.url)), "utf8");
const M = "sensor.roost_planned_setpoint", START = new Date(Math.floor(Date.now() / 3600000) * 3600000).toISOString();

function load(CSS) {          // a device of its own: its own storage
  const elements = new Map(), box = {};
  const registry = { get: (n) => elements.get(n), define: (n, v) => elements.set(n, v) };
  const window = { customElements: registry, localStorage: { getItem: (k) => (k in box ? box[k] : null), setItem: (k, v) => { box[k] = v; } } };
  vm.runInNewContext(src, { HTMLElement: class {}, window, console: { info() {} }, setInterval() {}, clearInterval() {}, setTimeout() {}, clearTimeout() {}, Date, Intl, CSS });
  return elements.get("roost-card");
}
const Card = load();
const why = (heat) => (heat ? ["store_cheap", { ct: 20 }] : ["ot_below_min", { kw: 1.5, q_min: 3 }]);
// heating in hours 0 and 1, rest until 4, heating in 4 and 5, rest
const plan = () => [1, 1, 0, 0, 1, 1, 0, 0].map((h, i) => [h ? 30 : 0, 20.3 - i * 0.02, h ? 0.6 : 0, 20 + i, 20 + i, 0]);
const attrs = (x) => Object.assign({ mode: "active", room: 20.3, comfort: 20, night_min: 19, day_min: 19, store_max: 23, day_from: 7, day_to: 22, start: START,
  plan: plan(), plan_why: plan().map((p) => why(p[0] > 0)), day_hours: plan().map(() => 1), reason_code: "store_cheap", reason_args: { ct: 20 }, opentherm: {},
  pump: { state: "heating", in_kw: 0.6, cop: 5, supply: 30, return: 27 }, status: [] }, x);
function card(a, lang = "nl", C = Card, config = {}) {
  const c = new C();
  c._config = Object.assign({ language: lang, entity: M, design: "new", time_format: "24" }, config);
  const calls = [];
  c._hass = { locale: { language: lang }, config: { currency: "EUR" }, callService: (...x) => { calls.push(x); return Promise.resolve(); }, callWS: () => new Promise(() => {}),
    entities: { [M]: { device_id: "d", platform: "roost", translation_key: "setpoint" }, "select.m": { device_id: "d", platform: "roost", translation_key: "mode" } },
    states: { [M]: { state: "30", attributes: a }, "select.m": { state: a.mode, attributes: {} } } };
  c._render = () => {};
  c._range = 24; c._view = "plan"; c.calls = calls;
  return c;
}
const head = (c, i = 0) => { const a = c._hass.states[M].attributes, hs = c._nHours(a); return c._nHead(a, hs, c._nBlocks(hs), i); };

test("every text of the new design exists in all four languages, with the same places to fill in", () => {
  const block = src.slice(src.indexOf("const N_T = {"), src.indexOf("// ---------------------------------------------------------------- the new design\n"));
  const T = vm.runInNewContext("(" + block.slice(block.indexOf("{"), block.lastIndexOf("};") + 1) + ")");
  const spots = (s) => (s.match(/\{\w+\}/g) || []).sort().join();
  for (const lang of ["nl", "de", "fr"]) {
    assert.deepEqual(Object.keys(T[lang]).sort(), Object.keys(T.en).sort(), lang);
    for (const k of Object.keys(T.en)) assert.equal(spots(T[lang][k]), spots(T.en[k]), `${lang} ${k}`);
  }
  // each text used exists
  for (const m of src.matchAll(/_nt\("([a-z0-9_]+)"[,)]/g)) assert.ok(T.en[m[1]] !== undefined, m[1]);
});

test("the new design unless the classic one is asked for; the choice is kept on the device until the card's own setting changes", () => {
  const C = load(), a = attrs();
  assert.equal(card(a, "nl", C, { design: undefined })._isNew(), true);          // nothing chosen: the new design
  const old = card(a, "nl", C, { design: "classic" });
  assert.equal(old._isNew(), false);
  old._setDesign("new");
  assert.equal(old._isNew(), true);
  assert.equal(card(a, "nl", C, { design: "classic" })._isNew(), true);          // the page loaded again
  assert.equal(card(a, "nl", C, { design: "new" })._isNew(), true);              // the setting changed: that counts
  const c = card(a, "nl", C, { design: "new" });
  c._setDesign("classic");
  assert.equal(card(a, "nl", C, { design: "new" })._isNew(), false);
});

test("an older browser that cannot draw the new design gets the classic one, unless it was chosen", () => {
  const a = attrs(), old = load({ supports: (p) => p !== "color" }), now = load({ supports: () => true });
  assert.equal(card(a, "nl", old, { design: undefined })._isNew(), false);
  assert.equal(card(a, "nl", old, { design: "new" })._isNew(), true);
  assert.equal(card(a, "nl", now, { design: undefined })._isNew(), true);
});

test("the sentence says what happens and until when; shadow mode says would", () => {
  assert.match(head(card(attrs())).h, /^Slaat warmte op in je vloer tot \S+/);
  assert.match(head(card(attrs({ mode: "shadow" }))).h, /^Zou warmte opslaan/);
  assert.match(head(card(attrs({ mode: "shadow" }))).w, /^Roost kijkt mee/);
  assert.match(head(card(attrs()), 2).h, /^Rust tot \S+, het blijft warm genoeg/);
  assert.equal(head(card(attrs()), 7).h, "Voorlopig is stoken niet nodig");
  assert.match(head(card(attrs({ paused_until: new Date(Date.now() + 9e5).toISOString() }))).h, /^Pauze tot/);
  assert.match(head(card(attrs({ mode: "off" }))).h, /staat uit/);
  assert.equal(head(card(attrs({ plan: [], plan_why: [], reason_code: "no_price" }))).h, "Nog geen plan");
  // a radiator house: no floor in the sentence
  assert.match(head(card(attrs({ reason_code: "store_cheap_house", plan_why: plan().map((p) => (p[0] ? ["store_cheap_house", { ct: 20 }] : ["expensive_house", { ct: 20 }])) }))).h, /in je huis/);
});

test("the plan and the pump differ: the card says so; without pump data it does not guess", () => {
  assert.match(head(card(attrs({ pump: { state: "idle" } }))).w, /draait nu nog niet/);
  assert.match(head(card(attrs({ plan: plan().slice(2), plan_why: plan().slice(2).map(() => why(false)), reason_code: "ot_below_min" }))).w, /draait nog\./);
  assert.doesNotMatch(head(card(attrs({ pump: null }))).w, /draait/);
  const lost = card(attrs({ status: [{ level: "amber", code: "weheat_missing", args: {} }] })), a = lost._hass.states[M].attributes;
  assert.doesNotMatch(lost._nScene(a, lost._nHours(a), 0), /600 W/);
});

test("blocks: hours in a row are one step, with the money of its own hours", () => {
  const c = card(attrs()), bs = c._nBlocks(c._nHours(c._hass.states[M].attributes));
  assert.deepEqual(Array.from(bs, (b) => [b.kind, b.hs.length]), [["store", 2], ["rest", 2], ["store", 2], ["rest", 2]]);
  assert.ok(Math.abs(bs[0].cost - 0.6 * 0.41) < 1e-9);
});

test("dragging keeps the order: at least <= comfort <= at most, and a period never crosses the next one", () => {
  const a = attrs({ weekly_comfort: true, comfort_week: { monday: [[420, 600], [900, 1200]] } }), c = card(a);
  assert.equal(c._nLimit(a, "night_min", 24), 20);
  assert.equal(c._nLimit(a, "comfort", 10), 19);
  assert.equal(c._nLimit(a, "store_max", 12), 20);
  assert.equal(c._nLimit(a, "day_from", 23), 21);
  c._nWeekMove(a, [0, 0, 1], 1400);
  assert.deepEqual(Array.from(c._wk.monday[0]), [420, 900]);
  c._nWeekMove(a, [0, 1, 0], 0);
  assert.deepEqual(Array.from(c._wk.monday[1]), [900, 1200]);
  c._nWeekMove(a, [0, 0, 0], 890);
  assert.deepEqual(Array.from(c._wk.monday[0]), [870, 900]);        // half an hour at least
  assert.deepEqual(a.comfort_week.monday, [[420, 600], [900, 1200]]);   // a draft: Roost's own week is untouched
  c._wkEdit = false;
  assert.deepEqual(Array.from(c._weekDraft(a).monday[0]), [420, 600]);
});

test("each tab draws in every language, for each kind of house, without holes in the text", () => {
  const houses = [attrs(), attrs({ mode: "shadow" }), attrs({ opentherm: undefined, control: "thermostat", pump: null, pump_runs: null, comfort_week: null }), attrs({ plan: [], plan_why: [], room: null, pump: null }),
    attrs({ weekly_comfort: true, comfort_week: { monday: [[1320, 360]] }, rooms: [{ name: "<b>x", temperature: 17, minimum: 18, from: 7, to: 22, active_now: true }], warm_to: 21.5, warm_until: START })];
  for (const lang of ["en", "nl", "de", "fr"]) for (const a of houses) for (const tab of ["now", "back", "energy", "comfort"]) for (const open of [null, "mode", "warm", "away", "pause", "pump", "saving"]) {
    const c = card(a, lang);
    c._tab = tab; c._open = open; c._nOpen = { table: true, cmore: true, csteer: true, csys: true };
    const html = c._nBody(c._hass.states[M], a);
    assert.doesNotMatch(html, /undefined|NaN|\[object|\{(t|v|c|a|b|n|sp|e|q)\}|<b>x</, `${lang} ${tab} ${open}`);
    assert.equal((html.match(/<div/g) || []).length, (html.match(/<\/div>/g) || []).length, `${lang} ${tab} ${open}: open divs`);
  }
});

test("warmer, pause and away go to Roost with what was chosen", () => {
  const c = card(attrs());
  const tap = (sel, data) => c._taps().find((t) => t[0] === sel)[1]({ dataset: data });
  tap("[data-nwh]", { nwh: "4" }); tap("[data-nwarm]", { nwarm: "21.5" }); tap("[data-npause]", { npause: "8" }); tap("[data-naway]", { naway: "3" });
  c._until = "2000-01-01T10:00"; tap("[data-ngo]", {});          // a moment in the past: nothing
  assert.deepEqual(JSON.parse(JSON.stringify(c.calls)), [["roost", "warm_up", { temperature: 21.5, hours: 4 }], ["roost", "pause", { hours: 8 }], ["roost", "away", { days: 3 }]]);
});

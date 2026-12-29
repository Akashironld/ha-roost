# Changelog

## Unreleased — Quatt heat pumps

**For everyone with a Quatt** — Roost now plans a Quatt heat pump (single or Duo) as well as a Weheat. The setup first
asks whose heat pump it is.

### New
- **Weheat or Quatt** as the first step of the setup. An existing Roost is a Weheat one and stays as it is.
- **Quatt**: the Quatt integration's entities (home-assistant-quatt, local CIC connection), found by their keys: the
  CIC's state, heat power, power input, flow temperatures and the OpenTherm thermostat's values
- **History from Home Assistant's statistics** for a Quatt: up to a year of hours from the long-term statistics of the
  Quatt sensors, in seconds, without a login; the seconds of heating per hour estimated from the power and, from then
  on, counted from the CIC's state (kept over restarts)
- **Starting profiles** for one Quatt outdoor unit and for a Quatt Duo; with the Quatt remote API the maximum output
  from the rating of the outdoor units
- **Electricity per hour and day** for a Quatt from the power input while it heats (it has no energy meter), the
  units' standby measured and left out
- A Quatt whose boiler gives no heat (removed, or never there) is not taken for a hybrid
- **The card's Energy tab** for a Quatt: heat, electricity and standby per hour, day, week and month, from the
  statistics of its power sensors (it has no energy meters), counted as the history import counts them
- The repair notices, the readiness texts and the heating curve advice in Quatt's own words (no Weheat app to set it
  in: the advice is for the thermostat's maximum water temperature)

### Changed
- The import of the heat pump's history and its button and service are named after neither brand (*History import*);
  the entities keep their ids

## v0.10.0 — a new card, a new icon, and setup from the phone

**For everyone** — the card has a new design that says in one sentence what your heat pump does and why, setup from the phone app no longer gets stuck, and steering over OpenTherm runs calmer.

### New
- **A new design for the card**: one sentence on what happens and why, the house with the heat it holds, the hours ahead in one graph you can slide over, and the tabs *Now*, *Look back*, *Energy* and *Comfort*. Temperatures and comfort periods can be dragged, *warmer* takes 1, 2 or 4 hours, *pause* 1 to 8 hours, *away* also a date. Everything the classic card does is in it. It is the default, also on dashboards that have the card already; for the classic one choose *Design* in the card's editor, or switch in the card on one device. An older browser that cannot draw it (iOS before 16.2) keeps the classic one
- **Warmer for a while**: *warmer* on the card, the buttons *Warm up for 2 hours* and *End warm up*, and the actions `roost.warm_up` and `roost.warm_up_end` raise the comfort temperature for a few hours; after that Roost carries on as before
- **A limit on the flow above the return** (OpenTherm, *Flow at most this far above the return*, default 5 K, 0 = off): once the heat pump runs, the flow Roost asks stays at most this much above the return, so the heat pump runs calm instead of making a short peak. The planner knows what the floor takes within it
- **A notice when the heat pump does not follow the OpenTherm box**: can be switched off under *Configure → Steering*

### Improvements
- **A new icon**: the bird on the roof redrawn in a few clear shapes, readable when small, the same in light and dark; the card shows the same bird on the roof instead of a stock one
- **The electric element in the indoor unit** (Weheat): the heat pump panel shows when it is on and its minutes, electricity and cost today and yesterday; the main sensor has them in `heater`. Its electricity was already in today's cost through the indoor unit's meter, but nowhere to be seen as such. With thermostat steering, an element that comes on after Roost raised the setpoint now lowers that day's saving
- **A thermostat entity that only shows the thermostat** (for example a template climate, #11): in active mode Roost compares its own writes with the setpoint the heat pump reports. Two writes in a row without effect give a notice, and Roost no longer counts as ready to steer. In shadow mode nothing is written, so there it cannot be seen
- **Learning the house says why it could not**: which hours are missing on which days, or which value ran out of range, instead of "no test data". Every construction year and floor area of the building register is now tested to start within bounds and to learn
- **THRM ONE firmware 1.10.1**: *Max Delta T* replaces the soft start (at most this much above the return while the box steers itself; Roost reads and sets the same value), and *Flow Setpoint Active* is 0 without heat demand. After updating, set *Max Delta T* once
- **Card**: the next change fits its tile on a phone; the look back says what Roost *asked* when it really steered; the table names the flow over OpenTherm and says a day's cost is for heating; the OpenTherm settings sit under how the heat pump is steered

### Fixes
- **Setup from the phone app** (#12): when the app came back from Weheat's login page without the setup screen, that attempt stayed open and Home Assistant refused every new one (*already in progress*) until a restart. Adding Roost again now drops the lost attempt and goes on without the login page; Home Assistant asks for the login after the setup
- **The limit on starts counts the starts already made** (OpenTherm, *At most this many starts per 24 hours*): Roost only looked at the next 24 hours, so every stop made room for a new start; with a limit of one a heat pump that started at 23:00 was still planned off at 7:00 and on again at 12:00. Now it runs on, unless the room gets clearly too cold
- **Card**: the panel on how the heat pump is controlled wraps its text instead of cutting it off, and no longer shows a half-filled sentence when the control is not known; the weekly periods show what Roost has as long as you change nothing
- **The saving over OpenTherm compares like with like**: the steady thermostat now pays for the indoor unit's pumps while it heats, as Roost's plan already did, so the saving no longer reads too low (about €0.15–0.30 a day in mild weather). The nightly check of a day leaves those pumps out, since the heat pump's own meter does too. The days still in the hourly log are worked out again after the update

### After updating
Update in HACS (turn on *Show beta versions* for Roost), or install the new `roost.zip`, and restart Home Assistant; then reload the dashboard (Ctrl+F5, or close and open the app). Your settings and what Roost learned stay. The card opens in the new design: for the classic one, choose it at the bottom of *Comfort* or in the card's editor. With a THRM ONE: flash firmware 1.10.1 and set *Max Delta T* once.

## v0.9.2 — the house model for a large old house

**For everyone using the building register, most of all in a large house built before about 1946** — the house model could stay *unknown* for good.

### Fixes
- **The house model for a large old house**: the building register's starting heat loss (from floor area and age) could lie above the highest value the house model allowed (0.6 kW/K, reached by a house from before 1946 of more than about 200 m²). Every learned model was then refused (*no test data*) and the house model stayed *unknown*, however much history was imported. The highest heat loss is now 1.2 kW/K, the most the building register can give, and a starting value beyond the limits is moved inside them
- **A leaky house is learned at its own heat loss**: a house losing more than 0.6 kW/K was held at that value, so Roost expected too little loss and preheated too little

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant. To see the house model at once instead of after the next night's learning, press *Learn now* on the Roost device (under *Configuration*).

## v0.9.1 — fewer needless starts, a fairer saving, OpenTherm fixes

**For everyone on 0.9.0, most of all with an OpenTherm box** — a start now has a cost of its own, a lower speed's COP is learned per heat pump (also in frost), the saving compares against the day as it really was, and a dozen fixes from two weeks of steering a Weheat P80 over OpenTherm.

### Improvements
- **A start has a cost of its own** (OpenTherm, *Cost of a start*, default €0.05): wear and the hour the heat pump rests after a stop, on top of a start's electricity. With a start that costs almost no electricity Roost would stop for an hour to save a cent; now it only stops and starts again when that pays more. In a replay of a cold week: 15 starts instead of 19, about the same cost
- **What a lower speed gains, learned per heat pump, also in frost**: in mild weather a lower speed has the better COP, in frost the worse one (measured on a P80: about 0.3–0.7 COP less per kW lower below 0 °C). Roost now learns both from whole hours of the unit's own meters, instead of a fixed 0.3 at every temperature, so over OpenTherm it no longer runs the lowest speed for hours in frost. In a replay of a week at around 0 °C this cost 6 % less, with about one start a day more
- **The saving compares in the house as it was that day** (OpenTherm, saved days replayed once more): the nightly replay finds the steady heat the house model missed that day (at most 1.5 kW) from the room as measured, and gives it to both Roost and the steady thermostat. Before, a house model a little too warm made the thermostat look cheaper and the day was thrown out (*temperature mismatch*); on four mild days this showed −0.5 to −1.0 € where the calibrated replay gives −0.5 to +0.2 €. A day the calibration cannot match is still left out (*calibration limit*)
- **The saving looks past the reported hours**: the warmth left in the house at the end is valued by how the plan goes on, for Roost and the thermostat alike, so storing heat late in the day no longer counts as a loss. Days with a reason to estimate are shown as estimated, and the month on the card as "about"
- **A whole planned hour off is made** (OpenTherm): Roost only bridges to the next hour at the lowest speed when less of the hour is left than the box's minimum off time, never shorter than the heat pump's own rest
- **The box's limits and Roost's alike**: the lowest and highest flow are shown and set the same on both; the minimum run and off time in their own unit; going back to the thermostat clears the box's plan and sets its curve
- **The card says how the heat pump is steered**: with an OpenTherm box Roost writes to, the control pill shows *Roost OT* and the box following Roost, and warns only on a real fallback of the box (before it could show *Heating curve* while Roost was steering)
- **The heating curve's outdoor axis is linear**: the five points of the Weheat app sit at their own temperature with a tick every 5 °C, instead of evenly over the width, where the measured hours between about -5 and 9 °C were squeezed into a narrow strip

### Fixes
- **OpenTherm replay**: each hour now uses its own mean level (the hourly log held the level of the hour before, so every change was replayed an hour late)
- **Starts on the card**: hot water, a defrost or a lost reading no longer count as a stop and a start; a pause of more than 2 hours starts a new run
- **Flow asked**: at the same level it no longer flips between two neighbouring steps
- **Settings**: *Reconfigure* reaches the options again; the energy tab shows the price in its own unit without a retry loop; a lowest output above the maximum still plans
- **Robustness**: one planning tick at a time and none after a stop; a day is never closed twice; a box that is away does not lose its options; a retry pause resets in another price period

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant, then reload the dashboard (Ctrl+F5). Your settings stay as they were; with OpenTherm, *Cost of a start* starts at €0.05 and can be changed under *Configure → Steering*.

## v0.9.0 — steering the flow temperature over OpenTherm, comfort as a range

**For everyone on 0.8.2** — comfort is a range now (at least, may warm up to, eco outside the comfort hours), and the card shows what a degree more or less would have cost. With an OpenTherm master in Home Assistant between Home Assistant and the heat pump (first: the elvinhome THRM ONE with its own firmware), Roost can now choose the flow temperature per hour itself, instead of a room setpoint on a thermostat.

### New
- **Comfort as a range**: *Comfort: at least* and *may warm up to* in the comfort hours, and *Eco: at least* outside them, instead of four loose temperatures. The comfort hours read *warm at* (Roost starts heating earlier by itself). The hard floor in the comfort hours is folded away under Advanced and follows comfort down to half a degree under it; eco above comfort is refused. The same settings as before, so nothing changes after updating
- **What eco and the top of the range would have cost**: every night Roost plans the day that is over again in hindsight (same model, weather and prices) with eco a degree lower or higher and the top of the range a degree lower or off. Once there are three days with your settings, the card shows it per week: *Last 5 days, per week: storing heat saved €2.80 · up to 22 °C makes no difference · eco 17 °C saves €0.35, a little colder*
- **The comfort range in one line** above the card's settings, with OpenTherm also the room the box heats to when Roost is gone (*box on fallback 20 °C*)
- **Settings without detours**: the menu in a new order (mode, comfort, price, solar, notifications, then the house and the steering you set once; *Close* closes). A part submitted unchanged is the way back: nothing stored, Roost not reloaded, *↩️ Nothing changed*. The electricity price is one screen (the kind and a block per kind) and the comfort hours a block per choice on the comfort screen, so another choice needs no screen in between
- **Steering: thermostat or OpenTherm** (options → *Steering*). Over OpenTherm the plan chooses a heat output per hour: off, or from the heat pump's lowest steady output up (a Weheat P80: about 2.8 kW at 900 rpm). The planner counts a start (the first 15–20 minutes run at a poorer COP), keeps whole hours off (a Weheat rests about an hour after a stop) and knows a low speed has the better COP, so it runs long and low, shifted to the cheap hours. Roost turns the level into a flow with the emitter it learned (the heating curve advice), corrects it within the hour on the heat the unit really makes, and on the lowest level stays just below the flow the unit makes so it never stops itself
- **The agreement with the master**: Roost writes the flow setpoint at least every 5 minutes (0 = no heat), watches the master's state (a notice when it is not steered by Home Assistant while Roost steers) and sets its control mode to Home Assistant while it steers, back to its own heating curve when Roost stops. The entities and their values are chosen in the options, so any OpenTherm master that keeps the same agreement works
- **Learned from the heat pump itself**: the lowest output, the emitter, the extra electricity of a start, the COP at a low speed and the rest after a stop are measured while the unit heats (also in shadow mode). The settings are only starting values, so another make or model gets its own numbers
- Shadow mode shows per hour the heat level and the flow Roost would ask (the setpoint sensor's `opentherm` attribute)
- **Why Roost asks another flow than the plan shows**: under *Roost asks* the card names its correction within the hour, e.g. *plan 30.0°, +0.5°: the heat pump makes 3.0 of 3.3 kW*, and beside the flow the heat pump makes its COP now (*heat pump now 31.4°, COP 4.8*)
- **In the card**: the steering (thermostat or OpenTherm), and with OpenTherm the lowest and highest flow, the master's minimum on/off time, at most this many starts per 24 hours, quiet hours with a highest output, the master's state and what Roost learned, with *Learn again*. The graph shows the flow on its own scale
- Hot water is left out: no learning or correcting on the flow during hot water and 15 minutes after
- **The plan on the box for when Roost is gone**: while Roost steers over OpenTherm it sends its flow per hour (and the outdoor temperature it planned with) to the box, on every new plan and else hourly. If Roost or Home Assistant goes away, a box that takes it (THRM ONE 1.9.0, action `set_plan`) runs the plan hour by hour, corrected for the real outdoor temperature, never more than 5 °C above its own heating curve and off for at most 3 hours in a row (2 below 0 °C); after the plan, or after a restart without Home Assistant, its own heating curve. A box that restarted gets the plan again at once, one that was away within 10 minutes; shadow, off or removing Roost clears it, so a box set back to Home Assistant by hand runs no old plan. Without that action nothing is sent
- **The card shows how the unit is controlled and what it does now** (card backend): heating curve or OpenTherm, checked against the unit's own steps; the unit's last state from Weheat
- **The saving in parts**: measured (heating in cheaper hours against heating evenly, own solar, the home battery: from the meters and your tariff) and worked out with the model (less electricity, with ± how far the model's energy was off). In shadow mode the replay is Roost's own plan (*would have saved*), no longer the thermostat the user set
- **Planned electricity per hour** (`sensor.<name>_planned_electricity`) for battery optimisers, with the cumulative form Predbat reads
- **Defrosting and hot water in the plan**: the share of the heat defrosting takes back, by outdoor temperature and humidity per hour ahead (learned from the defrost meter), and an empty tank top raises the next hours' hot water. The forecast is corrected with today's departure of the unit's own air sensor, fading over the next hours (on a clear calm night the weather service can be several degrees colder than the air at the unit)
- **Frost protection counted**: below 5 °C the Weheat runs its circulation pump all the time (manual 6.3), so heating adds no indoor-unit electricity then; the indoor unit's idle and running power are learned from frost-free hours only
- **The indoor unit's electricity** (its own meter, outside the Weheat COP) in today's electricity and cost, in the learning and in the plan
- **Energy tab in the card**: per hour, day, week or month from Home Assistant's long-term statistics — outdoor (mean, lowest), flow, heat (heating, hot water, lost to defrosting), electricity (heating, hot water, indoor unit, standby), the heat pump's own COP (as Weheat counts it) and all in, the number of defrosts (counted from the unit's states, estimated before), heating hours, own sun and battery (measured per hour), degree days, cost split per part, and *Performance*: the heating COP against what Roost learned this heat pump does at the same temperature and output. A CSV for a spreadsheet
- **Own sun at its export value**: solar the heat pump uses costs what it would have earned exported (the import price with net metering, less after it)
- **❄ on the plan graph**: one flake per expected defrost, and the defrosts seen in the last 48 hours under the graph

### Improvements
- **Planning over OpenTherm 20–50× faster** (0.1–0.2 s instead of 2–11 s) with the same plan, when numpy is there (it is in Home Assistant)
- **Comfort over OpenTherm**: weighed heavier below the comfort temperature, so radiators stay as comfortable as with the thermostat steering
- Cleaner code: explicit imports in the runtime, typed shared state for the type checker, a local CI script (`tools/ci_local.sh`) with a simulation regression check
- **Code in a pure core and a thin shell**: the arithmetic (meters, weather, prices, the Weheat history, the hour log, the plan in force, the card) is in `core/` as small state bundles with pure functions that run and are tested without Home Assistant; the runtime holds parts with their own state (OpenTherm, Weheat, the hour log, notices, care, the card, learning) instead of nine mixins sharing one object. Same results, checked against a golden copy of every state and 124 simulations; stored data is kept as it was
- **Home battery: one setting** *solar for the heat pump from X %* (default 50 %) instead of learned habits; *clearly better* replans and a learned COP at low speed dropped after an ablation study (fixed values, OpenTherm starting values under Advanced). The old battery settings (reserve, use, power) are not carried over: with a battery, check *solar for the heat pump from X %* once after updating
- **The card draws a third faster** (number and time formats made once) and a slide over the graph costs a fifth of what it did
- The look back's tile says *Heating electricity*; the overview's today line *Heating + indoor unit*

### Fixes
- **An hour cut off by a restart** now adds its mean thermostat setting and reading to Roost's own thermostat history when Roost saw at least half of it; it was put back over by the stored history and lost
- A weekly-schedule test failed for one hour each day (the tests' time zone crossed midnight)
- **'Ready to steer' while Roost cannot steer** (#11): the notice came for a unit on its own heating curve and a thermostat Roost cannot set (a read-only climate helper), and could not be dismissed. It now waits until the thermostat takes a target temperature and the unit does not run on its heating curve (its log says so, or it does not answer steps in the requested water temperature). On a restart the readiness now weighs the same things as at night. The notice has a choice "Do not show this again", and its text no longer claims that the heat pump follows the thermostat. Diagnostics show whether the thermostat can be set and how the unit is controlled

### Known
- With thermostat steering on radiators, the closed-loop simulations cost about 1 % more than in v0.8.2, with half the time below comfort and fewer starts: the thermostat correction now takes half the gap and fades in 3 hours instead of 6

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant, then reload the dashboard (Ctrl+F5). Your settings stay as they were; *Configure → Comfort* shows them as a range.

With an OpenTherm box: Roost sends its plan to the box only when the box has the action `set_plan` (the THRM ONE from firmware 1.9.0); older firmware works as before. On an ESPHome box, set `reboot_timeout: 0s` under `api:` and `wifi:` (a restart every 15 minutes while Home Assistant is away stops a Weheat for an hour each time), and update its firmware only while the heat pump stands still or makes hot water.

## v0.8.2 — the limit above the room always holds, the report on iPhone and iPad

**For everyone with a hybrid (a gas boiler next to the heat pump), and for everyone with a slowly following heat pump or extra rooms** — Roost could set the thermostat well above *Setpoint at most this above the room* for an hour, which on a hybrid calls the gas boiler. And the report now works in Safari on iPhone and iPad.

### Fixes
- **Setpoint far above the room** (#9): with the unit standing still and the room expected to drop below its minimum, a hybrid with a limit of 0.5 °C got 22.5 °C at a room of 20.3 °C for an hour, and its gas boiler came on. The step that refines the plan with the unit's delay (used for a slowly following unit and for extra rooms) counted going over the limit only as a cost, and a room heading below its minimum could outweigh it. The limit now holds there as it does in the rest of the planner. In closed-loop simulations this costs nothing (the cost is slightly lower) and no hour falls below a minimum more often; with a limit of 0.5 °C the room is a little more often just under the comfort temperature
- **Report in Safari on iPhone and iPad** (#7): tapping *Report* did nothing. On a phone or tablet the report now opens the share sheet (save to Files, mail, AirDrop); a computer keeps the download, now as a file Safari also saves

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant, then reload the dashboard (Ctrl+F5).

## v0.8.1 — restarts, daylight saving time and the smaller review points

**For everyone who restarts Home Assistant now and then, or has a price or solar sensor with lists per day** — a restart no longer loses the hour in progress, the twice-a-year change of daylight saving time no longer shifts prices, house use or the battery's habits by an hour, and a few rare input cases are handled properly.

### Fixes
- **A restart within an hour**: the heating electricity, cost and heat measured so far in that hour were lost, and the meter reading Roost counted from. They are now saved; back in the same hour Roost counts on. A restart over the hour closes the hour with what was seen of it, and that day's saving is not taken as complete
- **Heat stored in the floor** was restored after a restart as if no time had passed; it is now aged over the time Home Assistant was down
- **Daylight saving time**: a price sensor with a list per day (23 or 25 prices on the change days) was spread over 24 hours and tomorrow started an hour off; the house use profile and the battery's learned hours were taken by "the hour now plus i", an hour off after the change. Both now follow the real local hours
- **A future hour with only part of its price published** (a feed that ends in the middle of an hour) no longer counts as a known hour
- **Two solar forecasts** (today and tomorrow) that cover the same hours are no longer added up
- **Solar in the hour in progress** is counted as a rate over the hour, as the house use and the planner count whole hours: with a quarter of an hour left, 2 kW of sun counted as 0.5 kW
- **A weather entity in its own units** (°F, m/s, mph) is converted by those units instead of Home Assistant's
- **"Warming the floor" while nothing heats**: with the room above the setpoint the card said *warming the floor ahead of dearer hours* (or *charging the floor now*) while the heat pump stood still. Roost was keeping the setting up so the house does not cool too far before the dear hours; it now says so: *room above the setpoint: keeping 21 °C ahead of dearer hours; the heat pump waits*
- **A change by hand right after Roost's own change** (within a minute) was taken for Roost's change coming back; a change that carries a user now pauses Roost as any change by hand

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant, then reload the dashboard (Ctrl+F5).

## v0.8.0 — a plan that holds, weekly comfort, savings checked against the day

**For everyone: Roost steers more calmly, and the heat pump no longer runs in short bursts** — the plan now holds until something real changes, the planner knows the unit stops as soon as the thermostat asks nothing, and when prices, the room or the weather are missing Roost falls back to something sensible instead of leaving the thermostat wherever it was. Comfort can be set per weekday, and a saving is only shown when the replayed day matches what was measured.

### Fixes
- **Short bursts of the heat pump**: the planner counted on the unit's output fading slowly after the setpoint went down, but a unit whose thermostat asks nothing stops within minutes. Each time the unit ran, the next plan lowered the setpoint, the unit stopped, and the plan after that raised it again — on a mild night six runs of 14 to 42 minutes. The planner now has the unit stop at once when the thermostat asks for nothing (and still follow its learned delay otherwise); on a year of a Blackbird P80's hourly logs that predicts the heat 5 % better. As a safety net, Roost does not lower the setpoint within 40 minutes after the unit started
- **A heat pump that gives more than learned once Roost steers**: the response is learned from the history, often a year of the thermostat's own steady schedule. With a Tado on OpenTherm the unit gave about 1.6 times the heat that history predicted as soon as the setpoint moved, so Roost set the thermostat half a degree above the room to hold it and the house got 0.5–1 °C too warm. The nightly learning now also fits the last 7 days on their own and takes that when it clearly predicts the newest hours better (it has not seen them); this picks up a unit that answers differently after about a week of steering, and changes nothing for a unit that behaves as before
- **No price, room temperature or weather**: the thermostat stayed wherever the last plan left it, possibly a high setpoint to store heat. The plan held is kept for up to an hour; after that, without a price Roost plans on one flat price (comfort and weather, no moving to cheaper hours), and without a room temperature or weather it follows the comfort schedule. A notice comes when this lasts three hours
- **A price sensor without a forecast** planned only one hour ahead. Roost now tells from the sensor's history what it is: one price or a fixed rate per hour of the day is simply repeated; a price that changes every hour is estimated from the day-ahead prices, the way the sensor followed them, with a notice; when that does not fit, one flat price with a notice
- **Unpublished prices no longer steer the plan**: yesterday's prices are not copied into tomorrow. The plan reaches as far as prices are published and grows when tomorrow's prices come in; until then the next 24 hours' saving, cost and use are not shown
- **A thermostat change that fails** is tried again after 5 minutes (then 10, 20, …) instead of waiting the full change interval
- **Learning that fails** keeps the models, check and readiness Roost had, as its notice says
- **A heat pump meter that is briefly unavailable** no longer adds its whole reading as new use when it returns; energy without any known price is counted apart (`unpriced_kwh`) instead of as free
- **Diagnostics** no longer contain the home location inside error texts (a weather service URL)
- **Small solar surpluses** were counted as 1 kW of free solar even without a battery that fills later; now only the surplus that is really there counts (matters once export earns less than import)
- **Yesterday's saving** is yesterday's, not the last older day with one

### Improvements
- **A plan that holds**: Roost makes the plan afresh when new prices are published, when the room is clearly off what the plan expected (0.25 °C, 0.6 °C with a thermostat in half degrees), when the weather forecast or the sun for the coming hours changed clearly, when own solar clearly differs from the forecast, when you change settings, away or mode, after airing, after the nightly learning, and at least every 6 hours. In the simulations this gives the fewest heat pump starts at about the same cost and comfort. In between it keeps its setpoints and only works out again what they give. The plan sensor shows when and why the plan was made (`plan_made`, `plan_made_why`)
- **Weekly comfort periods** (Configure → Comfort → Weekly periods): several periods per weekday on quarter hours, also through midnight; off by default, the daily comfort hours stay as they were. Extra rooms that keep the house's comfort hours follow them too
- **Savings checked against the day**: a day's saving is only accepted when the replay matches the measured heating electricity (0.5 kWh and 25 %) and room temperatures (0.5 °C), the day is complete and its settings did not change; otherwise it is unavailable with the reason. The month total says which days count, which were excluded and which are missing
- **The card, renewed**: a status line with the plan held, its next change and chips only for what is going on (prices until, fallback, airing, the unit's minimum run); the room tile with the last and the coming hours, the thermostat tile with the direction of the next change and a dot while the unit heats; own solar and the hours the unit is expected to heat in the graph; the unit's starts and run length today against yesterday; and a calendar of the month's days that count for the saving (tap a grey day for the reason)
- **Weekly comfort periods in the card**: ⚙ Settings shows them as a timeline per weekday; change a period by the quarter hour, add or remove one, copy a day to the weekdays, the weekend or every day, and save — without Roost reloading. `roost.set_settings` takes `weekly_comfort` and `comfort_schedule`
- **A window sensor open**: the thermostat goes to the lowest setpoint so the unit does not heat the outdoors, and back to the plan when it closes. A fall of the room alone (without a sensor) still only pauses Roost, as it can be a false alarm
- **A notice when the house stays below its minimum** for an hour while Roost steers
- **Extra rooms** whose sensor cannot be read stay in the card's status, and the saving is then not claimed for the whole house

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant, then reload the dashboard (Ctrl+F5). Savings of days before the update have no frozen settings and are no longer counted in the month total, so this month starts again from the first complete day after the update. The next 24 hours' saving is empty in the morning until tomorrow's prices are published (around 13:00). The nightly learning refits the heat pump's response with the new stopping behaviour.

## v0.7.7 — a thermostat in half degrees, the correction from hours without sun

**For everyone whose room temperature comes from the thermostat (no room sensor), and for better forecasts for everyone** — many thermostats show the room in half degrees. Roost took that rounding for an open window and for free heat, and then hardly heated. The correction from the last hours now only learns from hours without sun, which makes the forecasts a few hours ahead better.

### Fixes
- **Window open with a thermostat in half degrees**: a room that cools a tenth past a rounding point shows half a degree less at once, and near that point the reading flips back and forth. Roost took that for airing (0.5 °C within 15 minutes) — three times in one night with every window closed. A drop now also has to be two steps of the reading: 1 °C with a thermostat that shows half degrees, 0.5 °C with a room sensor as before
- **No correction from a reading in half degrees**: a room that cooled from 20.4 to 20.0 °C read as 20.0 for six hours, which the correction from the last hours took for 0.7 kW of free heat, so the plan hardly heated. A room reading that changes in steps of 0.3 °C or more now gives no correction (a step of 0.5 °C in one hour looks like 7 kW)

### Improvements
- **Correction from the last hours**: only hours without sun count. What sunny hours missed used to be carried ahead as extra sun for a day; on a year of data that made the forecasts 6 to 24 hours ahead worse. Without it they are about 5 % better, in autumn, winter and spring alike, and cost and comfort in the simulations stay the same. The nightly learning takes over what the sun really does
- The *Plan accuracy* sensor and the diagnostics no longer show `correction_sun_m2`
- Tip: a room sensor in the room of the thermostat (*Room temperature sensor* in the settings) gives Roost tenths of a degree instead of halves

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant, then reload the dashboard (Ctrl+F5).

## v0.7.6 — a high lowest setpoint, a battery that keeps its charge, the tariff in the look back

**For everyone with a lowest setpoint above the day minimum or a home battery that keeps its charge for the evening** — a planner error with a high lowest setpoint is fixed, and a battery that holds its charge during the day is no longer counted on to cover the house. The look back report shows the tariff beside the price Roost counts with.

### Fixes
- **Planner**: with a lowest setpoint above the day minimum (for example 20 and 19.5), every plan stopped with an error once the room was cold; the lowest setting is now always allowed
- **Home battery**: a battery steered to keep its charge during the day for the evening was taken to cover the house whenever it had charge. Roost now learns from the battery's history in which hours it keeps its charge while the house uses the grid, and counts with the tariff in those hours (needs a grid meter and the battery's power, and about three days)

### Improvements
- **Look back report**: shows the tariff next to the price Roost counts with (*plan uses*). With a home battery these can differ: a kWh from the battery costs what it takes to buy it back later, plus the battery's losses

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant, then reload the dashboard (Ctrl+F5).

## v0.7.5 — no hybrid without a gas boiler, a battery charged from the grid

**For everyone without a gas boiler whose unit was taken for a hybrid, and for everyone whose home battery also charges from the grid** — Roost now asks Weheat whether a gas boiler is installed, instead of guessing from the logs. A unit that only *asked* for a boiler a few times (all-electric units do that too) stored heat at most 0.5 °C above the room since v0.7.3, so it hardly heated ahead in cheap hours. And if your home battery is also charged from the grid (by Predbat, evcc, a supplier or a schedule), you can now let the heat pump use it when that is cheaper; by default the battery stays for the house.

### Fixes
- **Hybrid heat pumps**: whether a gas boiler is there comes from Weheat's heat pump data (*boiler type*: none, on/off or OpenTherm). The hours in which the unit asked for a boiler only decide when Weheat does not say. Without a boiler *Setpoint at most this above the room* counts again; with one Roost keeps it at 0.5 °C, now also before the boiler shows up in the logs
- **Setpoint at most this above the room** now also holds for a setpoint already set: turning it down (or a room that cooled) brings a setpoint that is too far above the room down, instead of keeping it — an OpenTherm thermostat 1.3 °C above its reading asked the unit for 37 °C water instead of 32. A setpoint may stay a quarter degree past the limit, so a room a tenth cooler does not make it step down and up again
- The plan sensor shows `hybrid`; diagnostics also show the heat pump's model, boiler type and hot water tank as Weheat knows them, and what Roost learned about the battery

### Improvements
- **Home battery charged from the grid**: Roost learns from the battery, grid and solar sensors (5-minute statistics of the last two weeks) whether and when the battery charges from the grid — all it charges beyond the solar left over. In such an hour the battery supplies nothing, so extra use costs that hour's price: a cheap midday hour in which the battery charges is no longer taken for an expensive battery hour, and the floor is charged in it. A battery that is charged from the grid is steered by something that also decides when it discharges (selling in the evening peak, keeping a charge for the morning): Roost follows its usual charge per hour of the day instead of working it out from solar and the house alone. The reserve the battery is seen to stop at replaces the *reserve* setting
- **New choice under the home battery, *The heat pump and the home battery***: *Keep the battery for the house* (default, as before) or *Use the battery when that is cheaper*: energy taken from a battery that charges from the grid then costs the cheapest of its usual charging hours ahead (÷ 0.9 for the losses) when that is cheaper than the hour it would run empty; only hours after which the battery is usually not full count

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant, then reload the dashboard (Ctrl+F5).

## v0.7.4 — settings from the card without a restart, the week's saving recounted

**For everyone** — changing a temperature in the card no longer restarts Roost (the card showed *Not available* for a moment); the saving of the days Roost still keeps is counted again the current way, so this month's figure is fairer; and the table shows electricity for the past days too.

### Fixes
- **⚙ Settings in the card** (`roost.set_settings`) no longer reloads Roost: Home Assistant checks for a reload while the setting is saved, and Roost marked the change as one it takes over only after that
- **The saving of the last week** is replayed once after this update the way v0.7.3 counts it (the end counted the right way round, the steady thermostat weighed between two steps). Days before that keep the saving they had, so *this month* moves only by the days still kept; the report shows the saving in parts for yesterday right away
- **Table, last 7 days**: the kWh column shows electricity, as in the plan above it — it showed the heat delivered, three to four times as much and not comparable

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant, then reload the dashboard (Ctrl+F5).

## v0.7.3 — the saving in parts, hybrids, a steadier comparison

**For everyone who looks at the saving, and for hybrid heat pumps** — the steady thermostat Roost compares with no longer jumps half a degree too warm (which made the expected saving jump, #5), the saving is shown in parts (also what waiting for the sun saved), and a hybrid keeps its gas boiler out of storing heat.

### Fixes
- **The steady thermostat to compare with** (#5): on 0.5 °C steps the one just below fell a hair short of Roost's comfort, so a whole step higher was taken — 21 °C all day for a comfort of 20.5 °C — and the expected saving jumped by what that step costs (0.23 € one moment, 0.02 € a quarter later). When one step is a little too cold and the next too warm, the two are now weighed to exactly Roost's comfort
- **Hybrid heat pumps** (#5): when Weheat's logs show a gas boiler ran, Roost puts the thermostat at most 0.5 °C above the room, so storing heat does not call the boiler (whatever *Setpoint at most this above the room* says)

### Improvements
- **The saving in parts** (report and `roost.explain_saving`): less electricity (waiting for the sun, not overheating, warmer hours), of which in hours with sun (☀ in the table), heating in cheaper hours, and heat left at the end — they add up to the saving
- **Plan changes**: a change of the expected saving that nothing explains is no longer listed as *recalculated*; a change of the setting names its largest cause
- **House model error** is measured over the last week instead of the last three days, so a few odd days (a thermostat held by hand, a sunny weekend) no longer make it jump; the model is still chosen on the newest days
- **Reasons**: *warming the floor ahead of dearer hours (43 ct from 7:00)* for an hour that is warmer than holding the room needs but not among the cheap hours

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant, then reload the dashboard (Ctrl+F5) for the new card.

## v0.7.2 — Settings in the card open at the first tap

**For everyone who uses the card's settings** — tapping ⚙ Settings in the mode menu gave the error *required key not provided at 'option'* and closed the menu; it opens at the first tap now.

### Fixes
- **Card**: ⚙ Settings in the mode menu no longer also tries to switch the mode (an error, and the menu closed); the settings open at the first tap

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant, then reload the dashboard (Ctrl+F5) for the new card.

## v0.7.1 — slow heat pumps save again, house power stays empty

**For everyone with a slow (OpenTherm) heat pump, and everyone who emptied a sensor field** — v0.7.0 fixed how the heat left at the end is counted, but the cost Roost gives each thermostat change was still tuned to the old count, so a slow heat pump hardly moved and saved less than before; and a sensor Roost recognises by its name came back in an emptied field (#3).

### Fixes
- **Slow heat pumps** (OpenTherm, modulating): each thermostat change now counts 5 ct in the plan instead of 15 ct. In the simulations the saving against a steady thermostat is back at or above v0.6.1 in most cases (median over 28 scenarios 2.6 % → 5.3 %; a winter month with a slow heat pump 4.2 % → 6.0 %, a fixed price 0 % → 5 %). Roost changes the thermostat about 3–4 times a day (still at most once an hour), and in a cold month the room is a little more often just below comfort (about 0.3 °C·h a day), never below your minimum
- **Configure → Solar and home battery** no longer fills a field you emptied with a sensor it recognises by its name; detected sensors are only suggested for a block you have not set up yet, and a sensor with *battery* in its name is never taken for house power (#3)
- **Away**: while the house is still empty at the end of the plan, Roost only needs the away minimum then, not the comfort temperature — it no longer keeps an empty house warm for nothing

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant. If house power came back after you emptied it, empty it once more in *Configure → Solar and home battery*.

## v0.7.0 — where the saving comes from

**For everyone** — the report shows per hour where the saving comes from and why the plan changed (#1); houses that warm up quickly (radiators) no longer heat ahead on a fixed price (#4). Yesterday's saving is now counted fairly: a house left colder at the end of the day is no longer counted as a saving, so the figure can be lower than before.

### Fixes
- **Fast houses** (radiators, a short delay): the planner threw away heat still on its way to the room, so it thought the room would sink and planned higher than needed — with one fixed price it heated ahead for nothing (#4)
- **A fixed price** is never called cheap or expensive in the reasons any more (#4)
- **Heat left at the end** was counted the wrong way round in the replay of yesterday and in the planning of slow (OpenTherm) heat pumps: a colder house at the end looked like a saving. Now a colder house counts as heat to buy back later. The saving of yesterday and this month can be lower than before; slow heat pumps no longer turn down the next morning only because it looked cheaper
- **The steady thermostat** Roost compares with is on the same 0.5 °C steps as the plan, as a real thermostat is; between them it made an even plan look more expensive

### Improvements
- **Where the saving comes from** (#1): the report (*Look back → Report*) shows per hour for yesterday and the next 24 hours what Roost does beside the steady thermostat (setting, room, kWh, cost, saved) and what the state at the end still costs; the same as `roost.explain_saving` (day: `yesterday`, `next_24h` or a date of the last week) and in the diagnostics
- **Plan changes** (#1): every new plan that changes the setting for now or the expected saving by 5 ct or more is kept for two days with the setting and the saving before → after and why: new prices published, prices changed, weather forecast changed, room off from what was expected, correction from the last hours, settings, estimated prices left out, or a new hour
- **Estimated prices**: hours whose price is not published yet are filled in from a day earlier; Roost no longer changes the thermostat because of them — when only the estimates would make it do something else now, it plans as if those hours cost the average of the known prices

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant, then reload the dashboard (Ctrl+F5) for the new card. The saving per hour of yesterday appears after the first midnight, plan changes from the first new plan on.

## v0.6.1 — a field left empty stays empty

**For everyone who changes settings** — a sensor left empty in *Configure* (house power, solar, battery, room or window sensors) is now really gone; before, the one chosen in the setup came back (#3).

### Fixes
- A field left empty in *Configure* no longer falls back to what was chosen in the setup (#3)

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant. If you cleared a field before, it is gone now; nothing else to do.

## v0.6.0 — plan table, heating curve advice

**For everyone** — see why Roost plans each hour, the plan as a table, and the heating curve your house needs; the electricity and cost of today survive a restart (#2). After updating Roost reads the past year of hourly logs from Weheat once more (about half an hour, in the background).

### Fixes
- **Today's heating electricity and cost** no longer start at zero after a restart of Home Assistant (#2)
- **Learning**: the newest heating days count as *the house changed* only when they lie within 60 days and the test days were heated — in autumn the 30 newest heating days reached back to spring and a season was taken for a changed house; a model taken that way is replaced by the year's model
- **Learning**: the generic starting house no longer replaces a learned model on mild days without heating, and Roost does not learn when the newest hours are missing (just after a start)
- **Cheap and expensive** in the reasons are judged on the price the planner counts (own solar, the battery's refill cost or the tariff), so a reason no longer calls 46 ct cheap while the battery supplied at 29 ct
- The look back's 24 h / 48 h / 7 d buttons no longer jump back to the plan

### Improvements
- **Why each hour** (#1): a line under the plan says why the hour under your finger is what it is; the sensor carries a reason per hour (`plan_why`)
- **Table**: the plan per hour — hours with the same setting and reason on one line, with setting, room expected, tariff, kWh and why — and the last 7 days per day: planned and set, room measured and expected, price, heat, why, changes by hand and windows open
- **Heating curve advice** (*Curve* in the card, sensor `heating_curve_advice`): the flow temperatures your house needs as the five points of the Weheat app, from your heat loss, your floor or radiators and the heat pump's own logs; beside them what the house needs without margin and what the heat pump really made (and whether under OpenTherm or its curve), the zone where it cycles, and the curve it has now when Weheat gives it
- **Card**: tap the mode label to switch Off / Shadow / Active (Active asks twice), pause 2 hours or resume; the Planned tile shows the next change and opens the table; the Thermostat tile opens the thermostat's controls; the Roost icon opens the integration; a warning when Roost steers while its check has not passed
- **House power is optional**: without it Roost learns the usage per hour from grid power + solar power (+ battery power); the setup explains the field
- **Weheat history**: the flow and return temperature, thermostat demand, backup heater, gas boiler, compressor limits and errors are kept per hour (for later use without a new import); 13 months are kept; new fields are read from the hourly logs only, so that takes half an hour instead of hours
- Helper sensors (Weheat import, its progress, energy value, heat pump model, heating curve advice) are hidden in entity lists; the card still uses them
- **Away** (card menu or `roost.away`): only a minimum (default 16 °C), no comfort hours, warm again in time; `roost.home` ends it
- **Settings from the card**: tap the mode label → ⚙ Settings for every temperature and the comfort hours with − / + (`roost.set_settings`); they are the same settings as *Configure → Comfort*
- The first view of the card is called **Overview**
- **Heating curve view**: the five points evenly over the width, every steady hour as a dot, dashed where the line is calculated or in the cycling zone, and an indoor temperature − / + to see the advice for a warmer or cooler house (what if)
- **Notifications** (off until you choose where they go, *Configure → Notifications*): thermostat unreachable or not changeable, check no longer passing while steering, learning failed, Weheat login needed; optionally a weekly summary on Monday morning
- **Where the heating electricity came from**: own solar, home battery or grid, per day in the table and over the look back's period (hot water not counted)
- **Why a day cost more** than a steady thermostat: the table says it per day
- When Roost stops steering (Shadow, Off or removed) the thermostat goes back to your comfort temperature; an unreachable thermostat is left alone and a repair notice says so, as do repeated failures to change it

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant, then reload the dashboard (Ctrl+F5) for the new card. Roost then reads the past year of hourly logs from Weheat once more (about half an hour); the heating curve advice appears after that.

## v0.5.6 — window open, German and French

**For everyone** — Roost now recognises airing: it waits instead of heating the outdoors, and does not learn from it.

### Improvements
- **Window open**: a fast drop of the room temperature (0.5 °C within 15 minutes) or a window/door sensor you chose (optional, *Configure → The house*) means a window is open. Roost does not change the thermostat until the room is back (at most three hours), the card says *window open: Roost waits*, and those hours are left out of the correction, the self-check, the heat pump's response and the house model. The look back marks it
- The hourly log is saved every hour, so a restart, crash or power cut loses at most an hour of the look back
- **German and French**: the setup, the settings, the notices and the card
- *Ready to steer* in mild weather no longer flips between nights: the heating weeks are fixed calendar weeks, and the verdict rests on the medians over 8 weeks (with at least 4 passing on their own)
- The README shows the card; the simulations add a winter month (28 days with a cold week: 3.8–8.8 % saving, never below the minimum); the diagnostics hold the full week of hours

### Fixes
- The card's address carries a fingerprint of the file, so a browser fetches the card again whenever it changed — also after installing a zip over the same version

## v0.5.5 — look back

**For everyone** — see what Roost planned beside what happened: a look back in the card, a log of every change and why, a report to keep.

### Improvements
- **Look back in the card**: the switch *Ahead / Look back* in the header shows the last 24 hours, 48 hours or 7 days in the same place: the thermostat setting beside what Roost planned, the measured room beside what Roost predicted 6 hours earlier, the tariff and the heat per hour, changes by hand and mode changes marked. Four numbers on top: cost and saving, how well the room was predicted, minutes below comfort, changes by Roost and by hand
- **Log** (folded): every change with its reason, and what happened an hour later against what was expected
- **Report**: a page with the period's numbers, graph, log and days, made in your browser
- **Day numbers** for 60 days: electricity, heat, COP, cost, saving, comfort, changes, how well the plan predicted
- New sensors with history: *Room expected in 6 hours* and *Heat planned this hour* — beside the room sensor in any history graph
- Card options `view: history` (a second card that opens in the look back) and `history: false`

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant. The look back fills from then on: Roost now keeps a week of hours.

## v0.5.4 — built-in day-ahead prices, Zonneplan

**For everyone with a dynamic contract** — no price sensor needed any more: Roost can fetch the day-ahead prices itself. And Zonneplan's price sensor now works.

### Improvements
- **Day-ahead prices built in**: under *Electricity price* choose *Dynamic, day-ahead prices built in*. Roost fetches the day-ahead (EPEX) prices per quarter hour from Energy-Charts — no sensor or account — and plans with your supplier's formula: day-ahead × multiplier + fixed amount (Netherlands: multiplier 1.21, fixed amount (purchase fee + energy tax) × 1.21). Export can have its own formula once net metering ends
- **Zonneplan**: the forecast of *Current electricity tariff* (per hour) and *Current quarter hourly electricity tariff* is read; Roost matches the forecast's scale to the sensor's own value (Zonneplan keeps its forecast in 1e-7 euro)
- Any price forecast in other units than its sensor is scaled the same way

### After updating
Update in HACS (or install the new `roost.zip`) and restart Home Assistant. To use the built-in prices: *Settings → Devices & services → Roost → Configure → Electricity price*.

## v0.5.3 — log in with your Weheat account

**For everyone on 0.5.2** — Roost now logs in to Weheat itself: after updating, click *Re-authenticate* at Roost once. Also a calmer night forecast after a sunny day, a settings menu that stays open, and *Ready to steer* in mild weather.

### Improvements
- **Log in with your Weheat account**: in the setup, after the first screen, Weheat's login page opens — nothing to fill in (Roost uses the app registration the Weheat integration already has). Roost keeps and refreshes that login itself and no longer borrows the Weheat integration's token; when Weheat no longer accepts it, Home Assistant shows *Re-authenticate*. The choice under *Reconfigure → Weheat login* is gone
- **Ready to steer in mild weather**: when the last week had too little heating, Roost judges itself on the last 8 heating weeks of the past year (6 have to pass) instead of waiting for the heating season; *Configure → Mode* says what it was checked on
- **Settings menu**: each part saves and brings you back to the menu (*✅ Saved: …*); *Done* closes. Solar and the home battery are one screen, a block each with its tick and its sensors (before, the sensors only came after submitting the ticks)

### Fixes
- **The room hardly cooling at night in the plan**: after a sunny afternoon (sun on the facade, or on the room sensor) the correction from the last hours added up to 1 kW all night. What sunny hours miss now counts as extra sun — it follows the sun ahead and is gone at night; only what dark hours miss stays a constant correction
- The reason said *charging the floor on own solar* while no heat went in (the room at 24 °C, the thermostat at 21): with no heat planned and the room above the setpoint it now says *warm enough*
- *Expected ready to steer* said a date when the heating pace could never fill a week; now *when the heating season starts*
- Roost's background work (import, learning) stops cleanly with Home Assistant

### After updating
Install the new `roost.zip` as in [docs/TESTERS.md](docs/TESTERS.md) and restart Home Assistant, then *Settings → Devices & services → Roost → Re-authenticate*, and log in with your Weheat account.

## v0.5.2 — first beta for testers

**For the private beta testers** — the first version to install: everything in the sections below, in one beta.
Roost starts in shadow mode and only steers when you switch it on.

### Changes
- **Install and update without HACS** while the repository is private: [docs/TESTERS.md](docs/TESTERS.md). Every
  release now comes with `roost.zip` (the integration folder) and is marked as a pre-release until 1.0
- What changed before this version is in the sections below

### After updating
First install: follow [docs/TESTERS.md](docs/TESTERS.md), then the [guide](docs/GUIDE.md) from section 4.

## v0.5.0 — beta (unreleased)

- Weheat history within Weheat's limits for developers (logs at most every 2 minutes, energy logs at most every half
  hour): a month per call (longer is refused), newest month first, Roost learns after the first month and the rest
  comes in the background (a year takes some hours); a restart carries on where it was; from the commissioning date
  at most a year back. Every call is in the event log
- Learning: never more than a year; recent heating counts most — counted in heating days, so a summer without heating
  does not age last winter; days without heating count a quarter; a model of only the newest heating days takes over
  when it clearly predicts better (a house that was insulated)
- Mode in Roost itself: *Configure → Mode* shows what the self-check says (plan error, heating hours, heat, follows,
  lever) and switches off / shadow / active; a *Ready to steer* binary sensor; the card shows a *Let Roost steer*
  button when it is ready (click twice)
- Calmer: a thermostat change has to be worth more (about 1–2 a day instead of ~5), and the comfort temperature weighs
  more, so fewer changes do not cost comfort — chosen with closed-loop simulations of eight kinds of houses
  ([docs/SIMULATIONS.md](docs/SIMULATIONS.md), `tools/sim/sim.py`)
- The saving shown is against a steady thermostat that is as comfortable as Roost's plan (it could be colder before,
  which made a comfortable plan look expensive)
- A setup and user guide ([docs/GUIDE.md](docs/GUIDE.md)); the README is now a front page with a quick start
- When it expects to be ready to steer: after the import, at the next self-check, after more heating, in the heating
  season — or which setting blocks it. In *Configure → Mode*, the card and the *Ready to steer* sensor
- How far the Weheat import is: sensor *Weheat import progress* (%), and "3 of 12 months, done around 13:40" in
  *Configure → Mode* and on the card. The time of the last Weheat call is kept, so a restart during the import still
  keeps Weheat's limits
- The self-check uses the newest week of the last two months with enough heating when the last week had too little
  (mild weather, right after the import), so Roost can say right away whether it is ready; a spring week is not
  used to judge steering in autumn
- Optional: Roost's own Weheat login (*Reconfigure → Weheat login*): log in with your Weheat account on Weheat's page,
  nothing to fill in (Roost uses the app registration the Weheat integration already has). Roost keeps and refreshes
  it itself, so the import never waits for the Weheat integration's login. Default stays the Weheat integration's
  login
- Hours the heat pump heated without the thermostat asking (the room well above its setpoint, beyond what the learned
  response explains — e.g. its own heating curve in spring and autumn) are left out of learning the response and of
  the self-check, and counted (*unfollowed_hours*)
- The heat pump's response fit leaves out its worst 10 % of windows (cooking, a door open, the unit doing something
  else), so a few odd hours do not steer it
- Simulations of seven more kinds of houses and prices (old house, new build, apartment, cold snap, volatile prices,
  a heat pump that responds differently than learned, autumn with an own heating curve): 1.5–10 % saving at about the
  steady thermostat's comfort ([docs/SIMULATIONS.md](docs/SIMULATIONS.md))
- A house that changed (insulated): the heat pump's response is learned from the new house's days only, like the
  house model (in the simulation it was too cold before: 15–20 °C·h a week below comfort, now ~1)

## v0.4.1 — setup by subject (unreleased)

- Setup and options by subject: the heat pump and thermostat, the house, the electricity price, solar and home
  battery (two ticks first: only the fields for what the house has), comfort with the regulation and the weather
  folded away under *Advanced*. The options menu shows what is set now; each part saves when submitted
- Likely entities are filled in: the thermostat (a climate entity that heats and does not cool), the room sensor (in
  the thermostat's area, else the living room), price sensors with a forecast, solar/grid/battery/house power of one
  inverter, solar forecasts
- Bug reports: Roost keeps an event log (every thermostat change and why, changes by hand, mode, learning, import,
  repairs, plans it could not make, errors; the last 300, kept over restarts) and its last warnings and errors; the
  diagnostics download now holds those, the versions, the state of every entity Roost reads and the inputs of the
  current plan (to replay it), without the home location. The bug report form explains how to get it
- Comfort settings filled in from the thermostat's last days: the comfort hours, the comfort temperature, the night
  minimum (at most 1.5 °C below comfort: a heat pump does badly with a deep setback)

## v0.4.0 — extra rooms (unreleased)

- Extra rooms the heat pump also heats (radiators upstairs, a bedroom): *Add room* on the integration page, with a
  sensor and a kind (bedroom, kids' room, study, bathroom, other) that sets a minimum and its hours; outside them the
  room may be cool. Roost learns per room how it cools and warms, keeps the minimums in the plan, shows the rooms on the
  card and raises a repair when a room keeps staying too cold
- Needs Home Assistant 2025.3 or newer (rooms are config subentries)

## v0.3.6 — fixed price contracts, comfort suggestions, sun on the facades, internal gains per hour, building register (unreleased)

- Price: dynamic (a price sensor, as before) or a fixed contract: one rate, optionally a low rate with its hours and
  the weekend, optionally a fixed export price (empty = net metering)
- Comfort suggestions: changes made by hand while Roost steers are remembered; when the same kind of change comes back
  on three different days within two weeks, a repair suggests a setting (warmer or cooler in the day, comfort hours
  earlier or later). One click to accept, or ignore it — never changed by itself
- Sun on the facades: the weather now includes direct and diffuse radiation; the house model tries every facade
  direction (east to west, half and fully vertical) next to global radiation and keeps the one that predicts alternate
  weeks best (the author's house: south-east, about 5 % better)
- Internal gains per hour of the day (cooking, people, a thermostat in the sun), at half strength and at most 1 kW,
  kept only when it predicts better
- The weather archive is read again once, for the direct and diffuse radiation
- Optional (off by default, the Netherlands only): building data from the BAG through PDOK, looked up once at the
  home location — construction year and floor area give starting values for the house model, the outside walls
  (walls shared with neighbours left out) limit the facade directions tried. No address is kept; off removes it.
  Not used when the home location is not in or within 25 m of the dwelling; for flats only year and area
- Options: each part saves when it is submitted (the separate *Save* step was easy to miss)
- Weheat import: a status with translated states (done, importing, waiting for the Weheat login, failed)
- Comfort option *Lowest thermostat setting* (default 19 °C): Roost never sets the thermostat lower — also what
  stays on it if Home Assistant is down (it was the night minimum − 1, at most 18)
- Own record of the thermostat's setpoint and reading per hour (120 days), for hours the Weheat logs do not have it
  (an on/off thermostat): the response and the self-check then learn as well
- Repair when changes Roost did not make come back at the same time every day (a schedule in the thermostat, or
  another automation); those changes do not count for comfort suggestions
- Repair when the learned response shows the setpoint hardly moves the heat pump (its own heating curve); not ready
  to steer then
- Setting *Heat emitters* (floor heating, radiators, both): starting values for the house (buffer, delay) and the
  COP, and the wording (the floor, or the house, as the buffer)
- Card: under *Planned* the room temperature expected with it (the planned setpoint is a thermostat setting and
  may be well below the room for a slow unit); clearer reasons: charging the floor, living off the heat in the floor

## v0.2.0 — self-learning: self-check, correction, response to the thermostat, hot water (unreleased)

- Self-check every night: the last 7 days replayed with the setpoints that were really on the thermostat (so it also
  works in shadow mode); the room 1, 6 and 24 hours ahead and the heat and electricity against the meters. New sensor
  *Plan accuracy*; when Roost predicts well enough over enough heating hours and the heat pump follows the thermostat,
  a repair *ready to steer* offers to switch to active (your decision; never automatic)
- Correction from the last hours: when the room got warmer or colder than predicted (sun, visitors, an open window),
  the plan takes that as extra heat, fading out over the coming hours
- The heat pump's response to the thermostat is learned from the Weheat logs (which now include the setpoint and the
  thermostat's own reading per hour). An OpenTherm thermostat modulates: the unit asks for about the house's loss plus
  a gain per degree below the setpoint and follows with a delay (the author's unit: 0.9 × loss + 1 kW per °C, 35 % of
  a change per hour; it kept heating with the room a degree above the setpoint). Also learned: how the thermostat reads
  against the room sensor, the lowest steady output and the COP while cycling below it
- Planner: for a unit that follows slowly, the plan from the search is improved with the real delay (blocks of 1–4
  hours), starting also from a steady thermostat, so it never plans worse than that; the shown plan follows the delay
  from the unit's measured output; "setpoint at most 1 °C above the room" and the steady thermostat to compare with now
  count from what the thermostat reads (the setpoints shown are thermostat settings)
- Hot water: the share of each hour of the week the unit spends on hot water (schedule, legionella) is learned; the
  planner knows no space heating happens then and heats before or after
- Every night the hours since the last Weheat import are read (read-only) before learning; an install imported by an
  older version reads its history again once, for the setpoints
- Card: plan error 6 h and *ready to steer* in the footer

## v0.1.2 — compact card, reasons in your language, prices beyond the forecast (unreleased)

- Card: `compact` option (header and tiles only, for a wall tablet); a `show_…` option set yourself still wins
- Card: the reason and the decision now follow your language (English, Dutch); the planned-setpoint sensor gets
  `reason_code`/`reason_args` and `decision_code`/`decision_args` next to the English text
- Prices: hours the price forecast does not reach yet (tomorrow's day-ahead prices arrive in the afternoon) get the
  price of the same hour a day earlier (remembered, and read from the recorder at start-up) instead of the last known
  price for the whole night
- Card: the bars show the import tariff; hours with a guessed price are faded; sliding over the graph also shows the
  price the planner counts when that differs (the home battery's refill cost, or own solar)
- Weheat lookup uses `DeviceEntry.config_entry_id` where Home Assistant has it (`config_entries` is deprecated)

## v0.1.0 — first version (unreleased)

Roost: smart heating planner for Weheat heat pumps.

- 24-hour plan of thermostat setpoints (dynamic programming over room temperature and the heat stored in the floor),
  planned over 36 hours, renewed every 15 minutes; never more than 1 °C above the room (lukewarm water, high COP)
- Stores heat when an hour is cheap or solar earns little and an expensive one follows; the only setting is how warm
  the house may get while storing
- House model learned every night (heat loss, storage, floor lag, solar gain, wind, internal gains), checked on the
  temperatures and the daily energy balance; adopted only when it predicts better
- Heat pump model: COP against outdoor temperature and output, outdoor-sensor bias, maximum output (Blackbird P80/P60 profiles)
- Import of the heat pump's hourly history from Weheat through the Weheat integration's login (read-only)
- Own energy value per hour: real solar only (export minus battery discharge, at most the solar power), a battery that
  fills anyway, battery refill price, grid price
- Control: shadow / active, at most one change per hour, a change by hand pauses for two hours, never below the minimum
- Saving against a steady thermostat: next 24 hours, yesterday, this month
- Repairs: heat pump not following the thermostat, no room temperature, Weheat sensors missing, learning failed
- Dashboard card with the 24-hour plan, English and Dutch, light and dark theme, visual editor
- Diagnostics download

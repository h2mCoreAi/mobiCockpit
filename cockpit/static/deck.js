// ---- Deck tab: touch buttons for flying (docs/DECK_PLAN.md; the look and behaviour of docs/mockups/deck-pilot.html). The server puts this file into the page.
// State comes only from telemetry. A press is only ever sent from a button's own click or completed hold, never because a reading changed.
const Deck = (() => {
  const VIEW = $("v-deck"), HOLD_MS = 500, GAP_MS = 350, POLL_MS = 5000, LAUNCH_MS = 1500, SEND_MS = 2000, REACT_MS = 4000, SWAP_MS = 600;
  const notes = {}, owner = {}, last = {}, pending = {}, slotEls = [], byId = {};
  let pageEls = [];
  let keyView = null, keyDenied = false, polledAt = 0;

  // ---- readings
  const alive = () => pageUp && alLive();
  const flying = () => inShipNow();
  const isOn = n => !!BDEF[n][1]();
  const installed = n => !BDEF[n][2] || !!BDEF[n][2]();
  const missile = () => alive() && flying() && (fields["3.2.7.10"] ?? 0) >= 3;
  const gearWarn = () => flying() && aLv("gearup") > 0;
  const shieldsOff = () => flying() && !isOn("v_power_toggle_shields");
  // off because the ship itself does that (NAV mode, a mode change, quantum: the same rule as in alerts.py), or not known: no reason to flash or to press anything
  const shieldsAway = () => fields["3.2.12.1"] === 1 || (has(fields["3.2.12.1"]) && !fields["3.2.12.2"]) || [3, 4].includes(fields["3.2.13.1"])
    || !Object.keys(fields).some(k => k.startsWith("3.2.9."));
  const powerOff = () => alive() && flying() && Object.keys(fields).some(k => k.startsWith("3.2.9.")) && !shipPower();
  const shieldsWrong = () => shieldsOff() && !shieldsAway() && !powerOff();      // without power they cannot come on: Flight ready is the key then
  const armistice = () => !!fields["6.2.6.3"];      // seen live: no countermeasures leave the ship there
  const hasWeapons = () => Object.keys(fields).some(k => k.startsWith("4."));
  function shieldPct() {                       // null: the game sends no level
    const v = fields["3.2.10.1"];
    if (v === null || (v === undefined && !shieldFaces().length)) return null;
    return Math.round((v || 0) * 100);
  }
  const shieldsLow = () => { const p = alive() && flying() && !shieldsOff() ? shieldPct() : null; return p !== null && p < 50; };
  const shieldHelp = () => shieldsLow() && !!((keyView || {}).keys || {}).power_shields;      // only with a key set: else there is nothing to tap
  // the nose is on a jump target: the game sends a calibration only then (live, 2027-01-01, five jumps); it is gone as soon as the nose drifts off
  const linedUp = () => alive() && flying() && [2, 3].includes(fields["3.2.13.1"]) && has(fields["3.2.13.3"]);
  function count(type) {                       // 1 decoy, 2 noise; null: not sent
    let n = null;
    for (const k of listAt("4.5")) if ((fields[k + ".1"] ?? 0) === type && fields[k + ".2"] !== null) n = (n || 0) + (fields[k + ".2"] ?? 0);
    return n;
  }

  const sw = (name, on = "On", off = "Off", lit = "on") => () => !installed(name) ? {} : isOn(name) ? { t: on, l: lit } : { t: off };
  const mode = name => () => isOn(name) ? { t: "Active", l: "on" } : {};
  const weapon = (name, on, off) => () => !hasWeapons() ? {} : isOn(name) ? { t: on, l: "on" } : { t: off };
  const shields = () => {
    if (shieldsWrong()) return { t: "OFF: switch on", l: "bad", f: 1, g: 0 };
    if (shieldsOff()) return { t: "Off", g: 0 };
    const p = shieldPct();
    return p === null ? { t: "On", l: "on" } : { t: p + "%", l: p < 25 ? "bad" : p < 50 ? "warn" : "on", g: p };
  };
  const QT = { 1: "off", 2: "idle", 3: "aligning", 4: "traveling", 5: "cooldown" };      // the SDK's QuantumTravelState; the names are not in every schema
  const quantum = () => {
    const s = QT[fields["3.2.13.1"]];
    if (s === "off") return { t: "Off", g: 0 };
    if (s === "idle" || s === "aligning") {      // the game goes on saying idle while the drive spools and calibrates (seen live, 2026-12-31): the two ratios tell
      const spool = Math.round((fields["3.2.13.2"] || 0) * 100), cal = Math.round((fields["3.2.13.3"] || 0) * 100);
      if (s === "aligning" && spool >= 100 && cal >= 100) return { t: "Engaging", l: "on", g: 100 };      // comes after the tap (live, 2027-01-01): a second one could call it off
      if (spool <= 0 && !linedUp()) return s === "idle" ? { t: "Idle", g: 0 } : { t: "Aligning", l: "warn" };
      if (spool < 100) return { t: "Spooling " + spool + "%", l: "warn", g: spool, f: linedUp() };
      if (cal >= 100) return { t: "READY: engage", l: "on", g: 100, glow: 1, f: 1 };
      if (cal > 0 || has(fields["3.2.13.3"]) || s === "aligning") return { t: "Calibrating " + cal + "%", l: "warn", g: cal, f: linedUp() };
      return { t: "Spooled", l: "on", g: 100 };      // no target lined up
    }
    if (s === "traveling") { const eta = fields["3.2.13.5"]; return { t: has(eta) ? "Traveling " + Math.round(eta) + " s" : "Traveling", l: "on", g: 100 }; }
    if (s === "cooldown") return { t: "Cooling down" };
    return {};
  };
  const gearState = () => dep("3.2.8.1.2");
  const gear = () => {
    const s = gearState();
    if (s === "deploying" || s === "retracting") return { t: "Moving", l: "warn", f: 1 };
    if (s === "deployed") return { t: "Down", l: "on" };
    if (gearWarn()) return { t: "UP: lower it", l: "warn", f: 1 };
    return s === "retracted" ? { t: "Up" } : {};
  };
  const vtol = () => {
    if (!installed("v_vtol_toggle")) return {};
    const s = dep("3.2.8.1.3");
    return s === "deployed" ? { t: "On", l: "on" } : s === "deploying" || s === "retracting" ? { t: "Moving", l: "warn" } : s === "retracted" ? { t: "Off" } : {};
  };
  const counter = (id, type) => () => {
    if (keyView && keyView.on && keyView.keys && !keyView.keys[id]) return { t: "No key set" };
    const n = count(type), m = missile();
    return { t: n === null ? "" : n + " left", l: m ? "bad" : n !== null && n < 4 ? "warn" : "", f: m && n !== 0 };
  };

  // hold: true = always press and hold; "off" = only when the tap would switch it off. say: the word after a sent tap.
  const KEYS = [
    { id: "v_power_toggle", n: "All power", hold: "off", read: sw("v_power_toggle") },
    { id: "v_power_toggle_shields", n: "Shields", hold: "off", read: shields, gauge: true },
    { id: "v_power_toggle_weapons", n: "Weapons", read: sw("v_power_toggle_weapons") },
    { id: "v_power_toggle_thrusters", n: "Thrusters", hold: "off", read: sw("v_power_toggle_thrusters") },
    { id: "v_master_mode_set_nav", n: "NAV", read: mode("v_master_mode_set_nav") },
    { id: "v_master_mode_set_scm", n: "SCM", read: mode("v_master_mode_set_scm") },
    { id: "v_toggle_qdrive_engagement", n: "Quantum", read: quantum, gauge: true },
    { id: "v_flightready", n: "Flight ready", say: "Done", read: () => powerOff() ? { t: "Power is off", l: "warn", f: 1 } : {} },
    { id: "v_toggle_landing_system", n: "Gear", read: gear },
    { id: "v_vtol_toggle", n: "VTOL", read: vtol },
    { id: "v_lights", n: "Lights", read: sw("v_lights") },
    { id: "v_toggle_all_doors", n: "Doors", hold: true, read: () => !installed("v_toggle_all_doors") ? {} : isOn("v_toggle_all_doors") ? { t: "Open", l: "warn" } : /closed/.test(dep("3.2.6.1")) ? { t: "Closed" } : {} },
    { id: "v_toggle_all_doorlocks", n: "Door locks", read: () => !installed("v_toggle_all_doorlocks") ? {} : isOn("v_toggle_all_doorlocks") ? { t: "Locked", l: "on" } : dep("3.2.6.2") === "unlocked" ? { t: "Unlocked" } : {} },
    { id: "v_toggle_docking_request", n: "Docking", say: "Requested" },
    { id: "v_atc_request", n: "Call ATC", say: "Called" },
    { id: "v_light_amplification_toggle", n: "Night vision", read: sw("v_light_amplification_toggle") },
    { id: "v_ifcs_vector_decoupling_toggle", n: "Decoupled", read: sw("v_ifcs_vector_decoupling_toggle", "On", "Off", "warn") },
    { id: "v_ifcs_toggle_gforce_safety", n: "G-safe", read: sw("v_ifcs_toggle_gforce_safety") },
    { id: "v_ifcs_toggle_esp", n: "ESP", read: sw("v_ifcs_toggle_esp") },
    { id: "v_ifcs_stability_toggle", n: "Stability", read: sw("v_ifcs_stability_toggle") },
    { id: "v_ifcs_proximity_assist_toggle", n: "Proximity", read: sw("v_ifcs_proximity_assist_toggle") },
    { id: "v_ifcs_speed_limiter_down", n: "Limit \u2212" },
    { id: "v_ifcs_speed_limiter_toggle", n: "Limiter", read: sw("v_ifcs_speed_limiter_toggle") },
    { id: "v_ifcs_speed_limiter_up", n: "Limit +" },
    { id: "decoy", n: "Decoy", kp: true, cm: 1, read: counter("decoy", 1) },
    { id: "noise", n: "Noise", kp: true, cm: 2, read: counter("noise", 2) },
    { id: "v_weapon_gimbals_state_toggle", n: "Gimbals", read: () => !hasWeapons() ? {} : isOn("v_weapon_gimbals_state_toggle") ? { t: "Locked" } : { t: "Free", l: "on" } },
    { id: "v_weapon_staggered_fire_toggle", n: "Stagger", read: weapon("v_weapon_staggered_fire_toggle", "On", "Off") },
    { id: "v_weapon_pip_toggle_lead_lag", n: "Lead / lag", read: () => !hasWeapons() ? {} : { t: isOn("v_weapon_pip_toggle_lead_lag") ? "Lag" : "Lead" } },
    { id: "v_invoke_ping", n: "Ping", say: "Sent" },
    // any: also works outside a ship. kp: presses the player's own key (cockpit/keypress.py)
    { id: "v_starmap", n: "Star map", say: "Done", any: true },
    { id: "toggleEquipHelmet", n: "Helmet", say: "Done", any: true },
    { id: "toggle_flashlight", n: "Flashlight", say: "Done", any: true },
    { id: "visor_wipe", n: "Visor wipe", say: "Done", any: true },
    { id: "mobiglas", n: "MobiGlas", say: "Done", any: true },
    { id: "emote_wave", n: "Wave", say: "Done", any: true },
    { id: "emote_salute", n: "Salute", say: "Done", any: true },
    { id: "emote_point", n: "Point", say: "Done", any: true },
    { id: "emote_agree", n: "Agree", say: "Done", any: true },
    { id: "emote_disagree", n: "Disagree", say: "Done", any: true },
    { id: "v_target_hail", n: "Hail", say: "Hailing" },
    { id: "v_scanning_trigger_scan", n: "Scan", say: "Sent" },
    { id: "v_dec_scan_focus_level", n: "Focus \u2212", say: "Done" },
    { id: "v_inc_scan_focus_level", n: "Focus +", say: "Done" },
    { id: "v_toggle_mining_laser_type", n: "Laser type", say: "Changed" },
    { id: "v_mining_use_consumable1", n: "Consumable 1", say: "Used" },
    { id: "v_mining_use_consumable2", n: "Consumable 2", say: "Used" },
    { id: "v_mining_use_consumable3", n: "Consumable 3", say: "Used" },
    { id: "v_mining_use_permanent_modifier", n: "Module", say: "Done" },
    { id: "v_jettison_volatile_cargo", n: "Jettison cargo", say: "Done", hold: true },
    { id: "v_salvage_focus_all_heads", n: "All heads", say: "Done" },
    { id: "v_salvage_focus_left", n: "Left head", say: "Done" },
    { id: "v_salvage_focus_right", n: "Right head", say: "Done" },
    { id: "v_salvage_focus_fracture", n: "Fracture", say: "Done" },
    { id: "v_salvage_focus_disintegrate", n: "Disintegrate", say: "Done" },
    { id: "v_salvage_decrease_beam_spacing", n: "Spacing \u2212", say: "Done" },
    { id: "v_salvage_increase_beam_spacing", n: "Spacing +", say: "Done" },
    { id: "v_salvage_toggle_beam_spacing_axis", n: "Spacing axis", say: "Done" },
    { id: "v_salvage_toggle_gimbal_mode", n: "Gimbal", say: "Done" },
    { id: "v_salvage_reset_gimbal", n: "Reset gimbal", say: "Done" },
    { id: "target_view", n: "Target in view", say: "Sent", kp: true },
    { id: "subtarget", n: "Subtarget", say: "Sent", kp: true },
    { id: "target_unlock", n: "Unlock target", say: "Sent", kp: true },
    { id: "missiles_more", n: "More missiles", say: "Sent", kp: true },
    { id: "missiles_reset", n: "Reset missiles", say: "Sent", kp: true },
    { id: "power_weapons", n: "Weapon power", say: "Sent", kp: true },
    { id: "power_shields", n: "Shield power", say: "Sent", kp: true, read: () => { const p = shieldPct(); return shieldHelp() ? { t: "Shields " + p + "%", l: p < 25 ? "bad" : "warn", f: 1 } : {}; } },
    { id: "power_engines", n: "Engine power", say: "Sent", kp: true },
    { id: "power_balance", n: "Balance power", say: "Sent", kp: true },
  ];
  // The screens (docs/DECK_PLAN.md section 9): always five keys in a row, every row one named group, so a place means the same kind of thing everywhere.
  const PAGES = {
    flight: ["Flight", [["Start and land", "v_flightready v_power_toggle v_power_toggle_thrusters v_toggle_landing_system v_vtol_toggle"],
      ["Travel", "v_master_mode_set_nav v_master_mode_set_scm v_toggle_qdrive_engagement v_starmap v_ifcs_speed_limiter_toggle"], ["Ship", "v_invoke_ping v_lights v_toggle_all_doors v_atc_request v_toggle_docking_request"]]],
    combat: ["Combat", [["Defend", "decoy noise v_power_toggle_shields power_shields power_balance"], ["Target and missiles", "target_view subtarget target_unlock missiles_more missiles_reset"],
      ["Fight", "power_weapons power_engines v_weapon_gimbals_state_toggle v_ifcs_vector_decoupling_toggle v_master_mode_set_nav"]]],
    mining: ["Mining", [["Laser", "v_toggle_mining_laser_type v_mining_use_consumable1 v_mining_use_consumable2 v_mining_use_consumable3 v_mining_use_permanent_modifier"],
      ["Ship", "v_jettison_volatile_cargo v_scanning_trigger_scan v_invoke_ping v_toggle_landing_system v_lights"]]],
    salvage: ["Salvage", [["Heads", "v_salvage_focus_all_heads v_salvage_focus_left v_salvage_focus_right v_salvage_focus_fracture v_salvage_focus_disintegrate"],
      ["Beam", "v_salvage_decrease_beam_spacing v_salvage_increase_beam_spacing v_salvage_toggle_beam_spacing_axis v_salvage_toggle_gimbal_mode v_salvage_reset_gimbal"]]],
    scan: ["Scan", [["Scanner", "v_scanning_trigger_scan v_invoke_ping v_dec_scan_focus_level v_inc_scan_focus_level v_target_hail"],
      ["Travel", "v_master_mode_set_nav v_master_mode_set_scm v_toggle_qdrive_engagement v_starmap v_lights"]]],
    foot: ["On foot", [["Suit", "toggleEquipHelmet toggle_flashlight visor_wipe mobiglas v_starmap"], ["Emotes", "emote_wave emote_salute emote_point emote_agree emote_disagree"]]],
    systems: ["Systems", [["Power and doors", "v_power_toggle_weapons v_power_toggle_shields v_power_toggle_thrusters v_toggle_all_doorlocks v_light_amplification_toggle"],
      ["Flight computer", "v_ifcs_toggle_gforce_safety v_ifcs_toggle_esp v_ifcs_stability_toggle v_ifcs_proximity_assist_toggle v_ifcs_vector_decoupling_toggle"],
      ["Limiter and aiming", "v_ifcs_speed_limiter_toggle v_ifcs_speed_limiter_down v_ifcs_speed_limiter_up v_weapon_staggered_fire_toggle v_weapon_pip_toggle_lead_lag"]]],
  };
  // What moves to the top, and when. Four places; in each the first key whose moment it is. A key always comes up in the same place, and its own place on the screen stays and flashes too.
  const SLOTS = [
    [["v_toggle_landing_system", gearWarn], ["v_toggle_qdrive_engagement", linedUp], ["v_flightready", powerOff]],
    [["v_power_toggle_shields", shieldsWrong], ["power_shields", shieldHelp]],
    [["decoy", missile]], [["noise", missile]],
  ].map(keys => ({ keys, id: "", freeAt: 0, cell: null }));
  const onTop = id => SLOTS.some(s => s.id === id);
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  function arrange() {                         // another key never takes a place under a finger, nor right after the one before it: a tap on its way must not hit the new one
    const now = Date.now();
    for (const s of SLOTS) {
      const due = s.keys.filter(k => k[1]()).map(k => k[0]), want = due[0] || "";
      if (want === s.id || (due.includes(s.id) && fingers.size)) continue;
      if (s.id) { s.was = s.id; s.id = ""; s.freeAt = now; }
      if (!want || (want !== s.was && now - s.freeAt < SWAP_MS)) continue;
      s.id = want;
      if (!calm.matches && s.cell.animate) s.cell.animate([{ transform: "translateY(60%) scale(.8)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: 250, easing: "ease-out" });
    }
  }

  // ---- may a tap go out, and as what
  const OFF = () => appInfo.local ? "Buttons are off" : "Turn on at the PC";
  const allowed = v => !!v && !!v.on && (appInfo.local || !!v.lan);
  const needsHold = k => k.hold === true || (k.hold === "off" && flying() && isOn(k.id));
  function blocked(k) {                        // why a tap sends nothing now; "" when it may go
    if (!alive()) return "Not sent";
    if (!flying() && !k.any) return "Not in a ship";
    if (k.kp) {
      if (keyDenied) return "Not allowed from this device";
      if (!keyView) return "Not ready yet";
      if (!allowed(keyView)) return OFF();
      if (!(keyView.keys || {})[k.id]) return "No key set";
      return k.cm && count(k.cm) === 0 ? "Empty" : "";
    }
    if (!actView) return "Not ready yet";
    if (!allowed(actView)) return OFF();
    return pressName(k.id) ? "" : "Not available";
  }

  // ---- feedback
  function note(id, kind, text, ms) {
    const mine = owner[id] = {};
    notes[id] = { kind, text }; draw();
    setTimeout(() => { if (owner[id] === mine) { delete notes[id]; draw(); } }, ms);
  }
  const refuse = (id, why, ms) => { note(id, "no", why, ms || 1500); tapFail(); };
  const UNLOGGED = ["No answer", "Not allowed from this device", "Error on the PC", "Buttons are off", "Key presses are off", "Too fast"];      // answers the server writes no line for
  // the same for a tap the Deck itself turns away: it never reaches the game's log line, so the reason goes into actions.log (actions.tap_note)
  const turnAway = (id, why) => { refuse(id, why); api("/api/tapnote", { name: id, why }).catch(() => {}); };
  function launched(id) {                      // "Launched" only once the count has fallen
    const p = pending[id]; if (!p || !p.ok || p.before === null) return;
    const n = count(p.type);
    if (n !== null && n < p.before) { delete pending[id]; note(id, "done", "Launched, " + n + " left", 1100); }
  }
  async function post(url, body) {             // gives up after 2 s: a tap must never arrive late, when the tablet's Wi-Fi comes back
    try {
      const r = await api(url, body, window.AbortSignal && AbortSignal.timeout ? { signal: AbortSignal.timeout(SEND_MS) } : undefined);
      if (!r.ok) return { ok: false, say: r.status === 403 ? "Not allowed from this device" : "Error on the PC" };
      return await r.json();
    } catch (e) { return { ok: false, say: "No answer" }; }
  }

  // The game answers OK to some actions and does nothing (live, 2026-12-31: ESP, stability, proximity, door locks). Keys whose state the ship reports are watched:
  // no change within REACT_MS (the thrusters took 3 s) and the key says so. It only looks; it never sends anything.
  const WATCH = ["v_power_toggle", "v_power_toggle_shields", "v_power_toggle_weapons", "v_power_toggle_thrusters", "v_toggle_landing_system", "v_vtol_toggle", "v_lights", "v_toggle_all_doorlocks", "v_light_amplification_toggle",
    "v_ifcs_vector_decoupling_toggle", "v_ifcs_toggle_gforce_safety", "v_ifcs_toggle_esp", "v_ifcs_stability_toggle", "v_ifcs_proximity_assist_toggle", "v_ifcs_speed_limiter_toggle",
    "v_weapon_gimbals_state_toggle", "v_weapon_staggered_fire_toggle", "v_weapon_pip_toggle_lead_lag"];
  const watched = {};                          // id -> { was, token }: the state before the tap, until it changes or the time is up
  const stateOf = id => id === "v_toggle_landing_system" ? dep("3.2.8.1.2") : id === "v_vtol_toggle" ? dep("3.2.8.1.3") : String(isOn(id));
  function look() {                            // on every update, so that a change there and back counts too
    for (const id in watched) if (!alive() || !flying() || stateOf(id) !== watched[id].was) delete watched[id];
  }
  function watch(id, was) {
    const w = watched[id] = { was }; look();
    setTimeout(() => { look(); if (watched[id] === w) { delete watched[id]; if (shown() && slotEls.concat(pageEls).some(e => e.k.id === id)) turnAway(id, "No change"); } }, REACT_MS);
  }

  // the only place that sends a press; called from a button's click or completed hold and from nowhere else
  async function press(k) {
    if (locked || curTab !== "deck") return;
    const why = blocked(k); if (why) return turnAway(k.id, why);
    const now = Date.now(); if (now - (last[k.id] || 0) < GAP_MS) return;
    last[k.id] = now;
    const was = WATCH.includes(k.id) ? stateOf(k.id) : null;
    const name = k.kp ? "" : pressName(k.id), p = k.cm ? pending[k.id] = { type: k.cm, before: count(k.cm), ok: false } : null;
    note(k.id, "sent", "Sent", 900); tapSound();
    const mine = owner[k.id];
    const r = k.kp ? await post("/api/key", { key: k.id }) : await post("/api/action", { press: name });
    if (p && pending[k.id] !== p) return;          // a newer tap has taken over
    if (!r.ok) { if (p) delete pending[k.id]; if (UNLOGGED.includes(r.say)) return turnAway(k.id, r.say); return refuse(k.id, r.say || "Not sent", 2500); }
    if (!p) { if (owner[k.id] === mine) note(k.id, "done", k.say || "", 1100); if (was !== null) watch(k.id, was); return; }
    p.ok = true; launched(k.id);
    setTimeout(() => { if (pending[k.id] !== p) return; launched(k.id); if (pending[k.id] !== p) return; delete pending[k.id]; turnAway(k.id, armistice() ? "Blocked in armistice" : "No launch seen"); }, Math.max(0, now + LAUNCH_MS - Date.now()));
  }

  // ---- buttons
  function make(k, parent, strip) {
    const b = el("button", "deck-key"), name = el("b", "", k.n), state = el("i"), tag = el("em");
    b.type = "button"; b.append(name, state);
    if (k.gauge) b.append(el("u"));
    b.append(tag);
    let timer = 0, held = false, fired = false, byKey = false;
    const stop = () => { clearTimeout(timer); timer = 0; b.classList.remove("holding"); };
    const away = why => { turnAway(k.id, why); if (why === OFF()) askControl(); };      // on the PC it asks at once; this tap is not sent later
    const start = () => {                      // after half a second every press counts, also on a key that needs no hold: a tablet sends no click after a long press
      fired = false; if (timer) return;
      const need = needsHold(k); held = !locked && !blocked(k) && need;
      if (held) b.classList.add("holding");
      timer = setTimeout(() => {
        stop();
        if (!b.isConnected || curTab !== "deck" || document.hidden || (strip && !onTop(k.id))) return;
        fired = true;
        if (locked) return turnAway(k.id, "Locked");
        const why = blocked(k); if (why) return away(why);
        if (need && !needsHold(k)) return turnAway(k.id, "Already off");      // it changed under the finger: never send the opposite of what was meant
        if (!need && needsHold(k)) return turnAway(k.id, "Already on");
        press(k);
      }, HOLD_MS);
    };
    b.addEventListener("pointerdown", e => {
      if (e.button > 0) return;
      // a finger is captured by the key it lands on: let go of it, so that sliding off cancels the hold
      if (b.hasPointerCapture(e.pointerId)) b.releasePointerCapture(e.pointerId);
      start();
    });
    for (const e of ["pointerup", "pointerleave", "pointercancel", "blur"]) b.addEventListener(e, stop);
    b.addEventListener("keydown", e => {
      if (e.key !== "Enter" && e.key !== " ") return;
      if (e.repeat) return e.preventDefault();
      fired = false; held = false;
      if (!locked && !blocked(k) && needsHold(k)) { e.preventDefault(); byKey = true; start(); }
    });
    b.addEventListener("keyup", e => {
      if (!byKey || (e.key !== "Enter" && e.key !== " ")) return;
      e.preventDefault(); byKey = false; held = false;
      if (timer) { stop(); turnAway(k.id, "Keep holding"); }
    });
    b.addEventListener("click", () => {
      const done = fired; fired = false; held = false;
      if (done) return;
      if (locked) return turnAway(k.id, "Locked");
      const why = blocked(k);
      if (why) return away(why);
      if (needsHold(k)) return turnAway(k.id, "Keep holding");      // also a click that came without a press on the key
      press(k);
    });
    parent.append(b);
    (strip ? slotEls : pageEls).push({ k, b, state, tag, strip, sig: "" });
    return b;
  }

  // ---- the strip's words
  function offHint() {
    if (locked) return "Locked: press Lock in the full page to unlock";
    if (keyDenied) return "Some buttons are not allowed from this device";
    if ((actView && !allowed(actView)) || (keyView && !allowed(keyView))) return appInfo.local ? "Some buttons are off: tap one to turn them on" : "Some buttons are off: turn them on in Settings on the PC";
    return actView && actView.error && actView.say ? actView.say : "";
  }
  function words() {
    if (!pageUp) return ["bad", "No connection to mobiCockpit", "Taps are thrown away, not saved up"];
    if (!alive()) return ["bad", "No connection to the game", "Taps are thrown away, not saved up"];
    const title = PAGES[page][0], off0 = offHint();
    if (!flying()) return ["", page === "foot" ? title : "Not in a ship", off0 || (page === "foot" ? reason() : "These keys work from a ship")];
    const off = offHint(), with_ = s => [s, off].filter(Boolean).join(" \u00B7 "), p = shieldsOff() ? null : shieldPct();
    if (missile()) return ["bad", "MISSILE", with_(shieldsOff() ? "Shields are off" : p === null ? "" : "Shields " + p + "%")];
    if (shieldsWrong()) return ["bad", "Shields are off", off || "Tap to switch them on"];
    if (p !== null && p < 25) return ["bad", "Shields " + p + "%", off || lowSay()];
    if (gearWarn()) return ["warn", /ing$/.test(gearState()) ? "Gear moving" : "Gear is up", with_("Low and slow")];
    if (p !== null && p < 50) return ["warn", "Shields " + p + "%", off || lowSay()];
    const top = computeAlerts().sort((a, b) => b.level - a.level)[0];
    if (top && top.level === 2) return ["bad", top.text, off];
    if (linedUp()) { const q = quantum(); return q.glow ? ["go", "Jump ready", off || "Tap Quantum to engage"] : q.l === "on" ? ["", "Engaging", off] : ["warn", q.t, off || "Keep the nose on the target"]; }
    if (powerOff()) return ["warn", "Power is off", off || "Flight ready starts the ship"];
    return ["", title, off || reason()];
  }
  const lowSay = () => shieldHelp() ? "Tap Shield power" : "Nothing to press: they are on";

  // ---- drawing: only while shown, and only what changed
  const shown = () => curTab === "deck" && !document.hidden;
  async function poll() {
    polledAt = Date.now();
    await actCall();
    try {
      const r = await api("/api/key");
      keyDenied = r.status === 403;
      keyView = r.ok ? await r.json() : null;
    } catch (e) {}
    draw();
  }
  const sayBox = el("div", "deck-say"), sayHead = el("b"), saySub = el("small");
  let saySig = "";
  function draw() {
    if (!shown()) return;
    follow(); arrange(); layout(); paintBar();
    if (Date.now() - polledAt >= POLL_MS) poll();
    for (const id in pending) launched(id);
    look();
    const live = alive(), ship = flying();
    for (const e of slotEls.concat(pageEls)) {
      const k = e.k, dead = !live || (!ship && !k.any), r = ship && k.read ? k.read() : {}, n = notes[k.id], hold = needsHold(k);
      let cls = (e.strip ? "deck-key deck-slot " : "deck-key ") + (dead ? "deck-dead " : "") + (r.l || "") + (r.f && !dead ? " flash" : "") + (r.glow && !dead ? " glow" : "") + (n ? " " + n.kind : "") + (e.b.classList.contains("holding") ? " holding" : "");
      if (e.strip && !dead && onTop(k.id)) cls += " show";
      const text = n && n.text ? n.text : r.t || "", tag = hold && !e.strip ? "hold" : "", g = (r.g || 0) + "%";
      const sig = [cls, text, tag, g].join("|");
      if (sig === e.sig) continue;
      e.sig = sig;
      if (e.b.className !== cls) e.b.className = cls;
      if (e.state.textContent !== text) e.state.textContent = text;
      if (e.tag.textContent !== tag) e.tag.textContent = tag;
      e.b.style.setProperty("--g", g);
    }
    const [l, t, d] = words(), sig = [l, t, d].join("|");
    if (sig !== saySig) { saySig = sig; sayBox.className = "deck-say " + l; sayHead.textContent = t; saySub.textContent = d; }
  }

  // ---- which screen: it follows what the player does, unless pinned. Only the picture changes: nothing here sends anything.
  let page = "flight", pinned = !!lget("deckpin", ""), resolved = "", wish = null, since = 0, why = "";
  if (pinned && PAGES[lget("deckpin", "")]) page = lget("deckpin", ""); else pinned = false;
  const reason = () => pinned ? "Pinned: this screen stays" : why ? "Here because: " + why : "Opened by you";
  const down = () => { const d = ((lastState.deaths || {}).recent || [])[0]; return !!d && !d.back_at && Date.now() / 1000 - d.t < 1800; };      // downed or dead, as on the On foot tab
  function situation() {                       // [screen, why], or null while it is not clear: then the screen stays
    if (!alive() || fields["9.1"] !== 3 || fields["9.2"] || down()) return null;
    const how = fields["6.2.1"];
    if (how === 1 || how === 2) return ["foot", how === 2 ? "you are floating" : "you are on foot"];
    if (how !== 3 || !flying() || !has(fields["6.2.2"])) return null;      // the ship's data and the role come about 5 s after sitting down
    const op = { 6: ["scan", "scanning mode"], 7: ["mining", "mining mode"], 11: ["salvage", "salvage mode"] }[fields["6.2.5"]];
    if (op && shipPower()) return op;                                      // without power the game can say mining in a ship that cannot mine (seen live)
    if (fields["6.2.2"] === 1 && fields["3.2.12.1"] === 2 && gearState() === "retracted" && !fields["3.2.8.1.1"] && !armistice()) return ["combat", "SCM, gear up"];
    return ["flight", fields["3.2.12.1"] === 1 ? "NAV mode" : gearState() !== "retracted" ? "gear down" : armistice() ? "armistice zone" : "you are flying"];
  }
  function follow() {
    const s = situation(); if (!s) { wish = null; return; }
    if (s[0] !== wish) { wish = s[0]; since = Date.now(); }
    const wait = s[0] === "combat" || (resolved === "combat" && s[0] === "flight") ? 3000 : 1000;
    if (s[0] === resolved) { if (!pinned && page === resolved && why) why = s[1]; return; }
    if (Date.now() - since < wait || missile() || VIEW.querySelector(".holding") || fingers.size) return;      // never during a missile warning or under a finger
    resolved = s[0]; if (!pinned) open(resolved, s[1]);
  }
  function open(p, because) {                  // because: "" when the player opened it; it then stays until the situation changes
    why = because || ""; if (p !== page) { page = p; build(); }
    if (pinned) lset("deckpin", page);
  }
  function pick(p) {                           // opened by hand: what goes on now is settled, so a switch that was about to come does not take the screen away again
    const s = situation(); if (s) resolved = wish = s[0];
    open(p); draw();
  }
  const fingers = new Set();                   // which ones are down: with two, the screen stays until the last is lifted
  VIEW.addEventListener("pointerdown", e => { fingers.add(e.pointerId); }, true);
  for (const n of ["pointerup", "pointercancel"]) addEventListener(n, e => { fingers.delete(e.pointerId); }, true);
  addEventListener("blur", () => fingers.clear());

  // ---- the picture: a bar with the screens, the alert strip, and the rows of the screen
  const bar = el("div", "deck-bar"), strip = el("div", "deck-strip"), box = el("div", "deck-page"), autoBtn = el("button", "deck-auto"), tabs = {};
  for (const p in PAGES) { const b = tabs[p] = el("button", "", PAGES[p][0]); b.type = "button"; b.onclick = () => pick(p); bar.append(b); }
  autoBtn.type = "button"; autoBtn.title = "Auto: the Deck follows what you do. Pinned: it stays on this screen.";
  autoBtn.onclick = () => { pinned = !pinned; lset("deckpin", pinned ? page : ""); if (!pinned) { resolved = ""; wish = null; } draw(); };
  bar.append(autoBtn);
  function build() {
    const focus = box.contains(document.activeElement); box.textContent = ""; pageEls = []; gridSig = "";
    for (const [name, ids] of PAGES[page][1]) {
      const row = el("div", "deck-row"); row.setAttribute("role", "group"); row.setAttribute("aria-label", name); box.append(el("div", "deck-name", name), row);
      for (const id of ids.split(" ")) make(byId[id], row, false);
    }
    box.style.flexGrow = PAGES[page][1].length; layout(); if (focus) tabs[page].focus();
  }
  let gridSig = "";
  function layout() {                          // the text follows the size of a key
    const b = pageEls[0] && pageEls[0].b, w = b ? b.clientWidth : 0, h = b ? b.clientHeight : 0; if (!w || !h) return;
    const fs = Math.max(11, Math.min(w * .115, h * .21)).toFixed(1); if (fs === gridSig) return;
    gridSig = fs; VIEW.style.setProperty("--fs", fs + "px");
  }
  function paintBar() {
    for (const p in tabs) { onOff(tabs[p], p === page, "aria-current"); }
    const t = pinned ? "Pinned" : "Auto"; if (autoBtn.textContent !== t) autoBtn.textContent = t;
    autoBtn.classList.toggle("pin", pinned); autoBtn.setAttribute("aria-pressed", pinned);
  }

  sayBox.setAttribute("role", "status"); sayBox.append(sayHead, saySub); strip.append(sayBox);
  for (const k of KEYS) byId[k.id] = k;
  for (const s of SLOTS) { s.cell = el("div", "deck-cell"); strip.append(s.cell); for (const [id] of s.keys) make(byId[id], s.cell, true); }
  VIEW.append(bar, strip, box); build();
  new ResizeObserver(layout).observe(VIEW);
  VIEW.addEventListener("contextmenu", e => e.preventDefault());
  setInterval(draw, 500);                      // a lost connection brings no new state: look for it
  draw();
  return { update: draw, refresh: () => { polledAt = 0; draw(); } };
})();

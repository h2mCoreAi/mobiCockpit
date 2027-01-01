// ---- Deck tab: touch buttons for flying (docs/DECK_PLAN.md; the look and behaviour of docs/mockups/deck-pilot.html). The server puts this file into the page.
// State comes only from telemetry. A press is only ever sent from a button's own click or completed hold, never because a reading changed.
const Deck = (() => {
  const VIEW = $("v-deck"), HOLD_MS = 500, GAP_MS = 350, POLL_MS = 5000, LAUNCH_MS = 1500, SEND_MS = 2000, REACT_MS = 4000;
  const notes = {}, owner = {}, last = {}, pending = {}, els = [], byId = {};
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
  const shieldsWrong = () => shieldsOff() && !shieldsAway();
  const armistice = () => !!fields["6.2.6.3"];      // seen live: no countermeasures leave the ship there
  const hasWeapons = () => Object.keys(fields).some(k => k.startsWith("4."));
  function shieldPct() {                       // null: the game sends no level
    const v = fields["3.2.10.1"];
    if (v === null || (v === undefined && !shieldFaces().length)) return null;
    return Math.round((v || 0) * 100);
  }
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
      if (spool <= 0) return s === "idle" ? { t: "Idle", g: 0 } : { t: "Aligning", l: "warn" };
      if (spool < 100) return { t: "Spooling " + spool + "%", l: "warn", g: spool };
      if (cal >= 100) return { t: "READY: engage", l: "on", g: 100, glow: 1 };
      if (cal > 0 || has(fields["3.2.13.3"]) || s === "aligning") return { t: "Calibrating " + cal + "%", l: "warn", g: cal };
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
    { id: "v_flightready", n: "Flight ready", say: "Done" },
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
    { id: "decoy", n: "Decoy", cm: 1, read: counter("decoy", 1) },
    { id: "noise", n: "Noise", cm: 2, read: counter("noise", 2) },
    { id: "v_weapon_gimbals_state_toggle", n: "Gimbals", read: () => !hasWeapons() ? {} : isOn("v_weapon_gimbals_state_toggle") ? { t: "Locked" } : { t: "Free", l: "on" } },
    { id: "v_weapon_staggered_fire_toggle", n: "Stagger", read: weapon("v_weapon_staggered_fire_toggle", "On", "Off") },
    { id: "v_weapon_pip_toggle_lead_lag", n: "Lead / lag", read: () => !hasWeapons() ? {} : { t: isOn("v_weapon_pip_toggle_lead_lag") ? "Lag" : "Lead" } },
    { id: "v_invoke_ping", n: "Ping", say: "Sent" },
  ];
  // slot order never changes: gear, shields, decoy, noise
  const SLOTS = { v_toggle_landing_system: gearWarn, v_power_toggle_shields: shieldsWrong, decoy: missile, noise: missile };

  // ---- may a tap go out, and as what
  const OFF = () => appInfo.local ? "Buttons are off" : "Turn on at the PC";
  const allowed = v => !!v && !!v.on && (appInfo.local || !!v.lan);
  const needsHold = k => k.hold === true || (k.hold === "off" && flying() && isOn(k.id));
  function blocked(k) {                        // why a tap sends nothing now; "" when it may go
    if (!alive()) return "Not sent";
    if (!flying()) return "Not in a ship";
    if (k.cm) {
      if (keyDenied) return "Not allowed from this device";
      if (!keyView) return "Not ready yet";
      if (!allowed(keyView)) return OFF();
      if (!(keyView.keys || {})[k.id]) return "No key set";
      return count(k.cm) === 0 ? "Empty" : "";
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
    setTimeout(() => { look(); if (watched[id] === w) { delete watched[id]; if (shown()) turnAway(id, "No change"); } }, REACT_MS);
  }

  // the only place that sends a press; called from a button's click or completed hold and from nowhere else
  async function press(k) {
    if (locked || curTab !== "deck") return;
    const why = blocked(k); if (why) return turnAway(k.id, why);
    const now = Date.now(); if (now - (last[k.id] || 0) < GAP_MS) return;
    last[k.id] = now;
    const was = WATCH.includes(k.id) ? stateOf(k.id) : null;
    const name = k.cm ? "" : pressName(k.id), p = k.cm ? pending[k.id] = { type: k.cm, before: count(k.cm), ok: false } : null;
    note(k.id, "sent", "Sent", 900); tapSound();
    const mine = owner[k.id];
    const r = k.cm ? await post("/api/key", { key: k.id }) : await post("/api/action", { press: name });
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
        if (curTab !== "deck" || document.hidden || (strip && !SLOTS[k.id]())) return;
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
    els.push({ k, b, state, tag, strip, sig: "" });
    return b;
  }

  // ---- the strip's words
  function offHint() {
    if (locked) return "Locked: press Lock in the full page to unlock";
    if (keyDenied) return "Decoy and noise are not allowed from this device";
    if ((actView && !allowed(actView)) || (keyView && !allowed(keyView))) return appInfo.local ? "Some buttons are off: tap one to turn them on" : "Some buttons are off: turn them on in Settings on the PC";
    return actView && actView.error && actView.say ? actView.say : "";
  }
  function words() {
    if (!pageUp) return ["bad", "No connection to mobiCockpit", "Taps are thrown away, not saved up"];
    if (!alive()) return ["bad", "No connection to the game", "Taps are thrown away, not saved up"];
    if (!flying()) return ["", "Not in a ship", offHint() || "The keys work from a ship"];
    const off = offHint(), with_ = s => [s, off].filter(Boolean).join(" \u00B7 "), p = shieldsOff() ? null : shieldPct();
    if (missile()) return ["bad", "MISSILE", with_(shieldsOff() ? "Shields are off" : p === null ? "" : "Shields " + p + "%")];
    if (shieldsWrong()) return ["bad", "Shields are off", off || "Tap to switch them on"];
    if (p !== null && p < 25) return ["bad", "Shields " + p + "%", off || "Nothing to press: they are on"];
    if (gearWarn()) return ["warn", /ing$/.test(gearState()) ? "Gear moving" : "Gear is up", with_("Low and slow")];
    if (p !== null && p < 50) return ["warn", "Shields " + p + "%", off || "Nothing to press: they are on"];
    const top = computeAlerts().sort((a, b) => b.level - a.level)[0];
    if (top && top.level === 2) return ["bad", top.text, off];
    return ["", "Nothing urgent", off || "Urgent buttons appear here"];
  }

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
    layout();
    if (Date.now() - polledAt >= POLL_MS) poll();
    for (const id in pending) launched(id);
    look();
    const live = alive(), ship = flying(), dead = !live || !ship;
    VIEW.classList.toggle("deck-lost", dead);
    for (const e of els) {
      const k = e.k, r = ship && k.read ? k.read() : {}, n = notes[k.id], hold = needsHold(k);
      let cls = (e.strip ? "deck-key deck-slot " : "deck-key ") + (r.l || "") + (r.f && !dead ? " flash" : "") + (r.glow && !dead ? " glow" : "") + (n ? " " + n.kind : "") + (e.b.classList.contains("holding") ? " holding" : "");
      if (e.strip && !dead && SLOTS[k.id]()) cls += " show";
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

  // ---- the grid: thirty keys divide evenly by 10, 6 and 5, so the last row is always full. Of those the one with the best-shaped keys for the space wins.
  const COUNT = KEYS.length, GAP = 8, SHAPES = [[6, 1], [10, 1], [5, 2]];      // columns, rows of the alert strip
  let gridSig = "";
  function layout() {
    const w = VIEW.clientWidth, h = Math.min(VIEW.clientHeight, innerHeight); if (!w || !h) return;
    let best = null;
    for (const [cols, top] of SHAPES) {
      const rows = COUNT / cols + top, kw = (w - GAP * (cols - 1)) / cols, kh = (h - GAP * (rows - 1)) / rows, size = Math.min(kw / 1.4, kh);      // a key reads best a little wider than high
      if (!best || size > best.size) best = { cols, top, kw, kh, size };
    }
    const fs = Math.max(11, Math.min(best.kw * .125, best.kh * .21)).toFixed(1), sig = best.cols + "|" + fs;
    if (sig === gridSig) return;
    gridSig = sig; VIEW.style.setProperty("--cols", best.cols); VIEW.style.setProperty("--fs", fs + "px"); VIEW.classList.toggle("deck-tall", best.top === 2);
    Object.keys(SLOTS).forEach((id, i) => { slots[id].style.gridColumn = best.cols - 3 + i; });
    keys.forEach((b, i) => { b.style.gridArea = (best.top + 1 + Math.floor(i / best.cols)) + " / " + (i % best.cols + 1); });      // below the strip, never in a free place beside its keys
  }

  sayBox.setAttribute("role", "status"); sayBox.append(sayHead, saySub); VIEW.append(sayBox);
  for (const k of KEYS) byId[k.id] = k;
  const slots = {}; for (const id in SLOTS) slots[id] = make(byId[id], VIEW, true);      // the strip first: it is on top
  const keys = KEYS.map(k => make(k, VIEW, false));
  new ResizeObserver(layout).observe(VIEW); layout();
  VIEW.addEventListener("contextmenu", e => e.preventDefault());
  setInterval(draw, 500);                      // a lost connection brings no new state: look for it
  draw();
  return { update: draw, refresh: () => { polledAt = 0; draw(); } };
})();

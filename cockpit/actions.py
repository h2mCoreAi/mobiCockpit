"""Tap-to-act buttons through the game's OWN official calls (AGENTS.md rule 1, owner decision 2026-12-19).

The game lists the actions a client may trigger (`ListTriggerableActions`) and presses one on request (`TriggerGameAction`); both need the
telemetry passphrase and the player's "Game Telemetry Actions" switch. This module may call exactly those two, under rule 1's specification:
off by default (setting `actions_on`), one deliberate tap is one action (no hold, no macro, no repeat, no automation), only names in BUTTONS
that the game itself lists, every press logged (name and result only), a tablet only when its own switch `actions_lan` is also on.
The game's list holds no combat actions (no countermeasures, no weapon fire): do not look for them here.
"""
import logging
import pathlib
import threading
import time

import grpc

from . import client, errors, keypress

log = logging.getLogger(__name__)

SERVICE = "/sc.game.telemetry.v1.GameTelemetryService/"
STATUS = {0: "unspecified", 1: "ok", 2: "unknown_action", 3: "map_inactive", 4: "rate_limited", 5: "failed", 6: "hold_not_allowed", 7: "filtered"}
SAY = {"ok": "Done", "unknown_action": "The game does not allow this one", "map_inactive": "Not available right now", "rate_limited": "Too fast",
       "failed": "The game could not do it", "filtered": "Blocked by the game (menu or cutscene)", "hold_not_allowed": "Not allowed",
       "unspecified": "No answer", "off": "Buttons are off", "no_game": "No game connection", "not_listed": "The game does not list this action",
       "refused": "The game refused the passphrase or the actions switch", "error": "Could not reach the game"}
MIN_GAP = 0.35                                          # seconds between two presses of the same button (the game itself refuses under 0.2)
LIST_TTL = 30.0
LOG_MAX = 500_000                                       # bytes: then actions.log moves to actions.log.1 (one old file is kept)

# name -> (label, group). Only these can ever be sent, and only when the game lists them: nothing that ejects, self-destructs or leaves the seat in an emergency.
# Every one is a plain tap. Group "foot": the five on-foot actions of the On foot tab (owner 2026-12-19); the game has none for weapons, healing or grenades, and
# sends no state for the helmet or the flashlight.
BUTTONS = {
    "v_power_toggle": ("All power", "power"), "v_power_toggle_shields": ("Shields", "power"), "v_power_toggle_weapons": ("Weapons", "power"),
    "v_power_toggle_thrusters": ("Thrusters", "power"),
    # the same four as plain on and off, for the Deck tab: a tap that means "on" can then never switch off because the state changed a moment before
    "v_power_set_on": ("All power on", "set"), "v_power_set_off": ("All power off", "set"),
    "v_power_set_shields_on": ("Shields on", "set"), "v_power_set_shields_off": ("Shields off", "set"),
    "v_power_set_weapons_on": ("Weapons on", "set"), "v_power_set_weapons_off": ("Weapons off", "set"),
    "v_power_set_thrusters_on": ("Thrusters on", "set"), "v_power_set_thrusters_off": ("Thrusters off", "set"),
    # and three whose toggle the game accepts without doing anything (live, a Constellation, 2026-12-31)
    "v_ifcs_stability_on": ("Stability on", "set"), "v_ifcs_stability_off": ("Stability off", "set"),
    "v_ifcs_proximity_assist_on": ("Proximity on", "set"), "v_ifcs_proximity_assist_off": ("Proximity off", "set"),
    "v_lock_all_doors": ("Lock doors", "set"), "v_unlock_all_doors": ("Unlock doors", "set"),
    "v_master_mode_set_nav": ("NAV", "mode"), "v_master_mode_set_scm": ("SCM", "mode"), "v_master_mode_cycle": ("Cycle mode", "mode"),
    "v_set_flight_mode": ("Flight", "seat"), "v_set_guns_mode": ("Guns", "seat"), "v_set_scan_mode": ("Scan", "seat"), "v_set_quantum_mode": ("Quantum", "seat"),
    "v_set_refuel_mode": ("Refuel", "seat"), "v_operator_mode_cycle_back": ("Prev mode", "seat"), "v_operator_mode_cycle_forward": ("Next mode", "seat"),
    "v_ifcs_stability_toggle": ("Stability", "ifcs"), "v_ifcs_toggle_esp": ("ESP", "ifcs"), "v_ifcs_vector_decoupling_toggle": ("Decoupled", "ifcs"),
    "v_ifcs_toggle_gforce_safety": ("G-safe", "ifcs"), "v_ifcs_gravity_compensation_toggle": ("Grav comp", "ifcs"),
    "v_ifcs_wind_compensation_toggle": ("Wind comp", "ifcs"), "v_ifcs_proximity_assist_toggle": ("Proximity", "ifcs"), "v_ifcs_core_toggle": ("IFCS core", "ifcs"),
    "v_ifcs_command_toggle": ("Command", "ifcs"), "v_ifcs_speed_limiter_toggle": ("Limiter", "ifcs"), "v_ifcs_speed_limiter_up": ("Limit +", "ifcs"),
    "v_ifcs_speed_limiter_down": ("Limit -", "ifcs"), "v_ifcs_throttle_swap_mode": ("Throttle mode", "ifcs"), "v_ifcs_reset_gmeter_max": ("Reset G", "ifcs"),
    "v_toggle_landing_system": ("Gear", "gear"), "v_transform_cycle": ("Transform", "gear"), "v_vtol_toggle": ("VTOL", "gear"),
    "v_lights": ("Lights", "systems"), "v_flightready": ("Flight ready", "systems"), "v_flight_advanced_hud_toggle": ("Adv HUD", "systems"),
    "v_light_amplification_toggle": ("Night vision", "systems"), "v_toggle_all_doors": ("Doors", "systems"), "v_toggle_all_doorlocks": ("Door locks", "systems"),
    "v_toggle_all_portlocks": ("Port locks", "systems"),
    "v_weapon_gimbals_state_toggle": ("Gimbals", "weapons"), "v_weapon_pip_toggle_lead_lag": ("Lead / lag", "weapons"),
    "v_weapon_pip_combination_type_toggle": ("Single pip", "weapons"), "v_weapon_pip_fade_toggle": ("Pip fade", "weapons"),
    "v_weapon_pip_prec_line_toggle": ("Precision", "weapons"), "v_weapon_staggered_fire_toggle": ("Stagger", "weapons"), "v_weapon_ui_scale_toggle": ("Weapon UI", "weapons"),
    "v_invoke_ping": ("Ping", "sensors"), "v_scanning_trigger_scan": ("Scan", "sensors"), "v_inc_scan_focus_level": ("Focus +", "sensors"),
    "v_dec_scan_focus_level": ("Focus -", "sensors"), "v_target_hail": ("Hail", "sensors"),
    "v_toggle_qdrive_engagement": ("Quantum", "nav"), "v_toggle_docking_request": ("Docking", "nav"), "v_atc_request": ("ATC", "nav"),
    "v_atc_loading_area_request": ("Loading area", "nav"),
    "toggleEquipHelmet": ("Helmet", "foot"), "toggle_flashlight": ("Flashlight", "foot"), "visor_wipe": ("Visor wipe", "foot"),
    "mobiglas": ("MobiGlas", "foot"), "v_starmap": ("Star map", "foot"),
    # the Deck's Mining, Salvage and On foot screens (owner, 2026-12-31; docs/DECK_PLAN.md section 9)
    "v_toggle_mining_laser_type": ("Laser type", "mine"), "v_mining_use_consumable1": ("Consumable 1", "mine"), "v_mining_use_consumable2": ("Consumable 2", "mine"),
    "v_mining_use_consumable3": ("Consumable 3", "mine"), "v_mining_use_permanent_modifier": ("Module", "mine"), "v_jettison_volatile_cargo": ("Jettison cargo", "mine"),
    "v_salvage_focus_all_heads": ("All heads", "salvage"), "v_salvage_focus_left": ("Left head", "salvage"), "v_salvage_focus_right": ("Right head", "salvage"),
    "v_salvage_focus_fracture": ("Fracture", "salvage"), "v_salvage_focus_disintegrate": ("Disintegrate", "salvage"),
    "v_salvage_decrease_beam_spacing": ("Spacing -", "salvage"), "v_salvage_increase_beam_spacing": ("Spacing +", "salvage"), "v_salvage_toggle_beam_spacing_axis": ("Spacing axis", "salvage"),
    "v_salvage_toggle_gimbal_mode": ("Gimbal", "salvage"), "v_salvage_reset_gimbal": ("Reset gimbal", "salvage"),
    "emote_wave": ("Wave", "emote"), "emote_salute": ("Salute", "emote"), "emote_point": ("Point", "emote"), "emote_agree": ("Agree", "emote"), "emote_disagree": ("Disagree", "emote"),
}


def _varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _read_varint(b, i):
    n = s = 0
    while True:
        c = b[i]
        i += 1
        n |= (c & 0x7F) << s
        s += 7
        if not c & 0x80:
            return n, i


def _fields(b):
    i = 0
    while i < len(b):
        k, i = _read_varint(b, i)
        f, w = k >> 3, k & 7
        if w == 0:
            v, i = _read_varint(b, i)
        elif w == 2:
            n, i = _read_varint(b, i)
            v = b[i:i + n]
            i += n
        elif w == 5:
            v, i = b[i:i + 4], i + 4
        elif w == 1:
            v, i = b[i:i + 8], i + 8
        else:
            raise ValueError("bad wire type")
        yield f, v


def encode_trigger(name):
    """TriggerGameActionRequest{action_name}: no hold_ms, ever (a tap, never a hold)."""
    raw = name.encode("ascii")
    return b"\x0a" + _varint(len(raw)) + raw


def decode_trigger(raw):
    d = dict(_fields(raw))
    return STATUS.get(d.get(1, 0), "unspecified"), (d.get(2, b"") or b"").decode("utf-8", "replace")[:120]


def decode_list(raw):
    """ListTriggerableActionsResponse -> {name: (category, holdable)}."""
    out = {}
    for f, v in _fields(raw):
        if f == 1:
            d = {}
            for ff, vv in _fields(v):
                d[ff] = vv
            name = (d.get(1, b"") or b"").decode("ascii", "replace")
            if name:
                out[name] = ((d.get(2, b"") or b"").decode("ascii", "replace"), bool(d.get(3, 0)))
    return out


CONTROL = ("actions_on", "actions_lan", "keys_on", "keys_lan")


def control(acts, want=None):
    """The one switch "Let buttons control my ship" (owner, 2026-12-31; /api/control): the official actions and the countermeasure keys, on this PC and from
    paired tablets, all on or all off. `some`: only a part is on (a file from before the switches became one). None: only look."""
    if want is not None:
        acts.act({"set": dict.fromkeys(CONTROL, want)})
    have = [bool(acts.get(k)) for k in CONTROL]
    return {"on": all(have), "some": any(have)}


# why the Deck itself turned a tap away (deck.js): the only words its log line may hold
TURNED_AWAY = ("Not sent", "Not in a ship", "Buttons are off", "Turn on at the PC", "Not allowed from this device", "Not ready yet", "No key set", "Empty",
               "Not available", "Locked", "Keep holding", "Already off", "Already on", "Key presses are off", "Too fast", "Error on the PC")
NO_RESULT = ("No launch seen", "Blocked in armistice", "No change", "No answer")             # the tap did go out, and this is what came of it


def tap_note(acts, name, why):
    """/api/tapnote: a line in actions.log for a tap that never reached the game, or had no result, so that "this button does nothing" can be traced. Presses nothing.
    False for anything but a button of ours with one of our own reasons: the log takes no text from outside."""
    if why not in TURNED_AWAY + NO_RESULT or not (name in BUTTONS or name in keypress.KEYS):
        return False
    acts._log(name, ("after sending: " if why in NO_RESULT else "turned away: ") + why)
    return True


class Actions:
    """`call(method, payload) -> bytes` is the transport (a real gRPC unary call by default; tests give a fake one). `get(key)` reads settings."""

    def __init__(self, get, put=None, passphrase=None, log_path=None, call=None, now=time.monotonic):
        self.get, self.put, self.passphrase, self.log_path, self.now = get, put, passphrase, log_path, now
        self.call = call or self._grpc
        self.lock = threading.Lock()
        self.listed, self.listed_at, self.error, self.detail = {}, -1e9, "", ""
        self.last = {}                                  # name -> time of the last press
        self.log_lock = threading.Lock()

    def _grpc(self, method, payload):
        target = client.connected_target
        if not target:
            raise ConnectionError("no_game")
        pw = self.passphrase.get() if self.passphrase and client.is_local(target) else ""
        meta = (("authorization", "Bearer " + pw),) if pw else None
        with grpc.insecure_channel(target) as ch:
            return ch.unary_unary(SERVICE + method, request_serializer=lambda b: b, response_deserializer=lambda b: b)(payload, metadata=meta, timeout=4)

    def enabled(self):
        return bool(self.get("actions_on"))

    def lan_ok(self):
        return self.enabled() and bool(self.get("actions_lan"))

    def refresh(self, force=False):
        """Ask the game what it allows (cached for LIST_TTL seconds). Never presses anything."""
        with self.lock:
            if not force and self.now() - self.listed_at < LIST_TTL:
                return self.listed
            try:
                self.listed, self.error = decode_list(self.call("ListTriggerableActions", b"")), ""
            except ConnectionError:
                self.listed, self.error = {}, "no_game"
            except grpc.RpcError as e:
                code = e.code().name if callable(getattr(e, "code", None)) else ""
                self.listed, self.error, self.detail = {}, "refused" if code in ("UNAUTHENTICATED", "PERMISSION_DENIED") else "error", "gRPC " + code
            except Exception as e:
                log.exception("the game's list of actions could not be read")
                self.listed, self.error, self.detail = {}, "error", errors.plain(e)
            self.listed_at = self.now() - (LIST_TTL - 2.0 if self.error else 0.0)       # a failure is asked again after 2 s, a good answer is kept for LIST_TTL
            return self.listed

    def view(self):
        """What the page needs: the switches and the buttons the game allows. Asks the game only while the buttons are on."""
        on = self.enabled()
        have = self.refresh() if on else {}
        buttons = [{"name": n, "label": BUTTONS[n][0], "group": BUTTONS[n][1]} for n in BUTTONS if n in have]
        return {"on": on, "lan": bool(self.get("actions_lan")), "buttons": buttons, "error": self.error if on else "",
                "say": SAY.get(self.error, "") if on else "", "detail": self.detail if on and self.error else ""}

    def press(self, name):
        """One tap = one action. Returns {ok, status, say}; every attempt that reaches the game is logged."""
        if not self.enabled():
            return self._res("off")
        if name not in BUTTONS:
            return self._res("unknown_action")                       # not logged: it never reached the game, and the text is the caller's
        with self.lock:
            t = self.now()
            if t - self.last.get(name, -1e9) < MIN_GAP:
                return self._res("rate_limited")
            self.last[name] = t
        if name not in self.refresh():
            return self._res("not_listed" if not self.error else self.error, name)
        try:
            status, _msg = decode_trigger(self.call("TriggerGameAction", encode_trigger(name)))
        except ConnectionError:
            return self._res("no_game", name)
        except grpc.RpcError as e:
            code = e.code().name if callable(getattr(e, "code", None)) else ""
            return self._res("refused" if code in ("UNAUTHENTICATED", "PERMISSION_DENIED") else "error", name)
        except Exception:
            return self._res("error", name)
        return self._res(status, name)

    def _res(self, status, name=None):
        if name and status not in ("off", "rate_limited"):
            self._log(name, status)
        return {"ok": status == "ok", "status": status, "say": SAY.get(status, status)}

    def _log(self, name, status):
        if not self.log_path:
            return
        path = pathlib.Path(self.log_path)
        try:
            with self.log_lock:
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.exists() and path.stat().st_size > LOG_MAX:
                    try:
                        path.replace(path.with_name(path.name + ".1"))
                    except OSError:                    # held by another program: every press is still logged, and the next one tries again
                        log.exception("the log of button presses could not be put aside")
                with open(path, "a", encoding="utf-8") as f:
                    f.write("%s %s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), name, status))
        except OSError:
            log.exception("a button press could not be written to its log")

    def act(self, want):
        """The /api/action hook. GET (want None): the view. POST: {"press": name} or {"set": {"actions_on": bool, "actions_lan": bool}}."""
        if want is None:
            return self.view()
        if "press" in want:
            return self.press(want["press"])
        if self.put:
            self.put(dict(want["set"]))
        with self.lock:
            self.listed_at = -1e9
        return self.view()

"""Manufacturer colours: the ONE table for the dashboard page and the in-game HUD.

Keyed by the ship's class-name prefix (`AEGS_Gladius` -> `AEGS`): (name, primary, secondary). The page fetches it from `/api/makers`
(see `web.py`) and sets `--cyan` and `--cyan2`; the HUD (`hud.py`) reads `COLORS`. Change a maker here and both follow. Colours come from the
owner (2026-12-16) and, for the nine makers the owner has screenshots of (RSI, Aegis, Anvil, Drake, MISC, Crusader, Argo, Consolidated Outland, Mirai) plus Tumbril, from measurements of the game's own MFD screens (2026-12-19; the brighter half of each colour's pixels). The other makers keep the owner's 2026-12-16 values; see `docs/PROGRESS.md`."""

MAKERS = {
    "RSI": ("Roberts Space Industries", "#f7fbfe", "#8585a4"),
    "AEGS": ("Aegis Dynamics", "#9de1ed", "#c2384d"),
    "ANVL": ("Anvil Aerospace", "#8fe9dc", "#3f9a9a"),
    "ORIG": ("Origin Jumpworks", "#a8d4ff", "#d8c49b"),
    "DRAK": ("Drake Interplanetary", "#d98a1c", "#ece4c0"),
    "MISC": ("MISC", "#6af3e7", "#f0db72"),
    "CRUS": ("Crusader Industries", "#6cd0f7", "#f5fcfd"),
    "BANU": ("Banu", "#e6c27a", "#3b7a75"),
    "ESPR": ("Esperia", "#d94a4a", "#2e3138"),
    "ARGO": ("Argo Astronautics", "#f65c3f", "#ffd761"),
    "CNOU": ("Consolidated Outland", "#7ee2e8", "#949da3"),
    "KRIG": ("Kruger Intergalactic", "#6fe0ff", "#d0d7de"),
    "MRAI": ("Mirai", "#55e3fc", "#db4897"),
    "GRIN": ("Greycat Industrial", "#ffd24a", "#2b2e34"),
    "AOPOA": ("Aopoa", "#ff5c5c", "#f2b84b"),
    "VNCL": ("Vanduul", "#b82e2e", "#5c6670"),
    "GAMA": ("Gatac Manufacture", "#b57bff", "#4fd1c5"),
    "TMBL": ("Tumbril Land Systems", "#e77b4a", "#7cecfd"),
    "XNAA": ("Xi'an", "#3ccf91", "#e0b454"),
    "XIAN": ("Xi'an", "#3ccf91", "#e0b454"),   # Nox and Khartu-al use this prefix (found in the P4KX catalog, 2026-12-19); same colours as XNAA
}

# (primary, secondary) by code, for the HUD
COLORS = {k: (v[1], v[2]) for k, v in MAKERS.items()}


def as_json():
    """What `/api/makers` sends: {code: [name, primary, secondary]}."""
    return {k: list(v) for k, v in MAKERS.items()}

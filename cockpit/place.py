"""Where the player is, from the game's own location (actor.state.location, 5.0): the hierarchy names 6.2.6.1[i].2, outermost first
(system, star, planet or moon, place). The star entry only repeats the system, so it is dropped. The game stops the chain at the first place
that is hidden on the star map, so inside some stations or shops it may end at the planet or moon. Read-only, from frames already received."""
import re

_NAME = re.compile(r"^6\.2\.6\.1(?:\[(\d+)\])?\.(1|2)$")


def chain(fields):
    """The place names, outermost first, star removed. [] when the frame carries no location."""
    ids, names = {}, {}
    for k, v in (fields or {}).items():
        m = _NAME.match(k)
        if m and isinstance(v, str):
            (ids if m.group(2) == "1" else names)[int(m.group(1) or 0)] = v
    out = []
    for i in sorted(set(ids) | set(names)):
        if ids.get(i, "").endswith("Star"):
            continue
        n = names.get(i) or ids.get(i)
        if n:
            out.append(n[:60])
    return out


def full(names):
    return " \u203a ".join(names)


def short(names):
    """'New Babbage, microTech' (the place and what it is in); the system name alone when that is all there is."""
    if not names:
        return ""
    return names[-1] if len(names) == 1 else "%s, %s" % (names[-1], names[-2])


def now(fields):
    """(short, full) for a frame's fields, or ('', '')."""
    names = chain(fields)
    return short(names), full(names)

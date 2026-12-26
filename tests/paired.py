"""For the tests about what a tablet may do: a Pairing that takes every device for a paired one."""
from cockpit.pairing import Pairing


def everyone():
    p = Pairing()
    p.knows, p.seen = lambda token: True, lambda token: None
    return p

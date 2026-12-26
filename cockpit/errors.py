"""What an error may say on the page, in one place.

A client (the page, a tablet, anything on the network) gets words that this app wrote. The text of any other error is not shown: it can hold a
folder with the user's name, or a piece of what was being read. Whoever catches such an error logs it (`log.exception`, see applog.py) and shows `plain(e)`.
"""
import errno


class OwnWords(Exception):
    """Base (or extra base) of the errors whose message is fixed words of ours, without a path, a value from a file, or another error's text."""


class Refused(OwnWords, ValueError):
    """What was asked cannot be done as it was sent; the message says why."""


def why(e):
    """Why Windows refused a file (an OSError), in words for the player."""
    if isinstance(e, PermissionError):
        return "the file is locked by another program, or Windows does not let the app change it"
    if isinstance(e, FileNotFoundError):
        return "the file or folder is not there"
    if e.errno == errno.ENOSPC:
        return "the disk is full"
    number = getattr(e, "winerror", None) or e.errno
    return "Windows reported error %d" % number if isinstance(number, int) else "Windows refused it"


def plain(e):
    """An error in words that anybody may see."""
    if isinstance(e, OwnWords):
        return str(e)
    if isinstance(e, OSError):
        return why(e)
    return "unexpected error (%s); errors.log in the logs folder has the details" % type(e).__name__

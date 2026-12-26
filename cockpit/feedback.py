"""The Feedback button's facts: where the form goes, and what the app may add to it.

The page sends the form itself, over HTTPS, to our Cloudflare Worker (`feedback-worker/`), which files it in a private
repository. No token or key is in the app. This module never sends anything and never reads the player's files.
"""
import os
import platform

from . import __version__

URL = "https://feedback.h2mcore.ai/feedback"


def endpoint():
    """The Worker's address. MOBICOCKPIT_FEEDBACK_URL overrides it (tests, a fork with its own Worker)."""
    return os.environ.get("MOBICOCKPIT_FEEDBACK_URL", URL)


def info():
    """What the page needs for the form. `os` is the system and its version only: never the PC or user name."""
    return {"url": endpoint(), "version": __version__,
            "os": " ".join(x for x in (platform.system(), platform.release(), platform.version()) if x)}

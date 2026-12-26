# PyInstaller entry point. Velopack (installer and updater, docs/UPDATER_PLAN.md) must run first: when the installer or updater starts this exe
# with a hook argument it handles it and exits; in a normal start it does nothing. Without the module (a plain source run) it is skipped.
try:
    import velopack
    from cockpit import elevated
    vpk = velopack.App()
    if elevated.is_admin():                # a copy run as administrator installs nothing, also not an update that was left waiting
        vpk.set_auto_apply_on_startup(False)
    vpk.run()
except ImportError:
    pass
import sys

if "--check" in sys.argv[1:]:              # the release's check of the finished package: no window (cockpit/selfcheck.py)
    import os
    from cockpit import selfcheck
    os._exit(selfcheck.main(sys.argv[1:]))    # at once: no library thread may keep a finished check alive
import cockpit.app

try:
    cockpit.app.main()
except Exception:                          # the packaged exe shows its own crash dialog and never calls sys.excepthook: log it here
    cockpit.app.log.exception("the app stopped")
    raise

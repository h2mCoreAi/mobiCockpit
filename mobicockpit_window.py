# PyInstaller entry point. Velopack (installer and updater, docs/UPDATER_PLAN.md) must run first: when the installer or updater starts this exe
# with a hook argument it handles it and exits; in a normal start it does nothing. Without the module (a plain source run) it is skipped.
try:
    import velopack
    velopack.App().run()
except ImportError:
    pass
import cockpit.app  # noqa: F401  (runs the window host)

import sys

from . import applog, runner


def main():
    runner.safe_console()
    applog.catch_unhandled()
    a = runner.make_parser().parse_args()
    url = "http://127.0.0.1:%d" % a.port
    try:
        srv, stop, info = runner.start(a, {})
    except OSError as e:
        if runner.running_instance(a.port):
            sys.exit("mobiCockpit is already running: open %s (or start this one with --port N)." % url)
        sys.exit("Cannot use port %d (%s). Another program has it: start with --port N." % (a.port, e))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    runner.finish(stop, info)


main()

from . import runner


def main():
    a = runner.make_parser().parse_args()
    srv, stop, _ = runner.start(a)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    stop.set()


main()

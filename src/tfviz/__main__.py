"""Serve the visualizer locally, or preprocess large states for it."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from tfviz.preprocess import SITE_DIR, StateError, preprocess


def create_server(port: int) -> ThreadingHTTPServer:
    handler = partial(SimpleHTTPRequestHandler, directory=str(SITE_DIR))
    return ThreadingHTTPServer(("127.0.0.1", port), handler)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    commands = parser.add_subparsers(dest="command")
    command = commands.add_parser(
        "preprocess",
        help="turn a large state, or two to compare, into a small graph file",
        description="Write a graph file the web page can open. It holds resource addresses, "
        "dependencies and changed attribute names, but no attribute values.",
    )
    command.add_argument("state", help="state file, or - for standard input")
    command.add_argument("newer", nargs="?", help="a newer state to compare against")
    command.add_argument("-o", "--output", required=True, help="graph file to write")
    args = parser.parse_args()
    if args.command == "preprocess":
        try:
            print(preprocess(args.state, args.newer, args.output))
        except (OSError, StateError) as error:
            parser.exit(1, f"error: {error}\n")
        return
    with create_server(args.port) as server:
        print(f"Serving on http://127.0.0.1:{server.server_port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

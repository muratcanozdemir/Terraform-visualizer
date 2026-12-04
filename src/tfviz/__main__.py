"""Serve the visualizer locally, or preprocess large states for it."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tfviz import SITE_DIR
from tfviz.drift import check
from tfviz.preprocess import StateError, preprocess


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
    command.add_argument("state", help="state or plan JSON file, or - for standard input")
    command.add_argument("newer", nargs="?", help="a newer state to compare against")
    command.add_argument("-o", "--output", required=True, help="graph file to write")
    command = commands.add_parser(
        "drift",
        help="report the changes in a plan and fail if there is drift",
        description="Read `terraform show -json` output and print a Markdown report. "
        "Exit status: 0 passed, 2 failed the check, 1 could not read the plan.",
    )
    command.add_argument("plan", help="plan JSON file, or - for standard input")
    command.add_argument(
        "--fail-on",
        choices=("drift", "changes", "risk", "never"),
        default="drift",
        help="what makes the check fail (default: %(default)s)",
    )
    command.add_argument("-o", "--output", help="write the report here instead of printing it")
    args = parser.parse_args()
    if args.command == "drift":
        try:
            report, failed = check(args.plan, args.fail_on)
            if args.output:
                Path(args.output).write_text(report, encoding="utf-8")
            else:
                print(report, end="")
        except (OSError, StateError) as error:
            parser.exit(1, f"error: {error}\n")
        parser.exit(2 if failed else 0)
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

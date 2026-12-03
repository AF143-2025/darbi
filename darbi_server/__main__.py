"""CLI entrypoint for DARBI Central Python + SQLite REST & SSE Server."""

from __future__ import annotations

import argparse
import signal
import sys

from .server import create_server


def main() -> None:
    parser = argparse.ArgumentParser(description="DARBI Central REST + SSE Server")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8085, help="Bind port (default: 8085)")
    parser.add_argument("--db", default=None, help="Path to SQLite database file")
    args = parser.parse_args()

    srv, _ = create_server(host=args.host, port=args.port, db_path=args.db)

    def _shutdown(signum, frame):  # noqa: ANN001
        srv.stop_event.set()
        srv.shutdown()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    print(f"DARBI Central Server listening on http://{args.host}:{args.port}", flush=True)
    try:
        srv.serve_forever()
    finally:
        srv.stop_event.set()
        srv.server_close()


if __name__ == "__main__":
    main()

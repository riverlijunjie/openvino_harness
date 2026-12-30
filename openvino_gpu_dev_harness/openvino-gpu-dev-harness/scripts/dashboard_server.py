#!/usr/bin/env python3
"""Serve a read-only live dashboard for an OpenVINO GPU plugin task workspace."""

from __future__ import annotations

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

from task_state import DASHBOARD_DIR, METRICS_FILE, STATE_FILE, USAGE_FILE, now


ASSETS = Path(__file__).resolve().parents[1] / "assets" / "dashboard"
STATIC_ROUTES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/dashboard.css": ("dashboard.css", "text/css; charset=utf-8"),
    "/dashboard.js": ("dashboard.js", "text/javascript; charset=utf-8"),
}
MAX_JSONL_LINES = 20000
REPORT_FILES = ("design-summary.md", "workflow-report.md")
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-MAX_JSONL_LINES:]
    records = []
    for line in lines:
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            # A writer may be mid-append; the line is picked up on the next poll.
            continue
    return records


def make_handler(workspace: Path, refresh_ms: int):
    state_dir = workspace / DASHBOARD_DIR

    class DashboardHandler(BaseHTTPRequestHandler):
        server_version = "OVTaskDashboard/1.0"
        sys_version = ""

        def log_message(self, format: str, *args) -> None:
            return

        def send_body(self, status: HTTPStatus, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for key, value in SECURITY_HEADERS.items():
                self.send_header(key, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def send_json(self, status: HTTPStatus, payload: dict) -> None:
            self.send_body(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def do_HEAD(self) -> None:
            self.do_GET()

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if path in STATIC_ROUTES:
                name, content_type = STATIC_ROUTES[path]
                self.send_body(HTTPStatus.OK, (ASSETS / name).read_bytes(), content_type)
            elif path == "/api/state":
                try:
                    with open(state_dir / STATE_FILE, encoding="utf-8") as handle:
                        state = json.load(handle)
                except FileNotFoundError:
                    self.send_json(HTTPStatus.NOT_FOUND, {"error": "dashboard state not initialized"})
                    return
                except json.JSONDecodeError:
                    self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "state is being written, retry"})
                    return
                self.send_json(
                    HTTPStatus.OK,
                    {
                        "state": state,
                        "metrics": read_jsonl(state_dir / METRICS_FILE),
                        "usage": read_jsonl(state_dir / USAGE_FILE),
                        "refresh_ms": refresh_ms,
                        "server_time": now(),
                    },
                )
            elif path == "/api/report":
                reports = []
                for name in REPORT_FILES:
                    report = workspace / "report" / name
                    if report.is_file():
                        reports.append({"name": name, "markdown": report.read_text(encoding="utf-8", errors="replace")})
                self.send_json(HTTPStatus.OK, {"reports": reports})
            else:
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    return DashboardHandler


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve the live dashboard of a task workspace (read-only).")
    parser.add_argument("--workspace", required=True, type=Path, help="Task workspace created by init_task.py.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1).")
    parser.add_argument("--port", default=8765, type=int, help="Port (default: 8765; 0 picks a free port).")
    parser.add_argument("--refresh-ms", default=3000, type=int, help="Browser polling interval (default: 3000).")
    parser.add_argument(
        "--allow-remote",
        action="store_true",
        help="Allow binding a non-loopback address; the dashboard has no authentication.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    workspace = args.workspace.expanduser().resolve()
    if not (workspace / DASHBOARD_DIR / STATE_FILE).is_file():
        print(f"error: {workspace / DASHBOARD_DIR / STATE_FILE} not found; run task_state.py init first", file=sys.stderr)
        return 2
    try:
        loopback = ipaddress.ip_address(args.host).is_loopback
    except ValueError:
        loopback = args.host == "localhost"
    if not loopback and not args.allow_remote:
        print("error: refusing to bind a non-loopback address without --allow-remote", file=sys.stderr)
        return 2
    refresh_ms = max(500, args.refresh_ms)

    server = ThreadingHTTPServer((args.host, args.port), make_handler(workspace, refresh_ms))
    host, port = server.server_address[:2]
    print(f"Dashboard for {workspace}: http://{host}:{port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

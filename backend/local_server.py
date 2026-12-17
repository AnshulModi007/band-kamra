"""
Run the Lambda handler on your own laptop.

    python backend/local_server.py

Serves the same lambda_handler on http://localhost:8000 so the front end can
be built and demoed before anything is deployed, and so the API can be tested
without burning AWS calls. One source of truth: this imports the real handler,
it does not reimplement it.

Standard library only. No Flask, no FastAPI, nothing to install.
"""

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "model"))
sys.path.insert(0, HERE)

from lambda_function import lambda_handler  # noqa: E402

# 8000 is a common default and is often already taken, so pick something quieter.
PORT = int(os.environ.get("PORT", 8787))


class Handler(BaseHTTPRequestHandler):
    """Translate a plain HTTP request into the event shape Lambda would send."""

    def _run(self, method: str, body: str = ""):
        event = {
            "requestContext": {"http": {"method": method}},
            "body": body,
        }
        try:
            result = lambda_handler(event, None)
        except Exception as exc:                      # noqa: BLE001
            result = {
                "statusCode": 500,
                "headers": {"Content-Type": "application/json",
                            "Access-Control-Allow-Origin": "*"},
                "body": json.dumps({"ok": False, "error": repr(exc)}),
            }

        payload = result["body"].encode("utf-8")
        self.send_response(result["statusCode"])
        for key, value in result.get("headers", {}).items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_OPTIONS(self):                             # noqa: N802
        self._run("OPTIONS")

    def do_POST(self):                                # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        self._run("POST", self.rfile.read(length).decode("utf-8"))

    def do_GET(self):                                 # noqa: N802
        """A GET with no body runs the default bedroom scenario.

        Handy for checking the server is alive from a browser.
        """
        sample = {"length_m": 3.5, "width_m": 3.0, "height_m": 3.0,
                  "ventilation": "closed"}
        self._run("POST", json.dumps(sample))

    def log_message(self, fmt, *args):                # noqa: A003
        print(f"  {self.command} {self.path} -> {args[1]}")


def main() -> None:
    print(f"Band Kamra API on http://localhost:{PORT}")
    print("  POST a room description, or just open it in a browser to see a sample.")
    print("  Ctrl+C to stop.\n")
    ThreadingHTTPServer(("", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()

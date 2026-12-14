"""Loopback-only streaming server for the transaction lab and original simulator."""

import argparse
import json
import re
from functools import partial
from http.server import ThreadingHTTPServer

from engine import ROOT, Guest, compile_plan, validate

# The engine adds the original tools directory to the module path.
import lab as legacy  # isort: skip


class Handler(legacy.Handler):
    def do_GET(self):
        if self.path == "/":
            self.send_response(302)
            self.send_header("Location", "/arena/")
            self.end_headers()
        else:
            super().do_GET()

    def do_POST(self):
        if self.path not in ("/trial", "/audit-record"):
            return super().do_POST()
        if (
            self.headers.get("Host") != legacy.HOST
            or self.headers.get("Origin") != "http://" + legacy.HOST
            or self.headers.get("X-GripPact") != "run"
        ):
            return self.send_error(403)

        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= (4_000_000 if self.path == "/audit-record" else 32768):
                return self.send_error(413)
            data = json.loads(self.rfile.read(size))
            if self.path == "/audit-record":
                validate(data)
                return self.respond({"ok": True})
            compile_plan(data)
        except (
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            RecursionError,
            AttributeError,
            OverflowError,
        ):
            return self.send_error(422)

        if guest is None:
            return self.send_error(503)
        if not legacy.busy.acquire(False):
            return self.send_error(409)

        try:
            self.send_response(200)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True

            def emit(row):
                try:
                    self.wfile.write((json.dumps(row) + "\n").encode())
                except OSError:
                    pass  # a disconnected viewer must not abort a live transaction

            try:
                result = guest.run(data, emit)
                emit({"result": {k: v for k, v in result.items() if k != "rows"}})
            except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
                self.log_error("%s", error)
                emit({"error": "QNX execution or audit failed. Check the host log."})
        finally:
            legacy.busy.release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--guest", nargs=2)
    legacy.guest = parser.parse_args().guest
    if legacy.guest and not re.fullmatch(r"gp-[0-9]{8}T[0-9]{6}Z", legacy.guest[1]):
        parser.error("Invalid deployment")
    guest = Guest(legacy.guest[0]) if legacy.guest else None
    server = ThreadingHTTPServer(
        ("127.0.0.1", 3000), partial(Handler, directory=str(ROOT / "console"))
    )
    print("Transaction lab at http://127.0.0.1:3000/arena/", flush=True)
    server.serve_forever()

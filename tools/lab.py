"""Local trace viewer. An explicit deployment argument enables one-shot guest runs."""

import argparse
import json
import re
import subprocess
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock

from audit import PROFILES, REASONS, ROOT, require, verify
from sweep import check
from transport import ssh

HOST = "127.0.0.1:3000"
busy = Lock()


def experiment(request):
    case, fault = request["scenario"], request["fault"]
    require(case in PROFILES and fault in REASONS, "unknown experiment")
    alias, folder = guest
    with busy:
        data = subprocess.check_output(
            [*ssh(alias), f"./{folder}/grippact {case} {fault}"],
            timeout=15,
        )

    trace = verify(json.loads(data))
    require((trace["scenario"], trace["fault"]) == (case, fault), "wrong path")
    return trace


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/capabilities":
            self.respond({"guest": bool(guest)})
        else:
            super().do_GET()

    def do_POST(self):
        if (
            self.headers.get("Host") != HOST
            or self.headers.get("Origin") != "http://" + HOST
        ):
            self.send_error(403)
            return

        try:
            size = int(self.headers["Content-Length"])
            require(0 < size <= 65536, "size")
            payload = json.loads(self.rfile.read(size))

            if self.path == "/verify":
                self.respond(verify(payload))
            elif (
                self.path in ("/run", "/sweep")
                and guest
                and self.headers.get("X-GripPact") == "run"
            ):
                if self.path == "/run":
                    self.respond(experiment(payload))
                else:
                    alias, folder = guest

                    with busy:
                        grid = json.loads(
                            subprocess.check_output(
                                [*ssh(alias), f"./{folder}/sweep"], timeout=15
                            )
                        )

                    self.respond({"grid": grid, "result": check(grid)})
            else:
                self.send_error(404)
        except (ValueError, TypeError, KeyError, IndexError, RecursionError):
            self.send_error(422, "Trace rejected")
        except (subprocess.SubprocessError, OSError):
            self.send_error(502, "Guest unavailable")

    def respond(self, obj):
        data = json.dumps(obj, allow_nan=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--guest", nargs=2, metavar=("SSH_ALIAS", "DEPLOYMENT"))
    guest = parser.parse_args().guest
    if guest and (
        not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", guest[0])
        or not re.fullmatch(r"gp-[0-9]{8}T[0-9]{6}Z", guest[1])
    ):
        parser.error("expected a local SSH alias and gp-YYYYMMDDTHHMMSSZ")

    server = ThreadingHTTPServer(
        ("127.0.0.1", 3000), partial(Handler, directory=str(ROOT / "console"))
    )
    print("Custody lab at http://127.0.0.1:3000", flush=True)
    server.serve_forever()

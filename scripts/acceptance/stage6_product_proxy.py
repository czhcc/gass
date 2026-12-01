"""Serve the built workbench and forward its API to one managed loopback JVM."""

from http.client import HTTPConnection
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from uuid import uuid4


def serve(port, directory, upstream_port):
    upstream = f"http://127.0.0.1:{upstream_port}"
    ledger = Path(os.environ["STAGE6_PROXY_OBSERVATIONS"])
    ledger.mkdir()

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=directory, **kwargs)

        def log_message(self, *_args):
            pass

        def do_GET(self):
            if self.path.startswith("/api/"):
                self.forward()
            elif (re.fullmatch(r"/[a-zA-Z0-9._/-]*", self.path) and ".." not in self.path.split("/")
                  or re.fullmatch(r"/\?refresh=[a-zA-Z0-9-]{1,24}", self.path)):
                super().do_GET()
            else:
                self.send_error(404)

        def do_POST(self):
            if re.fullmatch(r"/api/(?:auth/(?:login|logout)|runs/[0-9a-f-]+/(?:step|actions))", self.path):
                self.forward()
            else:
                self.send_error(405)

        def forward(self):
            if not re.fullmatch(r"/api/[a-zA-Z0-9._?&=,%/-]+", self.path) or ".." in urlsplit(self.path).path.split("/"):
                self.send_error(400)
                return
            conn = HTTPConnection("127.0.0.1", upstream_port, timeout=30)
            assigned = False
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 <= length <= 1024 * 1024 or self.headers.get("Transfer-Encoding"):
                    self.send_error(400)
                    return
                headers = {name: self.headers[name] for name in
                           ("Cookie", "Accept", "Content-Type", "Last-Event-ID", "Idempotency-Key")
                           if name in self.headers}
                conn.request(self.command, self.path, self.rfile.read(length) if length else None, headers)
                response = conn.getresponse()
                if 300 <= response.status < 400:
                    self.send_error(502)
                    return
                self.send_response(response.status)
                assigned = True
                for name, value in response.getheaders():
                    if name.lower() in {"content-type", "content-length", "set-cookie", "cache-control"}:
                        self.send_header(name, value)
                if re.fullmatch(r"/api/runs/[0-9a-f-]+/(?:state|stream\?after=[0-9]+)", self.path):
                    ident = uuid4().hex
                    row = {"id": ident, "upstream": upstream + self.path,
                           "method": self.command, "status": response.status}
                    last = headers.get("Last-Event-ID")
                    if last is not None and "/stream?" in self.path and re.fullmatch(r"[0-9]{1,19}", last):
                        row["lastEventId"] = int(last)
                    (ledger / f"{ident}.json").write_text(json.dumps(row), encoding="utf-8")
                    self.send_header("X-Gass-Stage6-Route", ident)
                self.end_headers()
                while data := response.read1(65536):
                    self.wfile.write(data)
                    self.wfile.flush()
            except (OSError, ValueError):
                if not assigned:
                    self.send_error(502)
            finally:
                conn.close()

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        server.serve_forever()


if __name__ == "__main__":
    serve(int(sys.argv[1]), sys.argv[2], int(sys.argv[3]))

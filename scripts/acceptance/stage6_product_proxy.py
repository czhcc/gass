"""Serve the built workbench and forward its API to one managed loopback JVM."""

from http.client import HTTPConnection
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import sys
from threading import Lock
from urllib.parse import urlsplit
from uuid import uuid4

from stage6_product import DELIVERY_FAULT, LIMIT, RUN, authority, store_point


def deliver_fault(response, send, record):
    """Reorder and repeat exactly two real frames on the selected test connection."""
    frames = []
    while len(frames) < 2:
        frame = bytearray()
        while line := response.readline(LIMIT):
            frame.extend(line)
            if len(frame) > LIMIT:
                raise ValueError("SSE frame exceeds observation bound")
            if not line.strip():
                break
        if not frame:
            raise ValueError("approved SSE fault requires two upstream frames")
        ident = re.search(rb"(?m)^id:\s*(\d+)\s*$", frame)
        if ident and re.search(rb"(?m)^event:\s*simulation\s*$", frame):
            frames.append((int(ident[1]), bytes(frame)))
        else:
            send(frame)
    (first, left), (second, right) = frames
    if first >= second:
        raise ValueError("native SSE stream already violates order")
    record({"source": DELIVERY_FAULT, "received": [first, second], "delivered": [second, first, second]})
    send(right + left + right)


def serve(port, directory, upstream_port):
    upstream = f"http://127.0.0.1:{upstream_port}"
    ledger = Path(os.environ["STAGE6_PROXY_OBSERVATIONS"])
    ledger.mkdir()
    slot_file = Path(os.environ["STAGE6_PROXY_WINDOW"])
    database = Path(os.environ["STAGE6_DATABASE"])
    key = os.environ["STAGE6_AUTHORITY_KEY"]
    injected_windows = set()
    injection_lock = Lock()

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=directory, **kwargs)

        def log_message(self, *_args):
            pass

        def send_response(self, code, message=None):
            super().send_response(code, message)
            if not self.path.startswith("/api/"):
                return
            path = urlsplit(self.path).path
            slot = getattr(self, "slot", None) or self.active_slot()
            ident = uuid4().hex
            self.observation_path = ledger / f"{ident}.json"
            self.observation = {"id": ident, "upstream": upstream + path, "path": path,
                                "method": self.command, "status": code, "window": slot.get("id"),
                                "authority": authority(key, self.headers.get("Cookie", ""))}
            if re.fullmatch(rf"/api/runs/{RUN}/stream", path):
                cursor = urlsplit(self.path).query
                if re.fullmatch(r"after=[0-9]{1,19}", cursor):
                    self.observation["upstream"] += "?" + cursor
                last = self.headers.get("Last-Event-ID")
                if last is not None and re.fullmatch(r"[0-9]{1,19}", last):
                    self.observation["lastEventId"] = int(last)
            if re.fullmatch(rf"/api/runs/{RUN}/replay", path):
                cursor = re.fullmatch(r"sequence=([0-9]{1,19})", urlsplit(self.path).query)
                if cursor:
                    self.observation["historySequence"] = int(cursor[1])
            if getattr(self, "rest_point", None):
                self.observation["restPoint"] = self.rest_point
            self.update_observation()
            self.send_header("X-Gass-Stage6-Route", ident)

        def active_slot(self):
            try:
                return json.loads(slot_file.read_bytes())
            except FileNotFoundError:
                return {}

        def update_observation(self, **fields):
            self.observation.update(fields)
            temp = self.observation_path.with_suffix(".tmp")
            temp.write_text(json.dumps(self.observation), encoding="utf-8")
            temp.replace(self.observation_path)

        def send_chunk(self, data):
            self.wfile.write(data)
            self.wfile.flush()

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
                self.slot = self.active_slot()
                match = re.fullmatch(rf"/api/runs/({RUN})/state", self.path)
                receipt = None
                if match:
                    try:
                        receipt = store_point(database, match[1])
                    except ValueError:
                        # Forward unknown runs normally. No successful point may be claimed.
                        pass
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
                body = None
                if match and response.status == 200:
                    body = response.read(LIMIT + 1)
                    if len(body) > LIMIT:
                        raise ValueError("product state exceeds observation bound")
                    self.rest_point = {"before": receipt, "after": store_point(database, match[1])}
                inject = (self.slot.get("deliveryFault") == DELIVERY_FAULT and
                          re.fullmatch(rf"/api/runs/{RUN}/stream\?after=[0-9]+", self.path)
                          and response.status == 200 and response.getheader("Content-Type", "").startswith("text/event-stream"))
                if inject:
                    with injection_lock:
                        window = self.slot["id"]
                        inject = window not in injected_windows
                        injected_windows.add(window)
                self.send_response(response.status)
                assigned = True
                for name, value in response.getheaders():
                    if name.lower() in {"content-type", "content-length", "set-cookie", "cache-control"} and (
                            not inject or name.lower() != "content-length"):
                        self.send_header(name, value)
                self.end_headers()
                if body is not None:
                    self.send_chunk(body)
                    return
                if inject:
                    deliver_fault(response, self.send_chunk, lambda fault: self.update_observation(fault=fault))
                    self.close_connection = True
                    self.update_observation(disconnectAfterFault=True)
                    return
                while data := response.read1(65536):
                    self.send_chunk(data)
            except (OSError, ValueError):
                if not assigned:
                    self.send_error(502)
            finally:
                conn.close()

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        server.serve_forever()


if __name__ == "__main__":
    serve(int(sys.argv[1]), sys.argv[2], int(sys.argv[3]))

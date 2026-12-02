"""Serve the built workbench and forward its API to one managed loopback JVM."""

from base64 import b64encode
from hashlib import sha256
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


READ_ROUTES = tuple(re.compile(route) for route in (
    r"/api/auth/me", r"/api/(?:branches|models|scenario-profiles|scenarios|worlds|runs)",
    r"/api/runs/compare", r"/api/rules/published", rf"/api/scenarios/{RUN}",
    rf"/api/worlds/{RUN}(?:/graph)?", r"/api/domains/(?:bank|information)/(?:ontology|actions)",
    rf"/api/runs/{RUN}(?:/(?:agents|state|graph|workbench|reasoning-requests|tasks|outcome|usage|events|stream|"
    r"replay|evaluation|checkpoints|scheduling|action-capabilities|causality|causal-snapshot|rules))?",
    rf"/api/runs/{RUN}/knowledge/(?:settings|provenance|candidates/{RUN}(?:/preview)?)",
))
WRITE_ROUTES = {method: tuple(re.compile(route) for route in routes) for method, routes in {
    "POST": (r"/api/auth/(?:login|logout)", r"/api/scenario-objectives/preview", r"/api/scenarios",
             rf"/api/scenarios/{RUN}/runs", rf"/api/runs/{RUN}/(?:initial-input|inject|step|pause|resume|stop|fork|actions)",
             rf"/api/runs/{RUN}/knowledge/(?:query|imports|grants/revoke|candidates/{RUN}/reject)"),
    "PUT": (rf"/api/scenarios/{RUN}",),
}.items()}


def approved_product_route(method, target, slot):
    """Allow only workbench operations on the current managed JVM, with read-only replay windows."""
    if not re.fullmatch(r"/api/[a-zA-Z0-9._?&=,%/-]+", target):
        return False
    route = urlsplit(target)
    if method == "GET":
        return any(rule.fullmatch(route.path) for rule in READ_ROUTES)
    return ("history" not in slot and not route.query and "?" not in target
            and any(rule.fullmatch(route.path) for rule in WRITE_ROUTES.get(method, ())))


def observed_body(raw):
    return {"sha256": sha256(raw).hexdigest(), "base64": b64encode(raw).decode("ascii")}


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
                                "authority": authority(key, self.headers.get("Cookie", "")),
                                "forwarded": getattr(self, "forwarded", False)}
            if getattr(self, "business_exchange", None) is not None:
                self.observation["businessExchange"] = self.business_exchange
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
            self.forward()

        def do_PUT(self):
            self.forward()

        def forward(self):
            self.slot = self.active_slot()
            if not approved_product_route(self.command, self.path, self.slot):
                self.send_error(405)
                return
            conn = HTTPConnection("127.0.0.1", upstream_port, timeout=30)
            assigned = False
            try:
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
                request_body = self.rfile.read(length) if length else b""
                if len(request_body) != length:
                    self.send_error(400)
                    return
                conn.request(self.command, self.path, request_body if length else None, headers)
                self.forwarded = True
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
                if self.command in WRITE_ROUTES and not self.path.startswith("/api/auth/"):
                    body = response.read(LIMIT + 1)
                    if len(body) > LIMIT:
                        raise ValueError("business response exceeds observation bound")
                    self.business_exchange = {"request": observed_body(request_body), "response": observed_body(body)}
                    if "Idempotency-Key" in headers:
                        self.business_exchange["idempotencyKey"] = headers["Idempotency-Key"]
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

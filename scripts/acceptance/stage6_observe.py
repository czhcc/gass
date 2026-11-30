"""Independent HTTP observations recorded by the trusted Stage 6 collector."""

from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request
from uuid import uuid4

import stage6_evidence as evidence


LIMIT = 1024 * 1024


def json_exchange(opener, address, method="GET"):
    request = Request(address, method=method)
    try:
        response = opener.open(request, timeout=10)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("observation body exceeds the capture bound")
        return {"method": method, "address": address, "status": response.code,
                "sha256": hashlib.sha256(raw).hexdigest(), "body": json.loads(raw)}


def snapshot(opener, address, path):
    result = json_exchange(opener, address + path)
    if result["status"] != 200 or not isinstance(result["body"], dict):
        raise ValueError("managed backend failed to provide the required snapshot")
    return result


def protocol_document(raw, mime_type):
    if mime_type == "text/event-stream":
        for block in raw.decode().replace("\r\n", "\n").split("\n\n"):
            body = "\n".join(line[5:].lstrip() for line in block.splitlines() if line.startswith("data:"))
            if body:
                result = json.loads(body)
                if isinstance(result, dict) and ("result" in result or "error" in result):
                    return result
        return {}
    return json.loads(raw) if raw else {}


def redact(value):
    if isinstance(value, dict):
        result = {}
        for name, item in value.items():
            if name in {"authorization", "apiKey", "token", "arguments"}:
                continue
            if name in {"content", "text", "input"} and isinstance(item, str):
                item = hashlib.sha256(item.encode()).hexdigest() if item else item
            result[name] = redact(item)
        return result
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


@contextmanager
def protocol_proxy(opener, contract, ledger, upstream_token=None):
    """Forward only the approved endpoint and retain observations in collector memory."""
    evidence.validate_protocol(contract)
    endpoint = contract["endpoint"]
    route = urlsplit(endpoint).path
    transactions = []
    ledger.mkdir()

    class Observer(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            return

        def do_POST(self):
            if self.path != route or self.headers.get_content_type() != "application/json":
                self.send_error(404)
                return
            try:
                size = int(self.headers.get("Content-Length", "-1"))
                if not 0 < size <= LIMIT:
                    self.send_error(413)
                    return
                raw = self.rfile.read(size)
                body = json.loads(raw)
                if not isinstance(body, dict):
                    self.send_error(400)
                    return
                if contract["mode"] == "REAL_MCP":
                    method = body.get("method")
                    op = f"tools/call:{body.get('params', {}).get('name')}" if method == "tools/call" else method
                    if op not in contract["operations"] and op != "notifications/initialized":
                        self.send_error(403)
                        return
                elif body.get("model") != contract["model"] or body.get("stream"):
                    self.send_error(403)
                    return
                headers = {key: self.headers[key] for key in ("Content-Type", "Accept", "Mcp-Session-Id",
                                                               "MCP-Protocol-Version") if key in self.headers}
                if upstream_token:
                    headers["Authorization"] = "Bearer " + upstream_token
                request = Request(endpoint, data=raw, method="POST", headers=headers)
                with opener.open(request, timeout=30) as upstream:
                    payload = upstream.read(LIMIT + 1)
                    if len(payload) > LIMIT:
                        self.send_error(502)
                        return
                    status = upstream.status
                    mime_type = upstream.headers.get_content_type()
                    session = upstream.headers.get("Mcp-Session-Id")
                ident = uuid4().hex
                if body.get("method") != "notifications/initialized":
                    row = {"id": ident, "endpoint": endpoint, "method": "POST", "status": status,
                           "providerId": contract["providerId"], "requestSha256": hashlib.sha256(raw).hexdigest(),
                           "configurationSha256": evidence.protocol_fingerprint(contract),
                           "responseSha256": hashlib.sha256(payload).hexdigest(), "request": redact(body),
                           "response": redact(protocol_document(payload, mime_type))}
                    transactions.append(row)
                    (ledger / (ident + ".json")).write_text(json.dumps({"id": ident}), encoding="utf-8")
                self.send_response(status)
                self.send_header("Content-Type", mime_type)
                self.send_header("Content-Length", str(len(payload)))
                self.send_header("X-Stage6-Transaction", ident)
                if session:
                    self.send_header("Mcp-Session-Id", session)
                self.end_headers()
                self.wfile.write(payload)
            except (OSError, ValueError, TypeError):
                self.send_error(502)

    with ThreadingHTTPServer(("127.0.0.1", 0), Observer) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}{route}", transactions
        finally:
            server.shutdown()
            thread.join()

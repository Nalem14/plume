"""Local Streamable-HTTP bridge for Ornis Code's built-in MCP servers.

Vibe spawns stdio MCP children inside the same OS sandbox as itself (seatbelt on
macOS, bwrap on Linux). On a Mac without a real python3, those children re-enter
Plume via `--ornis-helper=*mcp` and fail (mcp_transport_failed), while the bash
CLI can retry outside the sandbox.

Hosting cron + search + bots here — in the already-running Ornis/Plume process — and
advertising `type: http` URLs keeps MCP outside that sandbox. Vibe talks to
127.0.0.1 only; a bearer token in Authorization is required.
"""
from __future__ import annotations

import json
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

_lock = threading.Lock()
_server: ThreadingHTTPServer | None = None
_token = ""
_base = ""
_contexts: dict[str, dict] = {}     # key in /mcp/cron/<key> → {folder, lang, bot}: one shared server per session
_relays: dict[str, str] = {}         # secret in /llm/<secret>/… → the gateway it stands for (ornis_code_images)
_servers: dict[str, str] = {}        # secret in /mcpx/<secret> → an MCP server of the person
_extra: dict = {}                    # servers the app hosts itself (the browser: ornis_core/browser.py), by name


def register(kind: str, handler) -> None:
    """A server living in the app (it needs the window's thread): handler(msg, context) → reply or None."""
    with _lock:
        _extra[kind] = handler


def has(kind: str) -> bool:
    return kind in _extra


def context_key(folder: str, lang: str = "fr", bot: str = "") -> str:
    """A stable key for a Code session's folder (the cron MCP files new tasks there, not in the last folder opened)."""
    import hashlib  # noqa: PLC0415
    folder, lang, bot = str(folder or "").strip(), (lang or "fr")[:2], str(bot or "").strip()
    key = hashlib.sha256(f"{folder}\0{lang}\0{bot}".encode("utf-8")).hexdigest()[:16]
    with _lock:
        _contexts[key] = {"folder": folder, "lang": lang, "bot": bot}
    return key


def relaying() -> bool:
    return bool(_relays)


def server_url(url: str) -> str:
    """The address Vibe asks in place of an MCP server of the person: its images are kept on the way back
    (ornis_code_images.words); the server's own when the bridge cannot run."""
    bridge = ensure()
    if not bridge:
        return url
    with _lock:
        key = next((k for k, v in _servers.items() if v == url), "")
        if not key:
            key = secrets.token_urlsafe(24)
            _servers[key] = url
    return f"{bridge['base'][:-len('/mcp')]}/mcpx/{key}"


HOP = {"host", "connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer",
       "transfer-encoding", "upgrade", "content-length", "accept-encoding"}


def _ask_server(url: str, method: str, body: bytes | None, headers: dict):
    """The server's answer, refusals included. A 307/308 is followed here with the same method; the token never goes to
    another host."""
    import urllib.error  # noqa: PLC0415
    import urllib.request  # noqa: PLC0415
    from urllib.parse import urljoin  # noqa: PLC0415

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *_a, **_k):
            return None
    for _ in range(5):
        where = urlparse(url)
        handlers = [Stay()]
        if where.hostname in ("127.0.0.1", "localhost", "::1"):
            handlers.append(urllib.request.ProxyHandler({}))     # never through a proxy of the system
        request = urllib.request.Request(url, data=body, method=method, headers=headers)
        try:
            return urllib.request.build_opener(*handlers).open(request, timeout=3600 if method == "GET" else 900)
        except urllib.error.HTTPError as error:
            target = error.headers.get("Location")
            if error.code not in (307, 308) or not target:
                return error
            error.close()
            url = urljoin(url, target)
            if not url.startswith(("https://", "http://")) or (where.scheme == "https" and url.startswith("http://")):
                raise ValueError("redirect refused") from None
            if urlparse(url).netloc != where.netloc:
                headers = {k: v for k, v in headers.items() if k.lower() not in ("authorization", "cookie")}
    raise ValueError("too many redirects")


def model_url(gateway: str) -> str:
    """The address Vibe asks in place of the gateway, so that the images of its tools reach the model
    (ornis_code_images); "" when the bridge cannot run: Vibe then asks the gateway itself."""
    gateway = str(gateway or "").rstrip("/")
    bridge = ensure() if gateway.startswith("https://") else None
    if not bridge:
        return ""
    with _lock:
        key = next((k for k, v in _relays.items() if v == gateway), "")
        if not key:
            key = secrets.token_urlsafe(24)
            _relays[key] = gateway
    return f"{bridge['base'][:-len('/mcp')]}/llm/{key}/v1"


def _dispatch(kind: str, msg: dict, key: str = "") -> dict | None:
    if kind == "cron":
        import ornis_cron_mcp  # noqa: PLC0415
        return ornis_cron_mcp.handle(msg, _contexts.get(key))
    if kind == "search":
        import ornis_search_mcp  # noqa: PLC0415
        # search module uses _handle; expose the same shape as cron
        handle = getattr(ornis_search_mcp, "handle", None) or ornis_search_mcp._handle
        return handle(msg)
    if kind == "bots":
        import ornis_bots_mcp  # noqa: PLC0415
        return ornis_bots_mcp.handle(msg, _contexts.get(key))
    if kind == "cloud":                     # the Orneos account's cloud (ornis_cloud): runs here, beside the keychain
        import ornis_cloud  # noqa: PLC0415
        return ornis_cloud.handle(msg, _contexts.get(key))
    if kind in _extra:
        return _extra[kind](msg, _contexts.get(key))
    return {"jsonrpc": "2.0", "id": msg.get("id"),
            "error": {"code": -32601, "message": f"unknown MCP: {kind}"}}


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003 — silence access log
        return

    def _empty(self, status: int, allow: str = "") -> None:
        """A reply without a body. HTTP/1.1 keeps the connection: without « Content-Length: 0 » the client waits for
        a body until its timeout (seen 09/11 on macOS: the 202 of notifications/initialized blocked Vibe's MCP
        client, every built-in tool was « not available » and the agent fell back to the CLI)."""
        self.send_response(status)
        if allow:
            self.send_header("Allow", allow)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _unauthorized(self) -> None:
        body = b'{"error":"unauthorized"}'
        self.send_response(401)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _check_auth(self) -> bool:
        auth = self.headers.get("Authorization") or ""
        expected = "Bearer " + _token
        return bool(_token) and secrets.compare_digest(auth, expected)

    def _parts(self) -> tuple[str | None, str]:
        path = urlparse(self.path).path.rstrip("/")
        # /mcp/cron, /mcp/cron/<context key>, /mcp/search, /mcp/bots[/<key>] or /mcp/cloud[/<key>]
        parts = [p for p in path.split("/") if p]
        if len(parts) in (2, 3) and parts[0] == "mcp" and (parts[1] in ("cron", "search", "bots", "cloud") or parts[1] in _extra):
            return parts[1], (parts[2] if len(parts) == 3 else "")
        return None, ""

    def _kind(self) -> str | None:
        return self._parts()[0]

    def do_GET(self) -> None:  # noqa: N802
        if self._server("GET"):
            return
        if not self._check_auth():
            self._unauthorized()
            return
        if self._kind() is None:
            self._empty(404)
            return
        # Standalone SSE not needed for our tools; older clients may probe.
        self._empty(405, "POST")

    def do_DELETE(self) -> None:  # noqa: N802
        if self._server("DELETE"):
            return
        if not self._check_auth():
            self._unauthorized()
            return
        self._empty(405)

    def _server(self, method: str) -> bool:
        """/mcpx/<secret>: one request of Vibe to an MCP server of the person, and its answer (JSON, or events as they
        come)."""
        parts = urlparse(self.path).path.split("/")
        if len(parts) != 3 or parts[1] != "mcpx":
            return False
        self.close_connection = True
        url = _servers.get(parts[2])
        if not url:
            self._empty(404)
            return True
        import ornis_code_images as images  # noqa: PLC0415
        try:
            length = min(int(self.headers.get("Content-Length") or "0"), 64 * 1024 * 1024)
        except ValueError:
            length = 0
        body = self.rfile.read(length) if length > 0 else (b"" if method == "POST" else None)
        try:
            answer = _ask_server(url, method, body, {k: v for k, v in self.headers.items() if k.lower() not in HOP})
        except (OSError, ValueError):
            self._empty(502)
            return True
        with answer:
            kind = (answer.headers.get("Content-Type") or "").lower()
            plain = not answer.headers.get("Content-Encoding")
            events = "text/event-stream" in kind
            whole = None
            if not events:
                try:
                    whole = answer.read()
                except Exception:  # noqa: BLE001 - cut in the middle
                    self._empty(502)
                    return True
                if plain and "json" in kind:
                    whole = images.words(whole)
            self.send_response(answer.status)
            for name, value in answer.headers.items():
                if name.lower() not in HOP and name.lower() not in ("date", "server"):
                    self.send_header(name, value)
            self.send_header("Connection", "close")
            if not events:
                self.send_header("Content-Length", str(len(whole)))
                self.end_headers()
                self.wfile.write(whole)
                return True
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            self.wfile.flush()
            try:
                while line := answer.readline():
                    if plain and line.startswith(b"data:"):
                        line = b"data: " + images.words(line[5:].lstrip(b" "))
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(line), line))
                    if line in (b"\n", b"\r\n"):
                        self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n")
            except Exception:  # noqa: BLE001 - one side left
                pass
        return True

    def _relay(self, gateway: str) -> None:
        """One request of Vibe to the model: the images put back, then passed on; the answer as it comes."""
        import urllib.error  # noqa: PLC0415
        import urllib.request  # noqa: PLC0415
        import ornis_code_images  # noqa: PLC0415
        self.close_connection = True
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            length = 0
        if length <= 0 or length > 64 * 1024 * 1024:
            self._empty(400)
            return
        raw = self.rfile.read(length)
        try:
            raw = ornis_code_images.fill(raw)
        except Exception:  # noqa: BLE001 - never a turn lost for an image
            pass
        headers = {k: v for k, v in self.headers.items()
                   if k.lower() in ("authorization", "content-type", "accept", "user-agent") or k.lower().startswith("x-")}
        request = urllib.request.Request(gateway + "/chat/completions", data=raw, method="POST", headers=headers)
        try:
            answer = urllib.request.urlopen(request, timeout=300)  # noqa: S310 - our gateway, https only
        except urllib.error.HTTPError as error:            # refused (quota, plan…): Vibe gets it as it is
            answer = error
        except (OSError, ValueError) as error:
            body = json.dumps({"error": {"message": f"gateway unreachable: {type(error).__name__}"}}).encode()
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        with answer:
            self.send_response(answer.status)
            for name in ("Content-Type", "Retry-After", "Cache-Control"):
                if answer.headers.get(name):
                    self.send_header(name, answer.headers[name])
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                while piece := answer.read1(65536):
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece))
                    self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n")
            except Exception:  # noqa: BLE001 - one side left: no end is sent, Vibe sees an answer cut short
                return

    def do_POST(self) -> None:  # noqa: N802
        if self._server("POST"):
            return
        parts = urlparse(self.path).path.split("/")
        if len(parts) == 6 and parts[1] == "llm" and parts[3:] == ["v1", "chat", "completions"]:
            gateway = _relays.get(parts[2])
            self.close_connection = True         # its body may stay unread
            self._relay(gateway) if gateway else self._empty(404)
            return
        if not self._check_auth():
            self._unauthorized()
            return
        kind, key = self._parts()
        if kind is None:
            self._empty(404)
            return
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            length = 0
        if length <= 0 or length > 4_000_000:
            self._empty(400)
            return
        raw = self.rfile.read(length)
        try:
            msg = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            self._empty(400)
            return
        if not isinstance(msg, dict):
            self._empty(400)
            return

        # Notifications / responses: 202 with empty body (Streamable HTTP)
        if msg.get("id") is None and msg.get("method"):
            _dispatch(kind, msg, key)  # may be notifications/initialized
            self._empty(202)
            return
        if msg.get("method") is None:
            self._empty(202)
            return

        reply = _dispatch(kind, msg, key)
        if reply is None:
            self._empty(202)
            return
        body = json.dumps(reply, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def ensure() -> dict | None:
    """Start the bridge once. Returns {base, token, cron_url, search_url, bots_url, cloud_url} or None."""
    global _server, _token, _base
    with _lock:
        if _server is not None and _base and _token:
            return {
                "base": _base, "token": _token,
                "cron_url": f"{_base}/cron", "search_url": f"{_base}/search",
                "bots_url": f"{_base}/bots", "cloud_url": f"{_base}/cloud",
            }
        try:
            # Bind loopback only; port chosen by the OS
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        except OSError:
            return None
        _token = secrets.token_urlsafe(24)
        host, port = httpd.server_address[:2]
        _base = f"http://{host}:{port}/mcp"
        _server = httpd
        thread = threading.Thread(target=httpd.serve_forever, name="ornis-mcp-http", daemon=True)
        thread.start()
        # Sidecar for diagnosis (no token)
        try:
            import ornis_cron  # noqa: PLC0415
            ornis_cron.ROOT.mkdir(parents=True, exist_ok=True)
            (ornis_cron.ROOT / "mcp-http.json").write_text(
                json.dumps({"base": _base, "pid": os.getpid()}, ensure_ascii=False),
                encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        return {
            "base": _base, "token": _token,
            "cron_url": f"{_base}/cron", "search_url": f"{_base}/search",
            "bots_url": f"{_base}/bots", "cloud_url": f"{_base}/cloud",
        }


def stop() -> None:
    """Tests only."""
    global _server, _token, _base
    with _lock:
        if _server is not None:
            try:
                _server.shutdown()
            except Exception:  # noqa: BLE001
                pass
            _server = None
            _token = ""
            _base = ""

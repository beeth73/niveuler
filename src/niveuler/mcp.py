# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""MCP both ways: niveuler as a server for any agent, and other MCP servers as connectors (decision D27).

Serve niveuler's tools to Claude, Cursor, VS Code or any MCP client:

    $ niveuler mcp                     # stdio; in Claude Code: claude mcp add niveuler -- niveuler mcp

Use another MCP server from niveuler (Canva, a file host, a stock library ...):

    >>> nl.mcp.add_connector("canva", preset="canva")       # Canva's AI Connector, sign-in in your browser
    >>> with nl.mcp.connect("canva") as c:
    ...     print([t["name"] for t in c.tools()])
    ...     c.call("search-designs", {"query": "year end"})

The protocol (newline-delimited JSON-RPC 2.0 over stdio, or Streamable HTTP) is implemented here with
the standard library, so it works the same with every client and on every system, and does not break
when an SDK changes its API. niveuler's own server is read-only: its tools look, measure, review and
transcribe, and write only into niveuler's cache.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import __version__, _net, config, tools

PROTOCOL = "2025-06-18"
MAX_REPLY = 32 * 1024 * 1024   # bytes in one reply from a connector (review finding 16)
MAX_REQUEST = 8 * 1024 * 1024  # characters in one request to niveuler's own server (0.1.5): read no further
MAX_BATCH = 50                 # requests in one JSON-RPC batch (0.1.5)
SUPPORTED = {"2024-11-05", "2025-03-26", "2025-06-18"}

PRESETS = {
    # Canva's AI Connector: Streamable HTTP with OAuth; the mcp-remote bridge opens the browser for sign-in
    # and keeps the token itself, so niveuler never holds Canva credentials.
    "canva": {"command": ["npx", "-y", "mcp-remote@0.19.1", "https://mcp.canva.com/mcp"],
              "note": "Canva AI Connector; first use opens Canva sign-in in your browser. mcp-remote is pinned "
                      "(reviewed 0.19.1); raise the pin deliberately, never @latest"},
}


# ================================================================ server

def _content(result: dict) -> list[dict]:
    items = [{"type": "text", "text": json.dumps(result, ensure_ascii=False, default=str)}]
    sheet = result.get("saved_to") if isinstance(result, dict) else None
    if sheet and str(sheet).endswith(".png") and Path(sheet).is_file():  # let the agent see contact sheets
        items.append({"type": "image", "mimeType": "image/png", "data": base64.b64encode(Path(sheet).read_bytes()).decode()})
    return items


def _error(mid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


# Tools that write anything at all (QA round 3, finding 7). None writes media; each scans the folder (which
# records it as holding originals, so renders never write into it, and keeps the catalog cache) or keeps an
# analysis cache; render_draft writes a draft film to niveuler's own folder. Only drift, review and verify
# read and nothing else.
_SCANS = "records the folder as holding originals and keeps its catalog cache"
WRITES = {"find": _SCANS, "look": _SCANS, "measure": _SCANS, "propose_cut": _SCANS,
          "song": _SCANS + ", and caches the song's analysis", "transcribe": _SCANS + ", and caches the transcript",
          "edit_cut": "scans the folder when a change names a file by id (" + _SCANS + ")",
          "render_draft": "renders a draft film into niveuler's own drafts folder (0.1.4), never beside originals"}


def tool_list() -> list[dict]:
    """The tools as MCP lists them, with hints that say honestly which ones write."""
    return [{"name": t["name"], "description": t["description"], "inputSchema": t["input_schema"],
             "annotations": {"readOnlyHint": t["name"] not in WRITES, "idempotentHint": True,
                             "destructiveHint": False, "openWorldHint": False}}
            for t in tools.describe()]


def handle(msg) -> dict | None:
    """One JSON-RPC message in, one response out (None for notifications). Never raises: a malformed
    message gets a JSON-RPC error (review finding 3)."""
    if not isinstance(msg, dict):
        return _error(None, -32600, "invalid request: each message must be a JSON object")
    mid = msg.get("id")
    if (mid is not None and not isinstance(mid, (str, int))) or isinstance(mid, bool):
        return _error(None, -32600, "invalid request: id must be a string or a number")
    method, params = msg.get("method"), msg.get("params")
    if not isinstance(method, str):
        return _error(mid, -32600, "invalid request: method must be a string")
    if mid is None:  # notification (initialized, cancelled ...)
        return None
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return _error(mid, -32602, "invalid params: params must be an object")
    try:
        return _dispatch(mid, method, params)
    except Exception as e:  # the server keeps running whatever happens in one call
        return _error(mid, -32603, f"internal error: {type(e).__name__}: {e}"[:500])


def _dispatch(mid, method: str, params: dict) -> dict:
    def ok(result):
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    if method == "initialize":
        asked = params.get("protocolVersion", PROTOCOL)
        return ok({"protocolVersion": asked if asked in SUPPORTED else PROTOCOL,
                   "capabilities": {"tools": {"listChanged": False}},
                   "serverInfo": {"name": "niveuler", "version": __version__},
                   "instructions": "niveuler reads a media folder (any video, photo, RAW or audio) and helps edit "
                                   "films safely. Start with `find` on a folder. No tool changes or writes media; "
                                   "tools that scan a folder record it as holding originals (so renders never "
                                   "write into it), and tools keep caches. `transcribe` can take minutes on long files."})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": tool_list()})
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments")
        if not isinstance(name, str):
            return _error(mid, -32602, "invalid params: name must be a string")
        if args is None:
            args = {}
        if not isinstance(args, dict):
            return _error(mid, -32602, "invalid params: arguments must be an object")
        result = tools.call(name, args)
        return ok({"content": _content(result), "isError": result.get("kind") == "error",
                   "structuredContent": result})
    return _error(mid, -32601, f"method not found: {method[:100]}")


def serve(stdin=None, stdout=None) -> None:
    """Run the stdio server until stdin closes. Logs go to stderr; stdout carries only protocol messages."""
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    while True:
        line = stdin.readline(MAX_REQUEST + 1)       # never more than the limit in memory at once
        if not line:
            break
        if len(line) > MAX_REQUEST:
            while line and not line.endswith("\n"):   # skip the rest of the oversized request
                line = stdin.readline(1 << 20)
            out: object = _error(None, -32600, f"invalid request: too large (over {MAX_REQUEST:,} characters)")
            stdout.write(json.dumps(out) + "\n")
            stdout.flush()
            continue
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except (json.JSONDecodeError, RecursionError):
            out = _error(None, -32700, "parse error")
        else:
            if isinstance(msg, list):
                if not msg:
                    out = _error(None, -32600, "invalid request: empty batch")
                elif len(msg) > MAX_BATCH:
                    out = _error(None, -32600, f"invalid request: a batch may hold at most {MAX_BATCH} requests, "
                                               f"not {len(msg)}")
                else:
                    replies = [r for r in (handle(m) for m in msg) if r is not None]
                    out = replies or None
            else:
                out = handle(msg)
        if out:
            stdout.write(json.dumps(out, ensure_ascii=False, default=str) + "\n")
            stdout.flush()


# ================================================================ connectors (client)

# What a connector program gets from niveuler's environment: what programs need to run (paths, home, locale,
# temp, proxies, Node's settings) and nothing else, so API keys meant for niveuler or other tools never reach a
# third-party program (review finding 16). A connector that needs a key names it in `env`.
CHILD_ENV = {"PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "LANGUAGE", "TERM", "TMPDIR", "TEMP", "TMP",
             "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy",
             "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "APPDATA", "LOCALAPPDATA", "USERPROFILE",
             "PROGRAMFILES", "PROGRAMDATA", "NVM_DIR", "NODE_PATH", "NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE"}
CHILD_PREFIXES = ("LC_", "XDG_", "npm_config_", "NPM_CONFIG_")


def child_env(c) -> dict[str, str]:
    """The environment an MCP connector's program starts with: only the system, locale, proxy and Node.js
    variables a program needs to run (PATH, HOME, LANG, HTTPS_PROXY, NODE_PATH and the like; `CHILD_ENV`), plus the
    connector's own `env`. Other variables, such as API keys, are not passed on.
    """
    base = {k: v for k, v in os.environ.items() if k in CHILD_ENV or k.startswith(CHILD_PREFIXES)}
    return {**base, **c.env}


class ConnectorError(RuntimeError):
    """A connector failed to start, answer or call a tool. The message carries the server's words."""


@dataclass
class Connector:
    name: str
    command: list[str] | None = None          # stdio server: the program and its arguments
    url: str | None = None                    # Streamable HTTP server
    headers_env: dict[str, str] = field(default_factory=dict)  # header name -> environment variable holding its value
    env: dict[str, str] = field(default_factory=dict)          # extra environment for a stdio server
    note: str = ""


def _file() -> Path:
    return config.root() / "connectors.json"


def connectors() -> dict[str, Connector]:
    """The MCP connectors added with `add_connector`, by name."""
    return config.load_entries(_file(), Connector, "MCP connectors")


def add_connector(name: str, *, preset: str | None = None, command: list[str] | None = None, url: str | None = None,
                  headers_env: dict[str, str] | None = None, env: dict[str, str] | None = None) -> Connector:
    """Register an MCP server. Give a preset ("canva"), a stdio `command`, or an HTTP `url`. Secrets are
    never stored: `headers_env` maps a header (e.g. Authorization) to the environment variable holding it."""
    if preset:
        if preset not in PRESETS:
            raise ValueError(f"no preset '{preset}'; presets: {', '.join(PRESETS)}: use one of those")
        c = Connector(name, **PRESETS[preset])  # type: ignore[arg-type]  # presets are checked by test_models_mcp
    elif bool(command) == bool(url):
        raise ValueError("give exactly one of preset, command or url")
    else:
        c = Connector(name, command=command, url=url, headers_env=headers_env or {}, env=env or {})
    all_ = {k: asdict(v) for k, v in connectors().items()}
    all_[name] = asdict(c)
    config.write_json(_file(), all_)
    return c


def remove_connector(name: str) -> None:
    """Forget connector `name`. Removing one that does not exist does nothing."""
    config.write_json(_file(), {k: asdict(v) for k, v in connectors().items() if k != name})


class Session:
    """A live connection to one MCP server. Use as a context manager."""

    def __init__(self, c: Connector, timeout: float = 120.0):
        self.c, self.timeout, self._id, self._proc, self._sid = c, timeout, 0, None, None
        self._call_lock = threading.Lock()    # one request and its answer at a time (final QA: threads stole answers)
        self._write_lock = threading.Lock()   # the reader also writes refusals to the server
        self.server_info: dict = {}

    # -- transport
    def _next(self) -> int:
        self._id += 1
        return self._id

    def _start_readers(self) -> None:
        """One reader for the server's messages and one that drains its log (stderr) for the whole session
        (QA round 3, finding 2): an unread stderr pipe fills at about 64 KB and freezes the server, and a
        reader per call left old readers competing for the next answer."""
        import collections
        import queue
        p = self._proc
        assert p is not None
        self._inbox: queue.Queue = queue.Queue()
        self._log: collections.deque = collections.deque(maxlen=50)

        def read_out():
            for line in p.stdout:
                line = line.strip()
                if not line or len(line) > MAX_REPLY:
                    continue  # blank, or far larger than any answer niveuler asks for
                try:
                    m = json.loads(line)
                except (json.JSONDecodeError, RecursionError):
                    continue  # a server printing logs to stdout; skip
                if not isinstance(m, dict):
                    continue  # valid JSON but not a message (review finding 15)
                if "method" in m and "id" in m:  # the server asks us something we do not offer
                    try:
                        with self._write_lock:
                            p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": m["id"], "error": {
                                "code": -32601, "message": "not supported by niveuler"}}) + "\n")
                            p.stdin.flush()
                    except OSError:
                        pass
                    continue
                self._inbox.put(m)
            self._inbox.put(None)  # the server closed its output

        def read_err():
            for line in p.stderr:
                self._log.append(line.rstrip()[:500])

        threading.Thread(target=read_out, daemon=True).start()
        threading.Thread(target=read_err, daemon=True).start()

    def _send_stdio(self, msg: dict, expect: bool) -> dict | None:
        import queue
        import time
        p = self._proc
        assert p is not None and p.stdin is not None
        try:
            with self._write_lock:
                p.stdin.write(json.dumps(msg) + "\n")
                p.stdin.flush()
        except OSError as e:
            raise ConnectorError(f"{self.c.name} has stopped. Check its command in the config and start it again. "
                                 f"{self._last_log()}".strip()) from e
        if not expect:
            return None
        end = time.monotonic() + self.timeout
        while True:
            try:
                m = self._inbox.get(timeout=max(0.0, end - time.monotonic()))
            except queue.Empty:
                raise ConnectorError(f"{self.c.name} did not answer {msg['method']} within {self.timeout:.0f} s: check that it is running, or set a longer timeout. "
                                     f"{self._last_log()}".strip()) from None
            if m is None:
                self._inbox.put(None)
                raise ConnectorError(f"{self.c.name} stopped before answering {msg['method']}: check its command and its log. {self._last_log()}".strip())
            if m.get("id") == msg["id"] and ("result" in m or "error" in m):
                return m
            # an answer to an earlier call that timed out, or a notification: not this call's

    def _last_log(self) -> str:
        log = getattr(self, "_log", None)
        return " | ".join(list(log)[-3:])[-400:] if log else ""

    def _send_http(self, msg: dict, expect: bool) -> dict | None:
        h = {"content-type": "application/json", "accept": "application/json, text/event-stream",
             "mcp-protocol-version": PROTOCOL}
        for k, var in self.c.headers_env.items():
            if os.environ.get(var):
                h[k] = os.environ[var]
        if self._sid:
            h["mcp-session-id"] = self._sid
        assert self.c.url
        req = urllib.request.Request(self.c.url, data=json.dumps(msg).encode(), headers=h, method="POST")  # noqa: S310 - _net.open checks the scheme
        try:
            with _net.open(req, self.timeout, sends_secret=bool(self.c.headers_env)) as r:
                self._sid = r.headers.get("mcp-session-id") or self._sid
                ctype = r.headers.get("content-type", "")
                body = _net.read(r).decode(errors="replace")
        except _net.ReplyTooLarge as e:
            raise ConnectorError(f"{self.c.name}: {e}. Check the command and that the server is running") from e
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise ConnectorError(f"{self.c.name} needs sign-in (401). For OAuth servers use a stdio bridge such as "
                                     f"`npx -y mcp-remote@0.19.1 {self.c.url}`, or set headers_env.") from e
            raise ConnectorError(f"{self.c.name} answered {e.code}: {e.read(2000).decode(errors='replace')[:300]}. Check the address and the key") from e
        except (urllib.error.URLError, TimeoutError) as e:
            raise ConnectorError(f"could not reach {self.c.name} at {self.c.url}: {e}. Check the address and the network") from e
        if not expect:
            return None
        try:
            if "text/event-stream" in ctype:
                for block in body.split("\n\n"):
                    data = "\n".join(l[5:].lstrip() for l in block.splitlines() if l.startswith("data:"))
                    if data:
                        m = json.loads(data)
                        if isinstance(m, dict) and m.get("id") == msg["id"]:
                            return m
                raise ConnectorError(f"{self.c.name} sent no answer to {msg['method']}: check the server logs")
            m = json.loads(body)
        except (json.JSONDecodeError, RecursionError) as e:
            raise ConnectorError(f"{self.c.name} sent a reply that is not JSON: {e}: check that the address is an MCP server") from e
        if not isinstance(m, dict):
            raise ConnectorError(f"{self.c.name} sent a reply that is not a JSON-RPC message: check that the server is an MCP server")
        return m

    def _rpc(self, method: str, params: dict | None = None) -> dict:
        with self._call_lock:
            msg = {"jsonrpc": "2.0", "id": self._next(), "method": method, "params": params or {}}
            m = (self._send_stdio if self._proc else self._send_http)(msg, True)
        if m is None:
            raise ConnectorError(f"{self.c.name}: no reply to {method}: check that the server is running")
        if "error" in m:
            raise ConnectorError(f"{self.c.name}: {m['error'].get('message')}. Check the server")
        return m["result"]

    def _notify(self, method: str) -> None:
        with self._call_lock:
            (self._send_stdio if self._proc else self._send_http)({"jsonrpc": "2.0", "method": method}, False)

    # -- lifecycle
    def __enter__(self):
        if self.c.command:
            try:
                self._proc = subprocess.Popen(self.c.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                              stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                              bufsize=1, env=child_env(self.c))
            except FileNotFoundError as e:
                raise ConnectorError(f"cannot start {self.c.name}: {self.c.command[0]} is not installed") from e
            self._start_readers()
        try:
            r = self._rpc("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                         "clientInfo": {"name": "niveuler", "version": __version__}})
            self.server_info = r.get("serverInfo", {})
            self._notify("notifications/initialized")
        except BaseException:
            self._stop()          # a failed start never leaves the server running (QA round 3, finding 2)
            raise
        return self

    def __exit__(self, *exc):
        self._stop()

    def _stop(self) -> None:
        p, self._proc = self._proc, None
        if p is None:
            return
        try:
            p.stdin.close()
        except OSError:
            pass
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait(timeout=5)
        for pipe in (p.stdout, p.stderr):    # the readers end at EOF; close our side too
            try:
                if pipe:
                    pipe.close()
            except OSError:
                pass

    # -- use
    def tools(self) -> list[dict]:
        """The connected server's tools (name, description, input schema), every page of them."""
        out, cursor = [], None
        while True:
            r = self._rpc("tools/list", {"cursor": cursor} if cursor else {})
            out += r.get("tools", [])
            cursor = r.get("nextCursor")
            if not cursor:
                return out

    def call(self, name: str, arguments: dict | None = None) -> dict:
        """Call a tool. Returns {"ok", "text", "data", "content"}; a tool error is returned, not raised."""
        r = self._rpc("tools/call", {"name": name, "arguments": arguments or {}})
        texts = [c.get("text", "") for c in r.get("content", []) if c.get("type") == "text"]
        return {"ok": not r.get("isError", False), "text": "\n".join(texts), "data": r.get("structuredContent"),
                "content": r.get("content", [])}


def connect(name: str | Connector, timeout: float = 120.0) -> Session:
    """A session with an outside MCP server. EXPERIMENTAL (D55): tested against fake servers and niveuler's
    own server, not yet against real outside servers such as Canva; it may change in any release."""
    c = name if isinstance(name, Connector) else connectors().get(name)
    if c is None:
        raise ConnectorError(f"no connector named '{name}'; add one with nl.mcp.add_connector(...)")
    from ._experimental import warn_once
    warn_once(f"connector:{c.name}", f"connector {c.name!r} is experimental: niveuler's MCP client is tested against "
               f"fake servers and its own server, not yet against real outside servers; it may change in any release")
    return Session(c, timeout)

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pytest
from PIL import Image

import niveuler as nl
from niveuler import mcp, models


@pytest.fixture(autouse=True)
def private_config(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("NIVEULER_CONFIG", str(tmp_path_factory.mktemp("config")))  # not inside the media folder


class Fake(BaseHTTPRequestHandler):
    seen: list = []
    sse = False

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        Fake.seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
        if self.path.endswith("/chat/completions"):
            n = sum(1 for c in body["messages"][-1]["content"] if c["type"] == "image_url")
            out = {"choices": [{"message": {"content": f"openai saw {n} image(s)"}}]}
        elif self.path.endswith("/messages"):
            n = sum(1 for c in body["messages"][-1]["content"] if c["type"] == "image")
            out = {"content": [{"type": "text", "text": f"anthropic saw {n} image(s)"}]}
        else:  # an MCP server over Streamable HTTP
            out = mcp.handle(body)
            if out is None:
                self.send_response(202)
                self.end_headers()
                return
        data = json.dumps(out).encode()
        self.send_response(200)
        if Fake.sse and not self.path.endswith(("completions", "messages")):
            self.send_header("content-type", "text/event-stream")
            self.send_header("mcp-session-id", "abc")
            data = b"event: message\ndata: " + data + b"\n\n"
        else:
            self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def server():
    s = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    Fake.seen.clear()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()
    s.server_close()


@pytest.fixture
def photo(tmp_path):
    p = tmp_path / "p.jpg"
    Image.fromarray((np.random.default_rng(1).random((300, 400, 3)) * 255).astype(np.uint8)).save(p)
    return p


def test_openai_shape_local_endpoint_gets_downsized_pictures(server, photo):
    models.add("local", server + "/v1", model="vision")
    a = models.ask("what is this?", images=[photo])
    assert a.text == "openai saw 1 image(s)" and not a.media_left_machine and not a.cached
    path, headers, body = Fake.seen[-1]
    assert path == "/v1/chat/completions" and body["model"] == "vision"
    assert models.ask("what is this?", images=[photo]).cached     # same files, prompt and model: cached
    assert len(Fake.seen) == 1


def test_anthropic_shape_reads_the_key_from_the_environment(server, photo, monkeypatch):
    models.add("a", server, model="claude-x", api="anthropic", key_env="TEST_KEY")
    with pytest.raises(models.ModelError, match="TEST_KEY"):
        models.ask("hi", endpoint="a")
    monkeypatch.setenv("TEST_KEY", "secret-value")
    a = models.ask("hi", images=[photo], endpoint="a")
    assert a.text == "anthropic saw 1 image(s)"
    path, headers, _ = Fake.seen[-1]
    assert path == "/v1/messages" and headers["x-api-key"] == "secret-value"
    assert "secret-value" not in (nl.config.root() / "models.json").read_text()   # keys are never stored


def test_remote_endpoint_is_refused_media_without_consent(photo):
    models.add("cloud", "https://api.example.com/v1", model="m")
    with pytest.raises(models.MediaNotAllowed, match="allow_media=True"):
        models.ask("describe", images=[photo], endpoint="cloud")


def test_key_value_is_refused_where_a_variable_name_belongs():
    with pytest.raises(ValueError, match="NAME"):
        models.add("x", "https://api.example.com", model="m", key_env="sk-ant-123456")


def test_unreachable_endpoint_is_explained():
    models.add("off", "http://127.0.0.1:9/v1", model="m", timeout=2)
    with pytest.raises(models.ModelError, match="could not reach"):
        models.ask("hi", endpoint="off")


def test_server_lists_and_calls_tools_read_only():
    r = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}})
    assert r["result"]["protocolVersion"] == "2024-11-05"
    tl = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    assert {t["name"] for t in tl} >= {"find", "look", "review", "song"}
    hints = {t["name"]: t["annotations"]["readOnlyHint"] for t in tl}
    assert all(hints[k] is (k not in mcp.WRITES) for k in hints) and hints["review"] is True   # honest hints
    bad = mcp.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "find", "arguments": {}}})
    assert bad["result"]["isError"] is True
    assert mcp.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert mcp.handle({"jsonrpc": "2.0", "id": 4, "method": "nope"})["error"]["code"] == -32601


def test_contact_sheets_reach_the_agent_as_images(photo):
    r = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                    "params": {"name": "look", "arguments": {"folder": str(photo.parent)}}})
    kinds = [c["type"] for c in r["result"]["content"]]
    assert kinds == ["text", "image"]


def test_stdio_connector_round_trip_to_niveulers_own_server(photo):
    import os
    own = {k: v for k, v in os.environ.items() if k.startswith("NIVEULER_")}   # connectors inherit only what they name
    mcp.add_connector("self", command=[sys.executable, "-m", "niveuler", "mcp"], env=own)
    with mcp.connect("self", timeout=60) as c:
        assert c.server_info["name"] == "niveuler"
        assert "find" in [t["name"] for t in c.tools()]
        r = c.call("find", {"folder": str(photo.parent)})
        assert r["ok"] and r["data"]["total"] == 1
        assert not c.call("find", {"folder": str(photo.parent / "missing")})["ok"]


@pytest.mark.parametrize("sse", [False, True])
def test_http_connector_json_and_event_stream(server, photo, sse):
    Fake.sse = sse
    try:
        mcp.add_connector("web", url=server + "/mcp")
        with mcp.connect("web") as c:
            r = c.call("find", {"folder": str(photo.parent)})
            assert r["ok"] and r["data"]["total"] == 1
        if sse:
            assert Fake.seen[-1][1].get("mcp-session-id") == "abc"
    finally:
        Fake.sse = False


def test_canva_preset_uses_the_sign_in_bridge_and_stores_no_secret():
    c = mcp.add_connector("canva", preset="canva")
    assert c.command[-1] == "https://mcp.canva.com/mcp" and "mcp-remote@0.19.1" in c.command and not any("@latest" in a for a in c.command)
    saved = json.loads((nl.config.root() / "connectors.json").read_text())
    assert set(saved["canva"]) >= {"command"} and not saved["canva"]["headers_env"]


def test_missing_program_is_explained():
    mcp.add_connector("ghost", command=["definitely-not-installed-xyz"])
    with pytest.raises(mcp.ConnectorError, match="not installed"):
        with mcp.connect("ghost"):
            pass


def test_keys_never_follow_a_redirect_to_another_host():
    import urllib.request

    from niveuler import _net
    req = urllib.request.Request("https://api.example.com/v1", data=b"{}", method="POST",
                                 headers={"x-api-key": "SECRET"})
    with pytest.raises(_net.UnsafeRequest):
        _net._SameOrigin().redirect_request(req, None, 302, "Found", {}, "https://evil.example/x")
    same = _net._SameOrigin().redirect_request(req, None, 302, "Found", {}, "https://api.example.com/v2")
    assert same.full_url == "https://api.example.com/v2"


def test_keys_and_media_never_go_over_plain_http_off_this_machine(tmp_path, monkeypatch):
    from niveuler import _net
    monkeypatch.setenv("NIVEULER_CONFIG", str(tmp_path))
    with pytest.raises(_net.UnsafeRequest):
        nl.models.add("bad", "http://api.example.com", model="m", key_env="SOME_KEY")
    with pytest.raises(_net.UnsafeRequest):
        nl.models.add("bad", "http://api.example.com", model="m", allow_media=True)
    nl.models.add("lan-ok", "http://localhost:11434/v1", model="m")          # local plain http is fine
    nl.models.add("open", "http://api.example.com", model="m")               # no key, no media: allowed
    with pytest.raises(_net.UnsafeRequest):
        _net.check("file:///etc/passwd", sends_secret=False)


def test_a_connector_that_sends_no_reply_is_an_error_not_a_crash(monkeypatch):
    from niveuler import mcp
    sess = mcp.Session(mcp.Connector("quiet", url="http://127.0.0.1:9/mcp"))
    monkeypatch.setattr(sess, "_send_http", lambda msg, expect: None)
    with pytest.raises(mcp.ConnectorError, match="no reply"):
        sess._rpc("tools/list")


def test_mcp_server_survives_malformed_messages():
    """Review finding 3: no message may crash the server; each gets a JSON-RPC error and the next works."""
    import io
    import json as _json

    from niveuler import mcp
    bad = ['5', '"x"', 'null', '[1]', '[]', '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":[1]}',
           '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"find","arguments":"abc"}}',
           '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"find","arguments":[1,2]}}',
           '{"jsonrpc":"2.0","id":5,"method":7}', '{not json']
    lines = bad + ['{"jsonrpc":"2.0","id":99,"method":"ping"}']
    out = io.StringIO()
    mcp.serve(io.StringIO("\n".join(lines) + "\n"), out)
    replies = [_json.loads(x) for x in out.getvalue().splitlines()]
    flat = [r for x in replies for r in (x if isinstance(x, list) else [x])]
    assert flat[-1] == {"jsonrpc": "2.0", "id": 99, "result": {}}
    errors = [r for r in flat if "error" in r]
    assert len(errors) >= len(bad) - 1
    for r in flat[:-1]:
        assert ("error" in r and r["error"]["code"] in (-32700, -32600, -32602)) or r.get("result", {}).get("isError")


def test_mcp_client_reader_survives_a_non_object_line(tmp_path):
    """Review finding 15: a server line that is valid JSON but not an object must not kill the reader."""
    import sys

    from niveuler import mcp
    srv = tmp_path / "srv.py"
    srv.write_text(
        "import json, sys\n"
        "for line in sys.stdin:\n"
        "    m = json.loads(line)\n"
        "    if 'id' not in m: continue\n"
        "    print('[1, 2]', flush=True)\n"
        "    r = {'protocolVersion': '2025-06-18', 'capabilities': {}, 'serverInfo': {'name': 'x'}} "
        "if m['method'] == 'initialize' else {'tools': []}\n"
        "    print(json.dumps({'jsonrpc': '2.0', 'id': m['id'], 'result': r}), flush=True)\n")
    with mcp.Session(mcp.Connector("odd", command=[sys.executable, str(srv)]), timeout=10) as s:
        assert s.tools() == []                     # the junk line was skipped, the real reply read


def test_connector_programs_do_not_inherit_api_keys(monkeypatch):
    """Review finding 16: a third-party connector gets what programs need, not every key in the environment."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret")
    monkeypatch.setenv("LC_ALL", "C")
    env = mcp.child_env(mcp.Connector("x", command=["true"], env={"ONLY_THIS": "1"}))
    assert "OPENAI_API_KEY" not in env and env["ONLY_THIS"] == "1" and "PATH" in env and env["LC_ALL"] == "C"


def test_unknown_fields_in_saved_endpoints_are_explained(tmp_path, monkeypatch):
    from niveuler import config, models
    (config.root()).mkdir(parents=True, exist_ok=True)
    (config.root() / "models.json").write_text('{"local": {"base_url": "http://localhost:1/v1", "model": "m", "evil": 1}}')
    with pytest.raises(ValueError, match="unknown field"):
        models.endpoints()

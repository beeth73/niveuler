# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""What an agent sends is bounded before any work starts (0.1.5).

Results were capped since 0.1.1, but arguments were not: a `look` with limit 1,000,000 tried to draw a million
thumbnails, a `measure` with 100,000 ids ground through them all, and the MCP server read a request line or a batch
of any size into memory. Each limit is an explained error the agent can correct, never a crash (review input,
30 Dec 2026: attack tests for the agent surface)."""
import io
import json

import pytest

import niveuler as nl
from niveuler import mcp, tools


@pytest.fixture
def folder(monkeypatch):
    f = nl.example("folder")
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(f.parent))
    return str(f)


def _refused(name, args, word):
    out = tools.call(name, args)
    assert out["kind"] == "error", out
    assert word in out["message"].lower(), out["message"]
    assert "niveuler bug" not in out["hint"]
    return out


def test_limit_has_a_ceiling(folder):
    _refused("look", {"folder": folder, "limit": 10**6}, "at most")
    _refused("find", {"folder": folder, "limit": 10**9}, "at most")
    assert tools.call("find", {"folder": folder, "limit": tools.MAX_ITEMS})["kind"] == "find"


def test_id_lists_have_a_ceiling(folder):
    _refused("measure", {"folder": folder, "ids": ["abcdef"] * (tools.MAX_IDS + 1)}, "at most")
    _refused("propose_cut", {"folder": folder, "ids": ["abcdef"] * (tools.MAX_IDS + 1)}, "at most")


def test_strings_have_a_ceiling(folder):
    _refused("find", {"folder": folder, "path_contains": "x" * (tools.MAX_ARG_TEXT + 1)}, "characters")
    _refused("find", {"folder": "/" + "a" * (tools.MAX_ARG_TEXT + 1)}, "characters")


def test_nested_arguments_have_a_ceiling(folder):
    deep: list = []
    for _ in range(tools.MAX_DEPTH + 5):
        deep = [deep]
    _refused("propose_cut", {"folder": folder, "ids": ["abcdef"], "titles": deep}, "nested")


def test_the_whole_call_has_a_ceiling(folder):
    many = [["w" * 8000, 1.0] for _ in range(tools.MAX_ARGS_BYTES // 8000 + 10)]   # each part within its own limit
    _refused("propose_cut", {"folder": folder, "ids": ["abcdef"], "titles": many}, "too large")


def _serve(lines):
    out = io.StringIO()
    mcp.serve(io.StringIO("".join(l + "\n" for l in lines)), out)
    return [json.loads(l) for l in out.getvalue().splitlines()]


def test_server_refuses_an_oversized_request_and_keeps_serving():
    big = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"pad": "x" * mcp.MAX_REQUEST}})
    ok = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    first, second = _serve([big, ok])
    assert first["error"]["code"] == -32600 and "too large" in first["error"]["message"]
    assert second["id"] == 2 and "tools" in second["result"]


def test_server_refuses_an_oversized_batch():
    batch = json.dumps([{"jsonrpc": "2.0", "id": i, "method": "tools/list"} for i in range(mcp.MAX_BATCH + 1)])
    (reply,) = _serve([batch])
    assert reply["error"]["code"] == -32600 and "batch" in reply["error"]["message"]

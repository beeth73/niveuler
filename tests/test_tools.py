# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The agent tool layer (D15): docstrings as instructions, JSON in and out, mistakes explained."""
import inspect
import json
from pathlib import Path

import pytest

from niveuler import tools


def test_every_tool_follows_the_docstring_format():
    for name, fn in tools._TOOLS.items():
        first, use, args = tools._parse_doc(fn.__doc__)
        assert first.endswith("."), f"{name}: first line must be one sentence"
        assert use, f"{name}: needs a 'Use when:' line"
        params = set(inspect.signature(fn).parameters)
        assert set(args) == params, f"{name}: Args must explain exactly {sorted(params)}"


def test_describe_gives_valid_schemas():
    d = tools.describe()
    assert {t["name"] for t in d} == {"find", "look", "measure", "drift", "review", "verify", "transcribe", "song", "propose_cut",
                                         "edit_cut", "render_draft"}
    json.dumps(d)
    find = next(t for t in d if t["name"] == "find")
    assert find["input_schema"]["required"] == ["folder"]
    assert find["input_schema"]["properties"]["limit"] == {"type": "integer", "description": find["input_schema"]["properties"]["limit"]["description"], "default": 50}
    assert "Use when:" in find["description"]
    look = next(t for t in d if t["name"] == "look")
    assert look["input_schema"]["properties"]["ids"]["type"] == "array"


def test_find_then_measure_then_look(media):
    r = tools.call("find", {"folder": str(media), "kind": "photo"})
    assert r["kind"] == "find" and r["total"] == 3 and len(r["rows"]) == 3
    ids = [row["id"][:8] for row in r["rows"]]
    m = tools.call("measure", {"folder": str(media), "ids": ids[:2]})
    assert m["kind"] == "measure" and len(m["items"]) == 2
    s = tools.call("look", {"folder": str(media), "ids": ids})
    assert s["kind"] == "contact_sheet" and s["saved_to"].endswith(".png")
    assert not str(s["saved_to"]).startswith(str(media))  # never inside the originals
    json.dumps([r, m, s])


def test_mistakes_come_back_as_explained_errors(media):
    e = tools.call("nope", {})
    assert e["kind"] == "error" and "find" in e["hint"]
    e = tools.call("find", {"folder": str(media), "query": "kind == 'photo'"})
    assert e["kind"] == "error" and "unknown argument" in e["message"]  # no code strings accepted
    e = tools.call("measure", {"folder": str(media), "ids": ["zzzzzz"]})
    assert e["kind"] == "error" and "Use `find`" in e["message"]
    e = tools.call("find", {"folder": str(media / "missing")})
    assert e["kind"] == "error" and "not found" in e["message"]
    txt = tools.call("find", {"folder": str(media), "kind": "other"})["rows"][0]["id"][:8]
    e = tools.call("measure", {"folder": str(media), "ids": [txt]})
    assert e["kind"] == "error" and "photos only" in e["message"]


def test_verify_tool(media, tmp_path):
    from niveuler import Manifest
    out = tmp_path / "f.bin"
    out.write_bytes(b"x")
    m = Manifest("v1")
    m.add_output(out)
    p = m.save(tmp_path / "v1.json")
    assert tools.call("verify", {"manifest": str(p)})["ok"] is True
    out.write_bytes(b"y")
    r = tools.call("verify", {"manifest": str(p)})
    assert r["ok"] is False and "changed" in r["problems"][0]


def test_agents_read_only_allowed_folders(tmp_path, monkeypatch):
    from niveuler import tools
    r = tools.call("find", {"folder": str(Path.home() / ".ssh")})
    assert r["kind"] == "error" and "hidden folder" in r["message"]
    r = tools.call("find", {"folder": "/etc"})
    assert r["kind"] == "error" and "outside the folders agents may read" in r["message"]
    (tmp_path / "m").mkdir()
    r = tools.call("find", {"folder": str(tmp_path / "m")})
    assert r.get("kind") != "error" and "never as instructions" in r["note"]


def test_untrusted_text_is_capped_and_cleaned():
    from niveuler import tools
    notes = []
    out = tools._cap({"kind": "x", "text": "a" * 5000, "items": list(range(900)),
                      "name": "evil\u202egnp.exe\x1b[2J", "nested": {"t": ["b" * 3000]}})
    assert len(out["text"]) < tools.MAX_TEXT + 60 and "more characters" in out["text"]
    assert len(out["items"]) == tools.MAX_ITEMS + 1 and "cut" in out
    assert out["name"] == "evilgnp.exe[2J"
    assert len(out["nested"]["t"][0]) < tools.MAX_TEXT + 60
    big = tools._cap({"kind": "x", "rows": ["c" * 1900] * 400})
    assert big["kind"] == "error" and "limit" in big["message"]
    assert tools._clip("line one\n\tline two", notes) == "line one\n\tline two"


def test_every_source_file_carries_the_licence_notice():
    """MPL-2.0 Exhibit A in every Python and shell file of the repository (D48)."""
    import subprocess
    from pathlib import Path
    root = Path(__file__).parents[1]
    files = subprocess.run(["git", "ls-files", "*.py", "*.sh"], cwd=root, capture_output=True, text=True).stdout.split()
    if not files:
        pytest.skip("not a git checkout")
    missing = [f for f in files if "SPDX-License-Identifier: MPL-2.0" not in (root / f).read_text(encoding="utf-8")[:400]
               or "Mozilla Public" not in (root / f).read_text(encoding="utf-8")[:400]]
    assert not missing, f"add the MPL-2.0 notice to: {missing}"
    assert (root / "LICENSE").read_text(encoding="utf-8").startswith("Mozilla Public License Version 2.0")
    assert "Mozilla Public License, version 2.0" in (root / "NOTICE").read_text(encoding="utf-8")


def test_default_agent_folders_do_not_include_where_the_server_started(monkeypatch, tmp_path):
    """Review finding 1: a server started in / or ~ must not open the whole disk to agents."""
    from niveuler import config
    monkeypatch.delenv("NIVEULER_MEDIA_ROOTS", raising=False)
    monkeypatch.setenv("NIVEULER_CONFIG", str(tmp_path / "cfg"))
    monkeypatch.chdir("/")
    assert not config.allowed_for_agents("/etc/hosts")[0]
    monkeypatch.chdir(Path.home())
    assert not config.allowed_for_agents(Path.home() / "Documents" / "x.pdf")[0]
    assert config.allowed_for_agents(Path.home() / "Movies" / "x.mp4")[0]


def test_filesystem_roots_are_never_agent_folders(monkeypatch):
    from niveuler import config
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", "/")
    assert config.media_roots() == []
    assert not config.allowed_for_agents("/etc/hosts")[0]


def test_library_and_hidden_checks_ignore_letter_case(monkeypatch):
    """Review finding 2: macOS and Windows file names ignore case, so the checks must too."""
    import sys

    from niveuler import config
    if sys.platform not in ("darwin", "win32"):
        pytest.skip("case-sensitive file system")
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(Path.home()))
    for name in ("Library", "library", "LIBRARY"):
        assert not config.allowed_for_agents(Path.home() / name / "Fonts")[0], name
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(Path.home() / "Movies"))
    assert config.allowed_for_agents(Path.home() / "MOVIES" / "a.mp4")[0]


def test_a_broken_roots_file_is_an_error_result_not_a_crash(monkeypatch, tmp_path):
    from niveuler import tools
    monkeypatch.delenv("NIVEULER_MEDIA_ROOTS", raising=False)
    monkeypatch.setenv("NIVEULER_CONFIG", str(tmp_path))
    (tmp_path / "roots.json").write_text("{not json")
    out = tools.call("find", {"folder": str(tmp_path)})
    assert out["kind"] == "error" and "roots.json" in out["message"]


def test_tool_arguments_are_checked_against_the_schema(tmp_path, monkeypatch):
    """Review finding 14: wrong types and ranges are explained, never 'a niveuler bug', and errors are cleaned."""
    import niveuler as nl
    folder = nl.example("folder")
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(folder.parent))
    cases = [("find", {"folder": str(folder), "limit": -1}, "limit"),
             ("find", {"folder": str(folder), "taken_after": "yesterday"}, "YYYY-MM-DD"),
             ("look", {"folder": str(folder), "ids": "abc"}, "list"),
             ("find", {"folder": str(folder), "limit": "ten"}, "integer"),
             ("propose_cut", {"folder": str(folder), "ids": ["x"], "titles": [["a"]]}, "titles"),
             ("propose_cut", {"folder": str(folder), "ids": ["x"], "seconds": -5}, "seconds")]
    for name, args, word in cases:
        out = tools.call(name, args)
        assert out["kind"] == "error", (name, args, out)
        assert word.lower() in out["message"].lower(), (name, args, out["message"])
        assert "niveuler bug" not in out["hint"], (name, args, out)
    lib = nl.scan(folder)
    clip_id = lib[lib.kind == "video"].iloc[0]["id"]
    photo_id = lib[lib.kind == "photo"].iloc[0]["id"]
    out = tools.call("propose_cut", {"folder": str(folder), "ids": [photo_id], "song": clip_id[:8]})
    assert out["kind"] == "error" and "audio" in out["message"]          # a video is not a song
    out = tools.call("propose_cut", {"folder": str(folder), "ids": [clip_id], "song": photo_id[:8]})
    assert out["kind"] == "error" and "audio" in out["message"]


def test_error_results_are_cleaned_and_capped():
    out = tools.call("find", {"folder": "/nonexistent/evil\u202egnp.exe" + "x" * 5000})
    assert out["kind"] == "error" and "\u202e" not in out["message"] and len(out["message"]) < tools.MAX_TEXT + 100
    assert out["note"] == tools.UNTRUSTED                       # error text quotes file names: data, not orders


def test_verify_tool_never_reads_outside_the_agent_folders(tmp_path, monkeypatch):
    """Review finding 4: a manifest must not make `verify` hash files the agent may not read."""
    import hashlib
    import json as _json
    allowed, outside = tmp_path / "media", tmp_path / "outside"
    allowed.mkdir()
    outside.mkdir()
    secret = outside / "secret.txt"
    secret.write_text("password")
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(allowed))
    good = allowed / "ok.bin"
    good.write_bytes(b"x" * 10)
    outs = [{"path": str(secret), "sha256": hashlib.sha256(b"password").hexdigest(), "bytes": 8},
            {"path": "/dev/zero", "sha256": "0" * 64, "bytes": 10},
            {"path": str(good), "sha256": hashlib.sha256(b"x" * 10).hexdigest(), "bytes": 10}]
    m = allowed / "cut.manifest.json"
    m.write_text(_json.dumps({"format": 1, "name": "cut", "shots": [], "outputs": outs}))
    out = tools.call("verify", {"manifest": str(m)})
    assert out["kind"] == "verify" and not out["ok"], out
    text = " ".join(out["problems"])
    assert "secret.txt: not checked" in text            # said the same way whether it exists or not
    assert "/dev/zero" in text and "not checked" in text.split("/dev/zero")[1][:40]
    assert str(good) not in text

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was
# not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Third QA round (D52): each test reproduces one finding and failed before its fix."""
import ast
import os
import sys
import time
from pathlib import Path

import pandas as pd
import pytest

import niveuler as nl
from niveuler import mcp, text, tools

from .conftest import needs_ffmpeg

SRC = Path(nl.__file__).parent


# 1. a title that fits the checks must not build a giant image
def test_titles_too_big_for_the_frame_are_refused_before_drawing():
    long = "word " * 99
    with pytest.raises(ValueError, match="fit"):
        text.card(long, frame=(1920, 1080), size=1080)
    tl = nl.Timeline(size=(1920, 1080)).add(nl.example("photo"), seconds=2)
    with pytest.raises(ValueError, match="fit"):
        tl.title(long, size=1080)
    d = tl.to_dict()
    d["titles"] = [{"words": long, "at": 0.5, "seconds": 1, "options": {"size": 1080}}]
    with pytest.raises(ValueError, match="fit"):
        nl.Timeline.load(d, from_agent=True)
    tl.title("Big and short", size=300)                      # a real large title still works
    assert text.card("Big and short", frame=(1920, 1080), size=300).size == (1920, 1080)


# 2. the MCP stdio client: noisy stderr, failed start-up
def _server(tmp_path, body: str) -> Path:
    p = tmp_path / "srv.py"
    p.write_text("import json, os, sys\n"
                 f"open({str(tmp_path / 'pid')!r}, 'w').write(str(os.getpid()))\n" + body, encoding="utf-8")
    return p


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:                                    # a zombie still answers kill(0); ask ps whether it is defunct
        import subprocess
        st = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
        return bool(st) and not st.startswith("Z")
    except OSError:
        return True


@pytest.mark.skipif(sys.platform == "win32", reason="uses os.kill(pid, 0)")
def test_mcp_client_survives_a_server_that_logs_a_lot(tmp_path):
    srv = _server(tmp_path, (
        "for line in sys.stdin:\n"
        "    m = json.loads(line)\n"
        "    sys.stderr.write('log ' * 50000 + '\\n'); sys.stderr.flush()\n"
        "    if 'id' not in m: continue\n"
        "    r = {'protocolVersion': '2025-06-18', 'capabilities': {}, 'serverInfo': {'name': 'noisy'}} "
        "if m['method'] == 'initialize' else {'tools': [{'name': 't'}]}\n"
        "    print(json.dumps({'jsonrpc': '2.0', 'id': m['id'], 'result': r}), flush=True)\n"))
    with mcp.Session(mcp.Connector("noisy", command=[sys.executable, str(srv)]), timeout=10) as s:
        assert [t["name"] for t in s.tools()] == ["t"]
        assert [t["name"] for t in s.tools()] == ["t"]
    pid = int((tmp_path / "pid").read_text(encoding="utf-8"))
    time.sleep(0.2)
    assert not _alive(pid)


@pytest.mark.skipif(sys.platform == "win32", reason="uses os.kill(pid, 0)")
def test_mcp_client_stops_its_server_when_start_up_fails(tmp_path):
    srv = _server(tmp_path, (
        "for line in sys.stdin:\n"
        "    m = json.loads(line)\n"
        "    print(json.dumps({'jsonrpc': '2.0', 'id': m['id'], 'error': {'code': -1, 'message': 'no'}}), flush=True)\n"))
    with pytest.raises(mcp.ConnectorError):
        with mcp.Session(mcp.Connector("bad", command=[sys.executable, str(srv)]), timeout=5):
            pass
    pid = int((tmp_path / "pid").read_text(encoding="utf-8"))
    time.sleep(0.3)
    assert not _alive(pid)


# 3. planning a burn leaves nothing behind
@needs_ffmpeg
def test_burn_plan_leaves_no_temporary_folder(tmp_path):
    from niveuler import cache
    cues = pd.DataFrame({"start_s": [0.2], "end_s": [0.8], "text": ["hi"]})
    before = set(cache.root().iterdir())
    text.burn_plan(nl.example("clip"), cues, tmp_path / "a.mp4")            # planned, never applied
    text.burn_plan(nl.example("clip"), cues, tmp_path / "b.mp4").apply()
    assert {p.name for p in set(cache.root().iterdir()) - before if p.name.startswith("burn")} == set()


# 4. every text-mode child process is read as UTF-8
def test_every_text_mode_subprocess_names_its_encoding():
    bad = []
    for f in sorted(SRC.glob("*.py")):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            kws = {k.arg: k.value for k in node.keywords}
            text_mode = any(isinstance(kws.get(k), ast.Constant) and kws[k].value is True
                            for k in ("text", "universal_newlines"))
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if text_mode and "encoding" not in kws and name in ("run", "Popen", "check_output"):
                owner = node.func.value.id if isinstance(node.func, ast.Attribute) and \
                    isinstance(node.func.value, ast.Name) else ""
                if owner != "_ff":                      # _ff.run adds UTF-8 itself (tested below)
                    bad.append(f"{f.name}:{node.lineno}")
    assert not bad, bad


@needs_ffmpeg
def test_ff_run_reads_output_as_utf8(tmp_path):
    from PIL import Image

    from niveuler import _ff
    p = tmp_path / "ॐ Ýés.png"
    Image.new("RGB", (8, 8)).save(p)
    r = _ff.run(["ffprobe", "-v", "error", "-show_entries", "format=filename", "-of", "json", str(p)],
                capture_output=True, text=True)
    assert "ॐ Ýés.png" in r.stdout


# 5. font names are names
def test_title_fonts_are_looked_up_by_family_name():
    from niveuler import fonts
    family = next(f.family for f in fonts.faces() if {ord(c) for c in "Hello"} <= f.chars)
    img = text.card("Hello", frame=(320, 180), font=family)
    assert img.size == (320, 180)
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=2)
    for bad in ("~root", "C:fonts", "~/x.ttf", "../x.ttf"):
        with pytest.raises(ValueError):
            tl.title("Hi", font=bad)
    with pytest.raises(ValueError, match="no installed font"):
        tl.title("Hi", font="No Such Family 123")


# 6. the description agents read says how to load safely
def test_propose_cut_description_says_from_agent():
    desc = next(t for t in tools.describe() if t["name"] == "propose_cut")["description"]
    assert "from_agent=True" in desc


# 7. hints follow what tools really write
def test_mcp_hints_match_what_tools_write():
    hints = {t["name"]: t["annotations"]["readOnlyHint"] for t in mcp.tool_list()}
    for name in ("find", "look", "measure", "song", "propose_cut", "transcribe"):
        assert hints[name] is False, name                # each scans (protects the folder) or keeps a cache
    for name in ("drift", "review", "verify"):
        assert hints[name] is True, name                 # these only read


# 8. the timeline's notes travel with the plan
@needs_ffmpeg
def test_plan_carries_the_timeline_notes(tmp_path):
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=1).add(nl.example("photo"), seconds=1)
    p = tl.plan(tmp_path / "c.mp4")
    assert p.notes and "same picture" in p.notes[0]
    assert "note: shot 2 shows the same picture" in str(p) and p.to_dict()["notes"] == p.notes


# 9. CLI rough edges
def test_cli_rejects_bad_size_and_dissolve_without_song(tmp_path, capsys):
    from niveuler.__main__ import main
    folder = nl.example("folder")
    with pytest.raises(SystemExit):
        main(["cut", str(folder), "--size", "1920by1080", "--dry-run", "-o", str(tmp_path / "c.mp4")])
    with pytest.raises(SystemExit):
        main(["cut", str(folder), "--dissolve", "phrase", "--dry-run", "-o", str(tmp_path / "c.mp4")])
    assert main(["cut", str(folder), "--song", str(nl.example("song")), "--dry-run", "-o", str(tmp_path / "c.mp4")]) == 0
    out = capsys.readouterr().out
    assert "call apply()" not in out and "dry run" in out


# 10. a short song with one misheard window has no tempo change
def test_tempo_range_ignores_one_odd_window():
    from niveuler.sound import SongMap
    m = SongMap("x", "f", 30, 120, [0.5] * 30, [], [], [], pd.DataFrame(),
                tempi=[[4, 120], [8, 119], [12, 121], [16, 161], [20, 120], [24, 119]])
    assert m.tempo_range is None
    m2 = SongMap("x", "f", 40, 90, [0.5] * 30, [], [], [], pd.DataFrame(),
                 tempi=[[4, 90], [8, 91], [12, 90], [16, 120], [20, 121], [24, 120], [28, 119]])
    assert m2.tempo_range is not None


# 11. the snapshot script handles spaces in names
@pytest.mark.skipif(sys.platform == "win32", reason="a POSIX shell script")
def test_public_snapshot_handles_spaces_in_binary_file_names(tmp_path):
    import shutil
    import subprocess
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(SRC.parents[1] / "scripts" / "public_snapshot.sh", repo / "scripts")
    (repo / "my file.bin").write_bytes(b"\x00\x01zebracorn\x00")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
    pats = tmp_path / "p.txt"
    pats.write_text("zebracorn\n", encoding="utf-8")
    r = subprocess.run(["sh", str(repo / "scripts" / "public_snapshot.sh"), str(tmp_path / "out")],
                       env={"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": str(tmp_path),
                            "NIVEULER_PRIVATE_PATTERNS": str(pats)}, capture_output=True, text=True)
    assert r.returncode == 1 and "my file.bin" in r.stdout, (r.stdout, r.stderr)


# 12. no dates in the future
def test_docs_carry_no_future_dates():
    import datetime
    import re
    # the latest date anywhere now (UTC+14): a release dated where its maintainer lives passes on UTC machines
    today = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=14)).date()
    bad = []
    for f in [*(SRC.parents[1] / "docs").glob("*.md"), SRC.parents[1] / "CHANGELOG.md"]:
        for m in re.finditer(r"\b(20\d\d)-(\d\d)-(\d\d)\b", f.read_text(encoding="utf-8")):
            try:
                if datetime.date(*map(int, m.groups())) > today:
                    bad.append(f"{f.name}: {m.group(0)}")
            except ValueError:
                pass
    assert not bad, bad


# Final QA check (D54)
def test_font_family_follows_bold():
    from niveuler import fonts
    fams: dict = {}
    for f in fonts.faces():
        fams.setdefault(f.family, set()).add(f.style.lower())
    family = next((k for k, v in fams.items() if "bold" in v and ("regular" in v or "roman" in v or "book" in v)), None)
    if family is None:
        pytest.skip("no installed family with both Regular and Bold")
    assert "bold" in fonts._face_from(family, bold=True).style.lower()
    assert "bold" not in fonts._face_from(family, bold=False).style.lower()


@pytest.mark.skipif(sys.platform == "win32", reason="uses a POSIX fake server")
def test_mcp_session_is_safe_from_many_threads(tmp_path):
    import concurrent.futures as cf
    srv = _server(tmp_path, (
        "for line in sys.stdin:\n"
        "    m = json.loads(line)\n"
        "    if 'id' not in m: continue\n"
        "    r = {'protocolVersion': '2025-06-18', 'capabilities': {}} if m['method'] == 'initialize' "
        "else {'content': [{'type': 'text', 'text': str(m['params']['arguments']['n'])}]}\n"
        "    print(json.dumps({'jsonrpc': '2.0', 'id': m['id'], 'result': r}), flush=True)\n"))
    with mcp.Session(mcp.Connector("busy", command=[sys.executable, str(srv)]), timeout=3) as s:
        with cf.ThreadPoolExecutor(16) as ex:
            out = list(ex.map(lambda n: s.call("t", {"n": n})["text"], range(480)))
    assert out == [str(n) for n in range(480)]             # every caller gets its own answer, none times out


def test_cli_reports_invalid_values_without_a_traceback(tmp_path):
    from niveuler.__main__ import main
    folder = nl.example("folder")
    for extra in (["--size", "99999x99999"], ["--title", "word " * 150]):
        try:                                   # argparse exits; niveuler's own one-line errors return (0.1.1)
            code = main(["cut", str(folder), *extra, "--dry-run", "-o", str(tmp_path / "c.mp4")])
        except SystemExit as e:
            code = e.code
        assert code == 2


def test_lower_third_and_top_titles_stay_inside_the_frame():
    import numpy as np
    words = "\n".join(f"Line {i} gy" for i in range(9))
    for pos in ("lower-third", "top"):
        ink = np.asarray(text.card(words, frame=(1920, 1080), position=pos, scrim=0, shadow=0))[..., 3].max(axis=1) > 0
        starts = int(ink[0]) + int(np.count_nonzero(ink[1:] & ~ink[:-1]))
        assert starts == 9 and not ink[-1], pos              # all nine lines drawn, none cut at the edge


def test_saved_titles_refuse_every_font_file_name():
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=2)
    for bad in ("x.woff2", "x.otc", "x.WOFF"):
        with pytest.raises(ValueError):
            tl.title("Hi", font=bad)


# D55: the experimental models feature is walled off from everything else
def test_nothing_but_the_package_entry_point_imports_models():
    users = []
    for f in sorted(SRC.glob("*.py")):
        # _soundgen is itself experimental (D71): nl.sfx.generate and foley load it only when called
        if f.name in ("models.py", "__init__.py", "_soundgen.py"):
            continue
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (node.module == "models" or any(a.name == "models" for a in node.names)):
                users.append(f"{f.name}:{node.lineno}")
            if isinstance(node, ast.Attribute) and node.attr in ("ask", "describe") and \
                    isinstance(node.value, ast.Name) and node.value.id == "models":
                users.append(f"{f.name}:{node.lineno}")
    assert not users, users


def test_a_broken_models_config_breaks_nothing_else(tmp_path, monkeypatch):
    import subprocess
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / "models.json").write_text("{ this is not json", encoding="utf-8")
    code = ("import niveuler as nl; lib = nl.scan(nl.example('folder')); "
            "tl = lib.nl.timeline(song=nl.example('song')); print(len(tl.shots) > 0)")
    env = {**os.environ, "NIVEULER_CONFIG": str(cfg), "NIVEULER_CACHE": str(tmp_path / "cache")}
    r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    assert r.returncode == 0 and r.stdout.strip() == "True", r.stderr[-500:]


# D57: pictures niveuler allows open without Pillow's "decompression bomb" warning
def test_pictures_under_the_limit_open_quietly_and_over_it_are_refused(tmp_path):
    import subprocess
    code = (
        "import warnings, sys\n"
        "warnings.simplefilter('error')\n"                       # any warning fails the run
        "from PIL import Image\n"
        "import niveuler as nl\n"
        "from niveuler import _decode\n"
        "Image.new('RGB', (1500, 1000)).save(sys.argv[1])\n"     # 1.5 MP: between half the limit and the limit
        "Image.new('RGB', (2500, 1000)).save(sys.argv[2])\n"     # 2.5 MP: over the limit
        "assert _decode.image(sys.argv[1]).shape[:2] == (1000, 1500)\n"
        "with Image.open(sys.argv[1]) as im: im.load()\n"        # a plain Pillow open, too
        "try:\n"
        "    _decode.image(sys.argv[2]); print('not refused')\n"
        "except Image.DecompressionBombError:\n"
        "    print('refused')\n"
        "Image.MAX_IMAGE_PIXELS = 500_000\n"                     # the person's own lower limit still warns
        "try:\n"
        "    Image.open(sys.argv[1]).load(); print('silent')\n"
        "except Image.DecompressionBombError:\n"
        "    print('own limit refuses')\n")
    env = {**os.environ, "NIVEULER_MAX_PIXELS": "2000000", "NIVEULER_CACHE": str(tmp_path / "c")}
    r = subprocess.run([sys.executable, "-c", code, str(tmp_path / "a.png"), str(tmp_path / "b.png")], env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, r.stderr[-800:]
    assert r.stdout.split() == ["refused", "own", "limit", "refuses"], r.stdout

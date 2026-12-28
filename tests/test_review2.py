# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was
# not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Second QA round (D50): each test reproduces one finding and failed before its fix."""
import ast
import json
import subprocess
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import niveuler as nl
from niveuler import audio, sound, text, tools
from niveuler.plan import PlanRefused

from .conftest import needs_ffmpeg

SRC = Path(nl.__file__).parent
SR = audio.SR


# 1. protection by identity, not spelling
def _case_blind(tmp_path) -> bool:
    (tmp_path / "CaseProbe").mkdir()
    return (tmp_path / "caseprobe").exists()


def test_protection_ignores_letter_case_and_unicode_form(tmp_path):
    from niveuler import cache, plan
    if not _case_blind(tmp_path):
        pytest.skip("this file system tells letter cases apart")
    trip = tmp_path / "Trip"
    trip.mkdir()
    plan.protect(trip)
    other = tmp_path / "TRIP" / "cut.json"
    assert cache.inside(other, trip)
    with pytest.raises(PlanRefused):
        nl.Timeline(size=(320, 180)).save(other)
    nfc = tmp_path / unicodedata.normalize("NFC", "Café")
    nfc.mkdir()
    plan.protect(nfc)
    nfd = tmp_path / unicodedata.normalize("NFD", "Café") / "x.json"
    with pytest.raises(PlanRefused):
        nl.Timeline(size=(320, 180)).save(nfd)
    assert list(trip.iterdir()) == [] and list(nfc.iterdir()) == []


# 3. a % anywhere in the path
@needs_ffmpeg
def test_percent_in_a_folder_name_is_not_a_frame_pattern(tmp_path):
    from niveuler import _ff
    real, decoy = tmp_path / "trip%d", tmp_path / "trip1"
    real.mkdir()
    decoy.mkdir()
    from PIL import Image
    for folder, w in ((real, 32), (decoy, 64)):
        Image.new("RGB", (w, 16), "red").save(folder / "c.jpg")
    r = _ff.run(["ffprobe", "-v", "error", "-show_entries", "stream=width", "-of", "csv=p=0", str(real / "c.jpg")],
                capture_output=True, text=True)
    assert r.stdout.strip() == "32"
    assert _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(real / "c.jpg"), str(real / "b.jpg")],
                   capture_output=True).returncode == 0
    assert (real / "b.jpg").exists() and not (decoy / "b.jpg").exists()


# 4. text files are UTF-8 whatever the system's encoding
def test_every_text_read_and_write_names_its_encoding():
    bad = []
    for f in sorted(SRC.glob("*.py")):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            kws = {k.arg for k in node.keywords}
            if name in ("read_text", "write_text") and "encoding" not in kws:
                bad.append(f"{f.name}:{node.lineno} {name}")
            if name == "open" and isinstance(node.func, ast.Name) and "encoding" not in kws:
                mode = node.args[1].value if len(node.args) > 1 and isinstance(node.args[1], ast.Constant) else \
                    next((k.value.value for k in node.keywords if k.arg == "mode" and isinstance(k.value, ast.Constant)), "r")
                if "b" not in mode:
                    bad.append(f"{f.name}:{node.lineno} open")
    assert not bad, bad


# 5. title option values, and how much JSON may ask for
def test_title_option_values_are_bounded():
    good = nl.Timeline(size=(640, 360)).add(nl.example("photo"), seconds=2).to_dict()
    for opts in ({"size": 2500}, {"position": "middle"}, {"margin": 0.7}, {"shadow": 5}, {"scrim": -1},
                 {"bold": "yes"}, {"color": 7}):
        d = dict(good, titles=[{"words": "Hi", "at": 0.5, "seconds": 1, "options": opts}])
        with pytest.raises(ValueError):
            nl.Timeline.load(d)
    ok = dict(good, titles=[{"words": "Hi", "at": 0.5, "seconds": 1,
                             "options": {"size": 60, "position": "top", "margin": 0.1, "bold": True}}])
    nl.Timeline.load(ok)
    many = dict(good, shots=good["shots"] * 2001)
    with pytest.raises(ValueError, match="shots"):
        nl.Timeline.load(many)


# 6. tempo that wanders still has a beat
def _track(bpm, secs=40.0, swing=0.6, jitter=0.01, drift=0.0, seed=1):
    """Kick and snare on alternate beats, swung hats, a slow pad and hiss: the QA round 2 reviewer's synthetic
    band, whose tempo may wander by `drift` (a fraction) over a 20 s cycle."""
    rng = np.random.default_rng(seed)
    sr = SR

    def env(n, k):
        t = np.arange(n) / sr
        return t, np.exp(-t * k)
    def kick():
        t, e = env(int(0.25 * sr), 12)
        return np.sin(2 * np.pi * (50 + 80 * np.exp(-t * 30)) * t) * e
    def snare():
        _, e = env(int(0.2 * sr), 25)
        return rng.normal(0, 1, len(e)) * e * 0.6
    def hat():
        _, e = env(int(0.05 * sr), 90)
        return rng.normal(0, 1, len(e)) * e * 0.25
    y = np.zeros(int(secs * sr))

    def place(x, t, g=1.0):
        i = max(0, int(t * sr))
        k = min(len(y), i + len(x))
        if i < len(y):
            y[i:k] += g * x[:k - i]
    spb = 60 / bpm
    t, b = 0.0, 0
    while t < secs:
        place(kick() if b % 2 == 0 else snare(), t + rng.normal(0, jitter))
        place(hat(), t + rng.normal(0, jitter))
        place(hat(), t + swing * spb + rng.normal(0, jitter), 0.7)
        t += spb * (1 + drift * np.sin(2 * np.pi * t / 20))
        b += 1
    tt = np.arange(len(y)) / sr
    y += 0.15 * np.sin(2 * np.pi * 220 * tt) * (0.6 + 0.4 * np.sin(2 * np.pi * tt / 7))
    y += rng.normal(0, 0.01, len(y))
    y = (0.5 * y / np.abs(y).max()).astype(np.float32)
    return np.stack([y, y], 1)


@pytest.mark.parametrize("drift", [0.08, 0.10])
def test_drifting_tempo_still_gets_beats(tmp_path, drift):
    p = tmp_path / "drift.wav"
    audio.write_plan(_track(90, drift=drift), p).apply()
    m = sound.analyze(p)
    assert m.bpm > 0 and len(m.beats) > 20, (m.bpm, len(m.beats))


def test_two_tempos_are_noted(tmp_path):
    p = tmp_path / "two.wav"
    audio.write_plan(np.concatenate([_track(90, secs=20, jitter=0.008), _track(120, secs=20, jitter=0.008)]), p).apply()
    m = sound.analyze(p)
    assert len(m.beats) > 20
    assert "tempo changes" in str(m)


# 7. burning many cues stays a short command
@needs_ffmpeg
def test_burning_many_subtitles_keeps_the_command_short(tmp_path):
    cues = pd.DataFrame({"start_s": np.arange(300) * 0.02, "end_s": np.arange(300) * 0.02 + 0.015,
                         "text": [f"line {i}" for i in range(300)]})
    p = text.burn_plan(nl.example("clip"), cues, tmp_path / "out.mp4")
    cmd = " ".join(p.command or p.steps[0].command or [])
    assert len(cmd) < 8000, len(cmd)
    assert p.problems() == []


@needs_ffmpeg
def test_burned_subtitles_show_at_the_right_times(tmp_path):
    """Counts the subtitle's own colour (magenta, absent from the example clip), so encoder noise cannot pass."""
    cues = pd.DataFrame({"start_s": [0.5], "end_s": [1.0], "text": ["HELLO HELLO"]})
    out = tmp_path / "b.mp4"
    text.burn_plan(nl.example("clip"), cues, out, color="#ff00ff").apply()

    def magenta(t):
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(out), "-frames:v", "1", "-f", "rawvideo",
                            "-pix_fmt", "rgb24", "-"], capture_output=True, check=True)
        px = np.frombuffer(r.stdout, np.uint8).reshape(-1, 3).astype(int)
        return int(((px[:, 0] > 180) & (px[:, 1] < 90) & (px[:, 2] > 180)).sum())
    assert magenta(0.75) > 200 and magenta(0.25) < 20 and magenta(1.4) < 20, (magenta(0.25), magenta(0.75), magenta(1.4))


# 8. subtitles as people really write them
def test_read_subtitles_handles_short_times_tags_and_old_encodings(tmp_path):
    v = tmp_path / "a.vtt"
    v.write_text("WEBVTT\n\n00:01.000 --> 00:02.500\n<v Asha><i>Hi</i> &amp; bye\n\n"
                 "01:02:03.000 --> 01:02:04.000\nlater\n", encoding="utf-8")
    t = text.read_subtitles(v)
    assert list(t.text) == ["Hi & bye", "later"] and t.start_s.iloc[0] == 1.0 and t.start_s.iloc[1] == 3723.0
    s = tmp_path / "b.srt"
    s.write_bytes("1\r\n00:00:01,000 --> 00:00:02,000\r\nCaf\xe9\r\n".encode("cp1252"))
    assert list(text.read_subtitles(s).text) == ["Café"]


# 9. the schema says what titles look like
def test_propose_cut_schema_describes_title_pairs():
    s = next(t for t in tools.describe() if t["name"] == "propose_cut")["input_schema"]["properties"]
    items = s["titles"]["items"]
    assert items["type"] == "array" and items["prefixItems"][0]["type"] == "string"
    assert items["prefixItems"][1]["type"] == "number" and s["ids"]["items"]["type"] == "string"
    assert s["snap"]["enum"] == ["beat", "bar", "phrase"]


# 10. arguments outside the allowed values
def test_empty_ids_and_unknown_choices_are_refused(tmp_path, monkeypatch):
    import shutil
    shutil.copy(nl.example("photo"), tmp_path / "p.jpg")
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(tmp_path))
    pid = tools.call("find", {"folder": str(tmp_path)})["rows"][0]["id"]
    for name, args in (("measure", {"ids": []}), ("propose_cut", {"ids": []}),
                       ("propose_cut", {"ids": [pid], "snap": "beats"}),
                       ("propose_cut", {"ids": [pid], "dissolve": "fade"}),
                       ("transcribe", {"id": pid, "language": "../../x"})):
        out = tools.call(name, {"folder": str(tmp_path), **args})
        assert out["kind"] == "error" and "bug" not in out["message"], (name, args, out)


# 11. overlapping titles keep their times in OTIO
def test_otio_keeps_overlapping_titles_on_time(tmp_path):
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=6)
    tl.title("one", at=1.0, seconds=2.5).title("two", at=2.0, seconds=2.0)
    doc = json.loads(tl.to_otio(tmp_path / "c.otio").read_text(encoding="utf-8"))
    F = tl.fps
    starts = {}
    for tr in doc["tracks"]["children"]:
        t = 0
        for it in tr["children"]:
            d = it["source_range"]["duration"]["value"]
            if it["name"].startswith("title: "):
                starts[it["name"]] = t / F
            t += d
    assert starts == {"title: one": pytest.approx(1.0, abs=1 / F), "title: two": pytest.approx(2.0, abs=1 / F)}


# 12. copies() with a missing size
def test_copies_handles_missing_sizes():
    from niveuler.accessor import MediaAccessor
    assert MediaAccessor._px(pd.NA, 10) == 0 and MediaAccessor._px(float("nan"), 10) == 0 and MediaAccessor._px(4, 5) == 20


# 13. subtitles follow the write rules
def test_write_subtitles_follows_the_write_rules(tmp_path):
    out = tmp_path / "talk.srt"
    out.write_text("hand edited", encoding="utf-8")
    segs = pd.DataFrame({"start_s": [0.0], "end_s": [1.0], "text": ["hi"]})
    with pytest.raises(PlanRefused):
        text.write_subtitles(segs, out)
    assert out.read_text(encoding="utf-8") == "hand edited"
    text.write_subtitles(segs, out, overwrite=True)
    text.write_subtitles(segs, tmp_path / "new.srt")
    with pytest.raises(PlanRefused):
        text.write_subtitles(segs, tmp_path / "new.srt")       # cannot tell it from a hand-edited one
    text.write_subtitles(segs, tmp_path / "new.srt", overwrite=True)


# 14. packaging
def test_package_metadata_is_complete():
    tomllib = pytest.importorskip("tomllib")          # Python 3.11 and later; CI checks it on 3.13
    meta = tomllib.loads((SRC.parents[1] / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    for key in ("urls", "classifiers", "authors", "keywords"):
        assert meta.get(key), key
    assert (SRC / "py.typed").exists()
    readme = (SRC.parents[1] / "README.md").read_text(encoding="utf-8")
    assert "](LICENSE)" not in readme and "](NOTICE)" not in readme and "](docs/" not in readme


# 16. leftovers: one shared temporary name, and --otio before the render
def test_no_shared_part_names_remain():
    hits = [f"{f.name}:{i}" for f in SRC.glob("*.py")
            for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
            if '".part"' in line and not any(ok in line for ok in ("mkstemp", "mkdtemp", "new_temp("))]  # unique names only
    assert not hits, hits


# 17. config lock: a stale lock is cleared, a live one waited for
def test_config_lock_clears_stale_and_waits_for_live(tmp_path):
    import os
    import time

    from niveuler import config
    f = tmp_path / "x.json"
    lock = tmp_path / "x.json.lock"
    lock.write_text("", encoding="utf-8")
    old = time.time() - 120
    os.utime(lock, (old, old))
    with config.locked(f):
        assert lock.exists()
    assert not lock.exists()
    lock.write_text("", encoding="utf-8")
    t0 = time.monotonic()
    with config.locked(f, timeout=0.3):
        pass
    assert time.monotonic() - t0 >= 0.3 and lock.exists()      # gave up waiting, left the live lock alone
    lock.unlink()


def test_random_hits_still_have_no_beat(tmp_path):
    rng = np.random.default_rng(3)
    x = np.zeros(SR * 40, np.float32)
    for t in rng.uniform(0, 39.5, 120):
        i = int(t * SR)
        x[i:i + 3000] += rng.standard_normal(3000).astype(np.float32) * 0.3
    p = tmp_path / "hits.wav"
    audio.write_plan(np.stack([x, x], 1), p).apply()
    assert sound.analyze(p).beats == []


@pytest.mark.skipif(sys.platform == "win32", reason="a POSIX shell script")
@pytest.mark.parametrize("where", ["text", "binary", "name"])
def test_public_snapshot_catches_words_with_a_windows_pattern_file(tmp_path, where):
    """QA round 2, finding 2: a CRLF word list passed everything; binary files and names were never checked."""
    import shutil
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(SRC.parents[1] / "scripts" / "public_snapshot.sh", repo / "scripts")
    word = "zebracorn"
    if where == "text":
        (repo / "a.md").write_text(f"made by {word}\n", encoding="utf-8")
    elif where == "binary":
        (repo / "b.bin").write_bytes(b"\x00\x01\xff" + word.encode() + b"\x00")
    else:
        (repo / f"{word}.txt").write_text("hello\n", encoding="utf-8")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
    pats = tmp_path / "pats.txt"
    pats.write_bytes(f"nothing-here\r\n{word.upper()}\r\n\r\n".encode())
    r = subprocess.run(["sh", str(repo / "scripts" / "public_snapshot.sh"), str(tmp_path / "out")],
                       env={"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": str(tmp_path),
                            "NIVEULER_PRIVATE_PATTERNS": str(pats)}, capture_output=True, text=True)
    assert r.returncode == 1, (r.stdout, r.stderr)
    assert not (tmp_path / "out" / ".git").exists()

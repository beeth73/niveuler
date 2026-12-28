# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""0.1.1 regressions: the first thing a new user runs must come out clean."""
import niveuler as nl

from .conftest import needs_ffmpeg


@needs_ffmpeg
def test_first_example_lands_on_the_loudness_target(tmp_path):
    # the README's first cut: before 0.1.1 the example song's peaks sat 24 dB above its loudness, so the
    # render ended 5.5 dB short of -14 LUFS and the review's first line was a problem
    lib = nl.scan(nl.example("folder"))
    tl = lib.nl.timeline(song=nl.example("song"), seconds=2)
    p = tl.plan(tmp_path / "cut.mp4")
    p.apply()
    r = nl.critique.review(tmp_path / "cut.mp4")
    assert abs(r.loudness["integrated_lufs"] + 14) <= 1, r
    assert not [n for n in tl.notes if "below the target" in n], tl.notes


def test_doctor_names_why_shaping_is_missing(monkeypatch):
    # conda-forge's Pillow has no text layout at all; telling its users to install FriBiDi would mislead them
    from PIL import _imagingft

    from niveuler import integrations
    monkeypatch.setattr(_imagingft, "HAVE_RAQM", False, raising=False)
    assert "built without text layout" in integrations._shaping_note()
    monkeypatch.setattr(_imagingft, "HAVE_RAQM", True, raising=False)
    assert "FriBiDi not found" in integrations._shaping_note()


def _junk(rng, depth=0):
    weird = ["", "\x00", "\u202e", "../../x", "~", "/", "a" * 3000, "{", "nan", "🙂", "-1", "/dev/zero"]
    nums = [0, -1, 2**63, 1e308, float("inf"), float("nan"), True, None]
    r = rng.random()
    if depth > 2 or r < 0.4:
        return rng.choice(nums + weird)
    if r < 0.7:
        return [_junk(rng, depth + 1) for _ in range(rng.randint(0, 3))]
    return {rng.choice(weird + ["source", "start", "seconds", "words", "options"]): _junk(rng, depth + 1)
            for _ in range(rng.randint(0, 3))}


def test_fuzzed_timelines_are_refused_with_value_error():
    # a seeded fuzz pass (0.1.1): malformed timeline JSON must be refused with ValueError, never crash with
    # TypeError (it found notes, title options and missing shot fields)
    import random

    from niveuler.timeline import Timeline
    rng = random.Random(11)  # noqa: S311 - seeded on purpose: a fuzz test must be repeatable
    base = {"size": [640, 360], "fps": 25.0, "notes": [],
            "shots": [{"source": "a.mp4", "start": 0.0, "seconds": 2.0}],
            "titles": [{"words": "Hello", "at": 0.5, "seconds": 2.0, "options": {}}]}
    cases = [{**base, "notes": 3}, {**base, "titles": [{**base["titles"][0], "options": 1.5}]}, {**base, "shots": [{}]}]
    for _ in range(400):
        d = {**base, "shots": [dict(s) for s in base["shots"]], "titles": [dict(t) for t in base["titles"]]}
        where = rng.choice([d, d["shots"][0], d["titles"][0]])
        where[rng.choice(list(where) + ["x"])] = _junk(rng)
        cases.append(d)
    for d in cases:
        try:
            Timeline.load(d)
        except ValueError:
            pass


def test_fuzzed_mcp_messages_always_get_an_answer():
    import json
    import random

    from niveuler import mcp
    rng = random.Random(12)  # noqa: S311 - seeded on purpose: a fuzz test must be repeatable
    for i in range(300):
        msg = rng.choice([_junk(rng), {"jsonrpc": "2.0", "id": i, "method": rng.choice(["tools/call", "initialize", _junk(rng)]),
                                       "params": {"name": rng.choice(["find", "look", "review", _junk(rng)]), "arguments": _junk(rng)}}])
        out = mcp.handle(msg)
        json.dumps(out, allow_nan=False)
        assert out is None or "result" in out or out["error"]["code"] != -32603, out


@needs_ffmpeg
def test_song_start_past_the_end_is_refused_at_once(tmp_path):
    # newcomer test 1: review and plan said all was well, then apply() crashed
    import pytest

    from niveuler import tools
    lib = nl.scan(nl.example("folder"))
    with pytest.raises(ValueError, match="only 16.0 s long"):
        lib.nl.timeline(song=nl.example("song"), song_start=31, seconds=2)
    tl = lib.nl.timeline(song=nl.example("song"), seconds=2)
    d = tl.to_dict()
    d["song"]["start"] = 40
    with pytest.raises(ValueError, match="only 16.0 s long"):
        nl.Timeline.load(d)
    folder = str(nl.example("folder"))
    nl.config.set_media_roots([folder])
    rows = tools.call("find", {"folder": folder})["rows"]
    ids = [r["id"] for r in rows if r["kind"] != "audio"]
    song_id = next(r["id"] for r in rows if r["kind"] == "audio")
    r = tools.call("propose_cut", {"folder": folder, "ids": ids, "song": song_id, "song_start": 40})
    assert r["kind"] == "error" and "only 16.0 s long" in str(r), r


def test_no_speech_means_no_subtitles(tmp_path, monkeypatch):
    # newcomer test 2: Whisper wrote "(c) transcript" and a stranger's name over a steady tone, and it was burned in
    import numpy as np
    import pandas as pd
    import pytest

    from niveuler import audio, quick, speech
    from niveuler.plan import PlanRefused
    sr = 16000
    t = np.arange(sr * 4) / sr
    tone = (0.05 * np.sin(2 * np.pi * 330 * t)).astype(np.float32)
    assert speech._has_speech(tone, sr) == (False, "a steady sound with no syllables")
    assert speech._has_speech(tone * 1e-4, sr)[0] is False
    syll = (np.random.default_rng(1).standard_normal(len(t)) * (0.5 + 0.5 * np.sin(2 * np.pi * 4.5 * t)).clip(0) ** 2
            * 0.1).astype(np.float32)
    assert speech._has_speech(syll, sr)[0]
    wav = tmp_path / "a.wav"
    audio.write_plan(np.stack([np.concatenate([tone, syll])] * 2, 1), wav, sr=sr).apply()
    segs = pd.DataFrame([(0.0, 3.9, " held note"), (4.1, 7.9, " we drove up"), (4.2, 7.0, " Subtitles by the community")],
                        columns=["start_s", "end_s", "text"])
    kept, notes = speech._check_segments(segs, wav)
    assert list(kept.text) == [" we drove up"], kept
    assert "steady sound" in notes[0] and "caption credit" in notes[1]
    assert speech.HALLUCINATIONS.search(" \u00a9 transcript A. N. Other")

    empty = speech.Transcript(str(wav), "x", "en", "m", False, segs.iloc[0:0], notes=notes)
    monkeypatch.setattr(speech, "transcribe", lambda *a, **k: empty)
    plan = quick.subtitle(wav, tmp_path / "out.mp4", burn=True)
    assert any("no speech found" in p for p in plan.problems()) and plan.notes == notes
    with pytest.raises(PlanRefused):
        plan.apply()
    assert not (tmp_path / "out.mp4").exists() and not (tmp_path / "out.srt").exists()


@needs_ffmpeg
def test_cli_mistakes_get_one_line_not_a_traceback(tmp_path, capsys, monkeypatch):
    # newcomer test 3 and 14: ordinary mistakes printed Python tracebacks, in Python's words
    import pytest

    from niveuler.__main__ import main
    monkeypatch.chdir(tmp_path)
    folder = nl.example("folder")
    song = str(folder / "song.wav")

    def run(*args):
        try:
            code = main(list(args))
        except SystemExit as e:        # argparse errors
            code = e.code
        out = capsys.readouterr()
        return code, out.out + out.err

    assert run("--version") == (0, f"niveuler {nl.__version__}\n")
    code, text = run("bogus")
    assert code == 2 and "unknown command 'bogus'" in text
    for args, words in [(("cut", str(tmp_path / "nope"), "-o", "a.mp4"), "is not a folder"),
                        (("cut", song, "-o", "a.mp4"), "it is a file"),
                        (("cut", str(folder), "--song", "nope.mp3", "-o", "a.mp4"), "no such file"),
                        (("cut", str(folder), "--song", song, "--from", "31", "-o", "a.mp4"), "only 16.0 s long"),
                        (("cut", str(folder), "--pick", "0", "-o", "a.mp4"), "--pick must be 1 or more"),
                        (("cut", str(folder), "-o", "b.txt"), "a cut is written to .mp4")]:
        code, text = run(*args)
        assert code == 2 and words in text and "Traceback" not in text, (args, text)
    assert not list(tmp_path.glob(".*part*")), "a refused render left a temporary file"
    assert run("cut", str(folder), "-o", "ok.mp4")[0] == 0
    assert (tmp_path / "ok.mp4").stat().st_mode & 0o044, "outputs must not be readable by their owner alone"
    code, text = run("cut", str(folder), "-o", "ok.mp4")
    assert code == 1 and "pass --overwrite" in text and "overwrite=True" not in text
    code, text = run("protected", "--release", str(tmp_path / "never"))
    assert code == 1 and "is not protected" in text
    with pytest.raises(SystemExit):
        main(["cut", "--help"])
    assert "write nothing" in capsys.readouterr().out


@needs_ffmpeg
def test_agents_can_make_a_reel_and_follow_the_hints(tmp_path):
    # newcomer test 4 and 5: proposals were fixed at 1920x1080, hints named options the tool lacks, a dissolve
    # that found nothing said nothing, verify needed a manifest nothing made, and every error carried the note
    from niveuler import tools
    folder = str(nl.example("folder"))
    nl.config.set_media_roots([folder])
    rows = tools.call("find", {"folder": folder})["rows"]
    ids = [r["id"] for r in rows if r["kind"] != "audio"]
    song = next(r["id"] for r in rows if r["kind"] == "audio")
    r = tools.call("propose_cut", {"folder": folder, "ids": ids, "song": song, "preset": "instagram",
                                   "dissolve": "phrase", "titles": [["Hello", 0.5, 1]]})
    assert r.get("kind") != "error", r
    assert r["timeline"]["size"] == [1080, 1920] and r["timeline"]["fps"] == 30.0
    assert r["timeline"]["titles"][0]["shot"] == 1
    assert "instagram" in r["render_with"]
    assert any("no dissolves" in n for n in r["notes"]), r["notes"]
    text = str(r["review"])
    assert "fit='cover'" not in text and "title(..., shot=n)" not in text
    from niveuler.theme import get
    assert get().frame == (1920, 1080), "a proposal must not change the house style"
    assert "manifest" in next(t for t in tools.describe() if t["name"] == "verify")["description"].split("Args")[0]
    assert "note" not in tools.call("nosuch", {}) and "note" in tools.call("find", {"folder": folder})

    tl = nl.Timeline.load(r["timeline"], from_agent=True)
    film = tmp_path / "reel.mp4"
    with nl.theme("instagram"):
        tl.plan(film).apply()
    m = tl.manifest(film)
    m.save(tmp_path / "reel.json")
    assert len(m.shots) == len(ids) + 1 and m.outputs[0].bytes == film.stat().st_size
    assert nl.Manifest.load(tmp_path / "reel.json").verify() == []
    with open(film, "ab") as f:
        f.write(b"x")
    assert nl.Manifest.load(tmp_path / "reel.json").verify() != []


@needs_ffmpeg
def test_automatic_choices_say_why(tmp_path, monkeypatch):
    # newcomer test 7 and 8: pick and best changed the cut without a word, the render plan dropped build notes,
    # and an .mp4 silently became a large ProRes .mov
    monkeypatch.chdir(tmp_path)
    lib = nl.scan(nl.example("folder"))
    tl = lib.nl.timeline(song=nl.example("song"), seconds=2, pick=2)
    assert any(n.startswith("pick=2 kept the 2 best-scoring of 3") for n in tl.notes), tl.notes
    tl.dissolve(on="phrase")
    plan = tl.plan(tmp_path / "cut.mp4")
    assert any("pick=2" in n for n in plan.notes) and any("no dissolves" in n for n in plan.notes), plan.notes
    tl.plan(tmp_path / "cut.mp4")
    assert sum("pick=2" in n for n in tl.notes) == 1, "notes must not pile up over repeated plans"
    assert any("only 3 photos and clips" in n for n in lib.nl.timeline(seconds=2, pick=12).notes)
    t = nl.title(nl.example("clip"), "Hello")
    assert any("ProRes .mov" in n for n in t.notes), t.notes
    assert not any("ProRes" in n for n in nl.title(nl.example("clip"), "Hello", tmp_path / "t.mp4").notes)


@needs_ffmpeg
def test_newcomer_retest_findings(tmp_path):
    # the newcomer's second run: a song that runs out passed every check, fitted titles moved without a note,
    # dissolve("phrase") gave a TypeError, and the agent schema refused the three-item titles the hints suggest
    import pytest

    from niveuler import mcp
    lib = nl.scan(nl.example("folder"))
    tl = lib.nl.timeline(song=nl.example("song"), song_start=15.9, seconds=2)
    assert "song ends" in set(tl.review().issues.kind)
    assert any("the song ends 0.1 s into" in n for n in tl.plan(tmp_path / "x.mp4").notes)
    assert "song ends" not in set(lib.nl.timeline(song=nl.example("song"), seconds=2).review().issues.kind)
    with pytest.raises(ValueError, match="pass on='phrase'"):
        tl.dissolve("phrase")
    tl.title("Hi", shot=1)                                       # no timing given: it fills its shot, and says so
    assert any("fills its shot" in n and "asked" not in n for n in tl._fitted_titles()[1])
    tl.titles.clear()
    tl.title("Hi", at=0.5, seconds=3, shot=1)          # timing given: kept, inside the 2 s shot (0.1.2; was ignored)
    kept, notes = tl._fitted_titles()
    assert round(float(kept[0].at), 2) == 0.5 and kept[0].at + kept[0].seconds <= tl.shots[0].seconds
    assert any("kept inside it" in n for n in notes)
    schema = next(t for t in mcp.tool_list() if t["name"] == "propose_cut")["inputSchema"]["properties"]
    assert schema["titles"]["items"]["maxItems"] == 3 and schema["preset"]["description"].endswith("1920x1080.")
    cut = [(t["name"], k) for t in mcp.tool_list() for k, v in t["inputSchema"]["properties"].items()
           if not v.get("description", "").rstrip().endswith((".", ")", '"'))]
    assert not cut, f"argument descriptions cut off: {cut}"

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Trust (0.1.4): notes accepted with a reason, frame-accurate nudges, disclosure, dynamics kept."""
from pathlib import Path

import pytest

import niveuler as nl
from niveuler.notes import Note

from .conftest import needs_ffmpeg


def _cut():
    return nl.Timeline(size=(320, 180), fps=25).add(nl.example("photo"), seconds=2).add(nl.example("photo"), seconds=2)


def test_accepting_a_note_by_kind_words_or_note_keeps_the_reason():
    tl = _cut()
    tl.notes += [Note("the logo is near the edge", "layer.safe"), Note("the flare clips", "layer.clips"),
                 "a plain note", Note("an edit was dropped", "edit.dropped")]
    tl.accept("layer.safe", "the logo sits in the corner on purpose")
    assert "the logo is near the edge" not in tl.notes
    assert tl.silenced == [{"kind": "layer.safe", "words": "the logo is near the edge",
                            "why": "the logo sits in the corner on purpose"}]
    tl.accept("a plain note", "known")
    tl.accept(tl.notes[0], "it is meant to glow")            # a note itself, by its words
    assert list(tl.notes) == ["an edit was dropped"]
    tl.notes.append(Note("the flare clips", "layer.clips"))   # written again later: still held back
    assert len(tl.silenced) == 3
    tl.notes = list(tl.notes) + [Note("another logo", "layer.safe")]    # a new render's notes: held back afresh
    assert list(tl.notes) == ["an edit was dropped"] and [s["words"] for s in tl.silenced] == ["another logo"]
    tl.accept("edit.", "I know")                              # a whole family
    assert not tl.notes
    back = nl.Timeline.load(tl.to_dict())
    assert back.accepted == tl.accepted
    assert tl.manifest().accepted == tl.accepted
    for bad in ("", "   ", "x" * 501, 5):
        with pytest.raises(ValueError):
            tl.accept("layer.safe", bad)
    d = tl.to_dict()
    d["accepted"] = [{"match": "a", "by": "regex", "why": "x"}]
    with pytest.raises(ValueError):
        nl.Timeline.load(d)


def test_accepting_a_review_issue(tmp_path, monkeypatch):
    import pandas as pd

    from niveuler import critique
    issues = pd.DataFrame([(0.5, 1.0, "look", "black", "1.0 s of black"), (2.0, 3.0, "problem", "freeze", "a freeze")],
                          columns=critique.COLS)
    monkeypatch.setattr(critique, "review", lambda path, **kw: critique.Review(str(path), 4.0, [2.0], {}, issues.copy()))
    tl = _cut()
    tl.accept("review.black", "the black is the film")
    r = tl.check(tmp_path / "cut.mp4")
    assert list(r.issues.kind) == ["freeze"] and r.accepted[0]["why"] == "the black is the film"
    assert "accepted black" in str(r) and r.to_dict()["accepted"]
    tl.accept("review.", "all known")
    assert tl.check(tmp_path / "cut.mp4").issues.empty


def _bw(tmp_path, n, frames_each, fps):
    from PIL import Image
    Image.new("RGB", (64, 36), (0, 0, 0)).save(tmp_path / "k.png")
    Image.new("RGB", (64, 36), (255, 255, 255)).save(tmp_path / "w.png")
    tl = nl.Timeline(size=(64, 36), fps=fps)
    for i in range(n):
        tl.add(tmp_path / ("k.png" if i % 2 == 0 else "w.png"), seconds=frames_each / fps)
    return tl


def test_nudge_moves_a_cut_by_frames_or_koma_and_keeps_the_length(tmp_path):
    tl = _bw(tmp_path, 4, 25, 25)
    assert tl.cut_frames() == [25, 50, 75]
    tl.nudge(2, frames=-3)
    assert tl.cut_frames() == [25, 47, 75] and tl.duration == pytest.approx(4.0)
    tl.nudge(2, koma="0+12")                               # half a second on a 24 sheet: 12.5 frames at 25
    assert tl.cut_frames() == [25, 59, 75] or tl.cut_frames() == [25, 60, 75]
    assert nl.notes.of(tl.notes, "edit.koma_rounded")
    tl.nudge(1, koma=-6, sheet=25)
    assert tl.cut_frames()[0] == 19
    assert [e.kind for e in tl.edits][-3:] == ["edit.nudge"] * 3
    for bad in (dict(), dict(frames=1, koma=1), dict(frames=1.5), dict(koma="1+30"), dict(koma="soon"),
                dict(frames=-60)):
        with pytest.raises(ValueError):
            tl.nudge(2, **bad)
    with pytest.raises(ValueError, match="no cut"):
        tl.nudge(4, frames=1)


def test_many_nudges_at_23976_never_drift_a_frame(tmp_path):
    tl = _bw(tmp_path, 30, 7, 24000 / 1001)
    for k in range(1, 30, 2):
        tl.nudge(k, frames=1)
        tl.nudge(k, frames=-1)
        tl.nudge(k, frames=2)
    want = [7 * k + (2 if k % 2 else 0) for k in range(1, 30)]
    assert tl.cut_frames() == want


@pytest.mark.slow
def test_the_render_cuts_on_exactly_those_frames(tmp_path):
    import subprocess

    import numpy as np
    tl = _bw(tmp_path, 6, 5, 24000 / 1001)
    tl.nudge(2, frames=2).nudge(4, frames=-1)
    out = tmp_path / "bw.mov"
    tl.plan(out).apply()
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                       capture_output=True, check=True)
    lum = np.frombuffer(r.stdout, np.uint8).reshape(-1, 36, 64).mean((1, 2)) > 128
    changes = [i for i in range(1, len(lum)) if lum[i] != lum[i - 1]]
    assert changes == tl.cut_frames()


def test_disclose_ends_the_film_with_what_was_made(tmp_path):
    import numpy as np
    from PIL import Image

    from niveuler import audio, sfx
    wav = tmp_path / "rain.wav"
    audio.write_plan((0.1 * np.random.default_rng(1).standard_normal(48000)).astype(np.float32)[:, None], wav).apply()
    Image.new("RGBA", (32, 32), (255, 0, 0, 255)).save(tmp_path / "dot.png")
    tl = _cut()
    tl.sound(wav, 1.0, align="start")
    tl.cues[0].credit = sfx.GENERATED + "rain on a tin roof (a sound model)"
    tl.layer(tmp_path / "dot.png", 0.0, 1.0, scale=0.1, name="dot")
    n = len(tl.shots)
    tl.disclose("the narration is a synthesised voice")
    words = len("\n".join(["Made, not filmed", *tl.disclosure["lines"]]).split())
    assert len(tl.shots) == n + 1 and tl.shots[-1].id == "disclosure"
    assert tl.shots[-1].seconds == max(4.0, round(words / 2.5 + 1.5, 1))   # long enough to read (Gene, 0.1.4)
    lines = tl.disclosure["lines"]
    assert "rain on a tin roof" in lines[0] and "dot" in lines[1] and lines[2].startswith("the narration")
    tl.disclose("the narration is a synthesised voice", seconds=3)        # replaced, never stacked
    assert len(tl.shots) == n + 1 and tl.shots[-1].seconds == 3
    assert any("take about" in str(x) for x in tl.notes)                       # too short to read: said so
    assert "made, not filmed" in tl.manifest().notes
    back = nl.Timeline.load(tl.to_dict())
    assert back.disclosure == tl.disclosure
    assert tl._not_filmed(tl.disclosure["extra"]) == tl.disclosure["lines"]
    tl.layer(tmp_path / "dot.png", 0.0, 1.0, scale=0.1)                    # changed since: the render says so
    assert tl._not_filmed(tl.disclosure["extra"]) != tl.disclosure["lines"]
    with pytest.raises(ValueError):
        tl.disclose("x" * 121)
    plain = _cut().disclose()
    assert plain.disclosure is None and nl.notes.of(plain.notes, "disclose.none")


def _dynamic(seconds=20.0):
    """A soft passage and a loud one: 20 dB apart, as a quiet film with one big moment."""
    import numpy as np

    from niveuler import audio
    sr = audio.SR
    t = np.arange(int(seconds * sr)) / sr
    x = 0.008 * np.sin(2 * np.pi * 220 * t)                         # the soft passages
    loud = (t > seconds * 0.6) & (t < seconds * 0.8)
    x[loud] = 0.04 * np.sin(2 * np.pi * 220 * t[loud])
    hits = loud & (((t * 4) % 1) < 0.006)                            # sharp attacks, as a tabla's or a piano's
    x[hits] = 0.9 * np.sign(np.sin(2 * np.pi * 3000 * t[hits]))
    return x.astype(np.float32)[:, None]


def test_dynamics_are_kept_for_a_wide_film_and_pushed_when_asked():
    from niveuler import audio, sound
    x = _dynamic()
    lra = audio.loudness(x)["range_lu"]
    assert lra >= 15, lra

    def render(**theme):
        with nl.theme(**theme):
            m = sound.Mix(20.0, layout="mono")
            m.place(x, 0.0, track="music")
            return m.render()
    kept = render()
    n = nl.notes.of(kept.notes, "mix.dynamics")
    assert n and n[0].data["attacks_db"] > 0 and "soft passages" in n[0]
    assert kept.loudness["integrated_lufs"] < -16
    pushed = render(dynamics="platform")
    assert not nl.notes.of(pushed.notes, "mix.dynamics") and nl.notes.of(pushed.notes, "mix.limited")
    assert not nl.notes.of(kept.notes, "mix.limited", "mix.quiet")          # kept: no attack limited, no nagging
    assert pushed.loudness["integrated_lufs"] > kept.loudness["integrated_lufs"]
    with pytest.raises(ValueError, match="dynamics"):
        nl.set_theme(dynamics="loud")


def test_the_critic_reads_kept_dynamics_as_a_choice(tmp_path, monkeypatch):
    import pandas as pd

    from niveuler import critique
    issues = pd.DataFrame([(0.0, 4.0, "problem", "loudness", "-19.6 LUFS, target -14 ± 1")], columns=critique.COLS)
    monkeypatch.setattr(critique, "review", lambda path, **kw: critique.Review(str(path), 4.0, [2.0], {}, issues.copy()))
    tl = _cut()
    assert not tl.check(tmp_path / "c.mp4").ok
    tl.notes.append(Note("kept the dynamics (its loudness range is 26 LU): ...", "mix.dynamics"))
    r = tl.check(tmp_path / "c.mp4")
    assert r.ok and "on purpose" in r.issues.detail[0]

def _diag_keep(name, *files):                                  # diagnostic branch only: keep mismatched films for CI
    import os
    import shutil
    import time
    d = os.environ.get("DIAG_KEEP")
    if d:
        out = Path(d) / f"{name}-{os.getpid()}-{time.time_ns()}"
        out.mkdir(parents=True, exist_ok=True)
        for f in files:
            shutil.copy2(f, out / Path(f).name)
        import json

        from niveuler import _ff
        (out / "log.json").write_text(json.dumps(getattr(_ff, "_DIAG", []), indent=1))


@pytest.mark.slow
def test_the_same_cut_renders_byte_for_byte_and_same_says_so(tmp_path):
    import subprocess

    from PIL import Image
    Image.new("RGBA", (40, 40), (255, 0, 0, 200)).save(tmp_path / "dot.png")

    def make(name):
        tl = nl.Timeline(size=(320, 180), fps=25).song(nl.example("song")).add(nl.example("photo"), seconds=2)
        tl.add(nl.example("clip"), seconds=2).dissolve([1]).title("Same", at=0.5, seconds=1.5)
        tl.layer(tmp_path / "dot.png", 1, 2, x=([0, 2], [0.2, 0.8]), blend="screen")
        tl.plan(tmp_path / name).apply()
        return tmp_path / name
    a, b = make("a.mp4"), make("b.mp4")
    r = nl.critique.same(a, b)
    if not r.identical:                                          # diagnostic branch only: say what differs
        _diag_keep("trust", a, b)
        def md5s(p, s):
            q = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-map", f"0:{s}", "-f", "framemd5", "-"],
                               capture_output=True, text=True)
            return [x for x in q.stdout.splitlines() if x and not x.startswith("#")]
        for s in ("v", "a"):
            x, y = md5s(a, s), md5s(b, s)
            diff = [(i, p, q) for i, (p, q) in enumerate(zip(x, y)) if p != q]
            print(f"DIAG stream {s}: {len(x)} vs {len(y)} packets, {len(diff)} differ; first: {diff[:2]}; last: {diff[-1:]}")
        for f in (a, b):
            q = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,nb_frames,duration"
                                ":format=duration,size", "-of", "compact", str(f)], capture_output=True, text=True)
            print(f"DIAG {f.name}: {q.stdout.strip()}")
        print("DIAG", str(r))
    assert r.identical and r.ok and "byte for byte" in str(r)
    c = tmp_path / "c.mp4"                                   # another encode of the same film: same, within tolerance
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(a), "-c:v", "libx264", "-crf", "12", "-c:a", "aac",
                    "-b:a", "256k", str(c)], check=True)
    r2 = nl.critique.same(a, c)
    assert not r2.identical and r2.ok, str(r2)
    d = tmp_path / "d.mp4"                                   # a different picture: not the same
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(a), "-vf", "negate", "-c:a", "copy", str(d)], check=True)
    r3 = nl.critique.same(a, d)
    assert not r3.ok and r3.to_dict()["worst_psnr_db"] < 40


def test_nothing_changes_unasked_and_the_manifest_lists_every_change(tmp_path):
    tl = nl.Timeline(size=(320, 180), fps=25).add(nl.example("photo"), seconds=2).add(nl.example("clip"), seconds=2)
    assert tl.altered() == [] and tl.manifest().altered == []           # a plain cut changes nothing filmed
    tl.grade("warm film").letterbox("2.39").effects("dialogue", "voice clarity")
    with nl.theme(still_motion="push", fit="smart"):
        got = tl.altered()
    assert any("warm film" in a for a in got) and any("2.39" in a for a in got)
    assert any("push-in" in a for a in got) and any("fit=smart" in a for a in got)
    assert any("voice clarity" in a for a in got)
    m = tl.manifest()
    m.save(tmp_path / "m.json")
    assert nl.Manifest.load(tmp_path / "m.json").altered == m.altered == tl.altered()


def test_accepted_notes_are_kept_through_a_plan(tmp_path):
    # audit, 0.1.4: the plan rebuilt the notes twice, and the second rebuild lost what tl.accept had held back
    tl = _cut()
    tl.layer(nl.example("portrait"), 0.0, 1.0, name="a logo")
    tl.accept("disclose.", "the film is a test card")
    tl.plan(tmp_path / "t.mp4")
    assert any(s["kind"].startswith("disclose") for s in tl.silenced)
    assert not any(nl.notes.kind_of(n).startswith("disclose") for n in tl.notes)


@pytest.mark.parametrize("rule", [{"match": "disclose.", "by": "kind"}, {"match": "disclose.missing", "by": "kind"},
                                  {"match": "Made, not filmed", "by": "words"}, {"match": "no disclosure card", "by": "words"}])
def test_an_agent_cannot_silence_the_disclosure_notes(rule):
    d = _cut().to_dict()
    d["accepted"] = [{**rule, "why": "fine"}]
    with pytest.raises(ValueError, match="agent cannot accept"):
        nl.Timeline.load(d, from_agent=True)
    assert nl.Timeline.load(d).accepted                     # the person's own saved cut keeps it


def test_an_agent_can_reload_a_cut_with_an_end_card(tmp_path, monkeypatch):
    # audit, 0.1.4: the card lives in niveuler's cache, a hidden folder, so edit_cut refused any cut with one
    tl = _cut().disclose("photos restored from prints")
    monkeypatch.setattr(nl.config, "media_roots", lambda: [Path(tl.shots[0].source).parent])
    back = nl.Timeline.load(tl.to_dict(), from_agent=True)
    assert back.shots[-1].id == "disclosure"


@pytest.mark.parametrize("said", ["review.song ends", "review.song_ends"])
def test_a_review_issue_with_a_space_in_its_kind_can_be_accepted(said):
    # found making the Indo-Gothic film: an end card held in silence after the music is meant, and accepting
    # "review.song ends" did nothing (a kind with a space was read as a note's exact words)
    tl = nl.Timeline(size=(320, 180), fps=25).song(nl.example("song")).add(nl.example("photo"), seconds=30)
    assert "song ends" in set(tl.review().issues.kind)
    tl.accept(said, "the last shot holds in silence, on purpose")
    r = tl.review()
    assert "song ends" not in set(r.issues.kind)
    assert r.accepted and r.accepted[0]["kind"] == "review.song_ends"


@needs_ffmpeg
def test_two_encodes_of_the_same_sound_are_the_same(tmp_path):
    # found in review: with no picture there is no PSNR, and `same` could never pass two sound files
    import subprocess
    src = nl.example("song", seconds=8)
    a, b = tmp_path / "a.m4a", tmp_path / "b.mka"          # one encode, and the same sound in another file: not
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-c:a", "aac", "-b:a", "256k", str(a)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(a), "-c", "copy", str(b)], check=True)   # byte equal
    # (two bitrates put AAC's true peaks 0.6 dB apart on Linux: a test of the encoder, not of `same`)
    r = nl.critique.same(a, b)
    assert not r.identical and r.ok, str(r)

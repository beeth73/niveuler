# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Trust (0.1.4): notes accepted with a reason, frame-accurate nudges, disclosure, dynamics kept."""
import pytest

import niveuler as nl
from niveuler.notes import Note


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
    monkeypatch.setattr(critique, "review", lambda path: critique.Review(str(path), 4.0, [2.0], {}, issues.copy()))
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

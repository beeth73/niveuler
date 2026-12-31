# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Holds, breath, rhythm, page turns and the intensity curve: the minimum viable #11 (0.1.5).

A declared hold (ma) is a choice the critic leaves alone; `until="spent"` holds a clip until its movement and sound
die down; `reveal` shortens what comes before a reveal and holds it; `rhythm` sets shot lengths beside the song's
energy; `intensity` follows a drawn curve with the shots it has and says where the footage cannot reach it."""
import subprocess

import pandas as pd
import pytest

import niveuler as nl

from .conftest import needs_ffmpeg


def _photos(n=4, seconds=2.0):
    tl = nl.Timeline(size=(320, 180), fps=24)
    for _ in range(n):
        tl.add(nl.example("photo"), seconds=seconds)
    return tl


def test_a_hold_in_koma_sets_the_length_and_is_kept(tmp_path):
    tl = _photos(2)
    tl.hold(2, koma=48)
    assert tl.shots[1].seconds == pytest.approx(2.0)          # 48 frames at 24 fps
    assert tl.shots[1].hold
    tl.save(tmp_path / "t.json")
    back = nl.Timeline.load(tmp_path / "t.json")
    assert back.shots[1].hold == tl.shots[1].hold and back.shots[1].seconds == pytest.approx(2.0)


def test_a_hold_needs_one_length():
    tl = _photos(1)
    with pytest.raises(ValueError, match="one of"):
        tl.hold(1)
    with pytest.raises(ValueError, match="no shot"):
        tl.hold(5, seconds=3)


def test_the_critic_leaves_a_declared_hold_alone():
    from niveuler import _review
    from niveuler.critique import COLS
    tl = _photos(3)
    tl.hold(2, seconds=12, why="the room empties")
    a = 2.0
    issues = pd.DataFrame([(a + 0.5, a + 11.0, "problem", "freeze", "picture frozen for over 10 s"),
                           (0.0, 20.0, "problem", "loudness", "-20 LUFS, target -14")], columns=COLS)
    kept, held = _review._held(tl, issues)
    assert list(kept.kind) == ["loudness"]
    assert held and held[0]["why"] == "the room empties"


def test_long_takes_are_not_flagged_as_too_long():
    tl = nl.Timeline(size=(320, 180), fps=24).add(nl.example("photo"), seconds=90)
    assert not len(tl.review().issues)


@needs_ffmpeg
def test_until_spent_ends_where_movement_and_sound_die_down(tmp_path):
    clip = tmp_path / "busy_then_still.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y",
                    "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=25:duration=2",
                    "-f", "lavfi", "-i", "color=gray:size=160x90:rate=25:duration=4",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=4",
                    "-filter_complex", "[0:v][2:a][1:v][3:a]concat=n=2:v=1:a=1[v][a]",
                    "-map", "[v]", "-map", "[a]", "-c:v", "libx264" if _has_x264() else "mpeg4", "-c:a", "aac",
                    str(clip)], check=True)
    tl = nl.Timeline(size=(160, 90), fps=25).add(str(clip), seconds=1.0)
    tl.hold(1, until="spent")
    assert 1.8 <= tl.shots[0].seconds <= 3.0, tl.shots[0].seconds
    assert "spent" in tl.shots[0].hold


def _has_x264():
    from niveuler import _ff
    return "libx264" in _ff.encoders()


def test_reveal_shortens_what_comes_before_and_holds_the_reveal():
    tl = _photos(5)
    before = tl.duration
    tl.reveal(5)
    assert all(s.seconds < 2.0 for s in tl.shots[2:4])        # the run-up quickens
    assert tl.shots[0].seconds == pytest.approx(2.0)          # earlier shots untouched
    assert tl.shots[4].seconds > 2.0 and tl.shots[4].hold      # the reveal holds
    assert tl.duration == pytest.approx(before)               # the film keeps its length


def test_rhythm_sets_shot_lengths_beside_the_songs_energy():
    tl = _photos(4).song(nl.example("song"))
    r = tl.rhythm()
    assert list(r.columns[:4]) == ["shot", "start_s", "seconds", "energy"]
    assert len(r) == 4 and r.energy.between(0, 1).all()


def test_intensity_quickens_the_cut_where_the_curve_rises():
    tl = _photos(6, seconds=3.0)
    tl.intensity([[0, tl.duration], [0.0, 1.0]])
    lengths = [s.seconds for s in tl.shots]
    assert lengths[0] > lengths[-1]
    assert lengths == sorted(lengths, reverse=True)


def test_intensity_says_where_the_footage_cannot_reach():
    tl = nl.Timeline(size=(320, 180), fps=24).add(nl.example("clip"), seconds=1.0)
    tl.intensity([[0, 10], [0.0, 0.0]], calm=100.0)           # calm: wants a far longer hold than the clip runs
    assert any("cannot" in str(n) for n in tl.notes)

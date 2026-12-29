# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Faults found by the 0.1.4 code review of the timeline, editing and exchange: each test failed before its fix."""
from fractions import Fraction

import pytest

import niveuler as nl

from .conftest import needs_ffmpeg
from .test_ending014 import IV, I, V, _cut, _song


def _photos(*seconds, fps=25):
    tl = nl.Timeline(size=(160, 90), fps=fps)
    for s in seconds:
        tl.add(nl.example("photo"), seconds=s)
    return tl


def test_a_nudged_cut_lands_on_a_frame_after_cuts_between_frames():
    # the left shot was taken to start on a whole frame; after a snap it seldom does, and the cut fell between
    tl = _photos(1.03, 2.01, 2.0)
    tl.nudge(2, frames=1)
    at = Fraction(tl.shots[0].seconds + tl.shots[1].seconds).limit_denominator(10 ** 6) * 25
    assert abs(at - round(at)) < Fraction(1, 1000) and round(at) == 77
    assert tl.duration == pytest.approx(5.04)


@needs_ffmpeg
def test_end_with_no_cadence_near_keeps_the_ending_it_had(tmp_path):
    p = _song(tmp_path / "c.wav", [I, IV, V, I] * 6)
    tl = _cut(n=2, seconds=3.0).song(p)
    tl.end(reach=0.5)
    assert tl.ending is not None
    had, n = dict(tl.ending), len(tl.shots)
    tl.shots[-2].seconds += 1.0                                  # 7.0 s: no cadence within half a second
    tl.end(reach=0.5)
    assert tl.ending == had and len(tl.shots) == n and tl.shots[-1].id == "ending"


def test_accepted_notes_are_still_held_back_after_saving_and_loading(tmp_path):
    tl = _photos(2, 2)
    tl._note(nl.notes.Note("the logo reaches outside the action-safe area", "layer.safe"))
    tl.accept("layer.safe", "the logo is meant to sit at the edge")
    assert tl.silenced and not [n for n in tl.notes if getattr(n, "kind", "") == "layer.safe"]
    back = nl.Timeline.load(tl.save(tmp_path / "cut.json"))
    assert [s["words"] for s in back.silenced] == [s["words"] for s in tl.silenced]
    assert back.silenced[0]["why"] == "the logo is meant to sit at the edge"
    assert not [n for n in back.notes if getattr(n, "kind", "") == "layer.safe"]


@needs_ffmpeg
def test_snapping_again_leaves_the_ending_and_the_card_alone(tmp_path):
    p = _song(tmp_path / "c.wav", [I, IV, V, I] * 6)
    tl = _cut(n=4, seconds=3.3).song(p)
    tl.end(reach=2.0)
    tl.disclose("Music made for this test")
    before = [(s.id, round(s.seconds, 3)) for s in tl.shots[-3:]]
    tl.snap("beat")
    assert [(s.id, round(s.seconds, 3)) for s in tl.shots[-3:]] == before


def test_a_shot_added_after_the_card_goes_before_it():
    tl = _photos(2, 2)
    tl.disclose("Music made for this test")
    tl.add(nl.example("photo"), seconds=3)
    tl.insert(nl.example("photo"), seconds=4)
    assert [s.id for s in tl.shots].count("disclosure") == 1 and tl.shots[-1].id == "disclosure"
    assert [round(s.seconds) for s in tl.shots[:-1]] == [2, 2, 3, 4]
    tl.disclose("Music made for this test")                      # again: still one card
    assert [s.id for s in tl.shots].count("disclosure") == 1 and tl.shots[-1].id == "disclosure"


def test_taking_the_end_card_out_is_noticed(tmp_path):
    from PIL import Image
    Image.new("RGBA", (40, 40), (255, 0, 0, 200)).save(tmp_path / "dot.png")
    tl = _photos(2, 2)
    tl.layer(tmp_path / "dot.png", 0.5, 1.0)                       # something made, so there is a card to keep
    tl.disclose()
    tl.remove(len(tl.shots))
    plan = tl.plan(tmp_path / "out.mp4")
    assert any(getattr(n, "kind", "") == "disclose.missing" for n in plan.notes), plan.notes


@needs_ffmpeg
def test_a_pushed_still_moves_a_little_every_frame_never_in_steps(tmp_path):
    # found making the Indo-Gothic film: the push grew in whole 2-pixel steps, a judder on an engraving
    import subprocess

    import numpy as np
    from PIL import Image
    rng = np.random.default_rng(3)
    Image.fromarray((rng.random((360, 640, 3)) * 255).astype(np.uint8)).save(tmp_path / "fine.png")   # fine detail
    nl.set_theme("youtube", still_motion="push")
    try:
        out = tmp_path / "push.mp4"
        nl.Timeline(size=(320, 180), fps=25).add(tmp_path / "fine.png", seconds=2).plan(out).apply()
    finally:
        nl.set_theme("youtube")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-vf", "format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(-1, 180, 320).astype(float)[5:-5]
    d = np.array([np.abs(a[i + 1] - a[i]).mean() for i in range(len(a) - 1)])
    assert d.min() > 0.3 * d.mean() and d.max() < 2.5 * d.mean(), np.round(d, 2)

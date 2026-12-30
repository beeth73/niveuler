# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Sound that leads, the minimum viable #13 (0.1.5): J cuts proposed and applied, chosen silence (or room tone)
over a span or a few frames before an impact, and a note when one song covers the whole film."""
import pytest

import niveuler as nl

from .conftest import needs_ffmpeg


def _cut():
    tl = nl.Timeline(size=(320, 180), fps=25)
    tl.add(nl.example("photo"), seconds=2.0)
    tl.add(nl.example("clip"), start=1.0, seconds=1.5)          # starts 1 s in: room for its sound to lead
    tl.add(nl.example("clip"), seconds=1.5)                     # starts at 0: no room
    return tl


def test_prelap_proposes_only_where_the_sound_can_lead():
    tl = _cut()
    props = tl.prelap()
    assert [p["shot"] for p in props] == [2]
    assert 0 < props[0]["seconds"] <= 1.0 and props[0]["why"]
    assert all(s.lead == 0 for s in tl.shots)                  # proposed, never applied


def test_prelap_applies_when_asked():
    tl = _cut().prelap(2, seconds=0.5)
    assert tl.shots[1].lead == pytest.approx(0.5)
    with pytest.raises(ValueError, match="no sound to lead|room"):
        tl.prelap(3, seconds=0.5)


def test_cut_sound_drops_every_track_to_silence_over_the_span():
    tl = _cut().song(nl.example("song"))
    tl.cut_sound(at=2.0, seconds=1.0)
    for track in ("music", "clips"):
        ts, gs = tl.levels[track]
        g = dict(zip(ts, gs))
        assert g[2.0] <= -60 and g[3.0] <= -60
        assert min(gs) <= -60 and gs[0] == 0 and gs[-1] == 0


def test_room_tone_keeps_the_location_sound_low():
    tl = _cut().song(nl.example("song"))
    tl.cut_sound(at=2.0, seconds=1.0, to="room tone")
    assert min(tl.levels["music"][1]) <= -60
    assert -60 < min(tl.levels["clips"][1]) < 0


def test_silence_a_few_frames_before_an_impact():
    tl = _cut().song(nl.example("song"))
    tl.cut_sound(before=3, frames=3)
    cut = tl.cuts()[1]
    ts, gs = tl.levels["music"]
    assert any(abs(t - (cut - 3 / 25)) < 1e-6 for t in ts)
    assert dict(zip(ts, gs))[cut] <= -60 or min(gs) <= -60


def test_cut_sound_keeps_earlier_automation_around_the_span():
    tl = _cut().song(nl.example("song"))
    tl.volume("music", [0.0, 4.0], [-6.0, -6.0])
    tl.cut_sound(at=2.0, seconds=0.5)
    ts, gs = tl.levels["music"]
    assert gs[0] == -6.0 and gs[-1] == -6.0 and min(gs) <= -60


@needs_ffmpeg
def test_a_note_when_one_song_covers_the_whole_film(tmp_path):
    import subprocess
    song = tmp_path / "long.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=330:duration=110", str(song)],
                   check=True)
    tl = nl.Timeline(size=(320, 180), fps=25)
    for _ in range(4):
        tl.add(nl.example("photo"), seconds=25.0)
    tl.song(str(song))
    assert "wall of music" in list(tl.review().issues.kind)
    tl.cut_sound(at=40.0, seconds=0.5)
    assert "wall of music" not in list(tl.review().issues.kind)


def test_a_short_reel_under_one_song_is_not_a_wall():
    tl = nl.Timeline(size=(320, 180), fps=25)
    for _ in range(3):
        tl.add(nl.example("photo"), seconds=2.0)
    tl.song(nl.example("song"))
    assert "wall of music" not in list(tl.review().issues.kind)


@needs_ffmpeg
def test_l_cuts_are_proposed_and_applied_only_when_asked():
    tl = nl.Timeline(size=(320, 180), fps=25)
    tl.add(nl.example("clip"), start=0.5, seconds=2.0)
    tl.add(nl.example("photo"), seconds=2.0)
    props = tl.postlap()
    assert [p["shot"] for p in props] == [1] and props[0]["seconds"] == 0.5 and props[0]["why"]
    assert tl.shots[0].tail == 0                                   # proposing changes nothing
    tl.postlap(1, seconds=1.0)
    assert tl.shots[0].tail == 1.0
    with pytest.raises(ValueError, match="last"):
        tl.postlap(2)

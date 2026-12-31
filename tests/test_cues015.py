# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Anchored cues and the prompt book, the minimum viable #14 (0.1.5): a cue follows what it is anchored to when the
edit moves it, and the cue sheet numbers the cues with their standbys; the music cue sheet lists each song."""
import pytest

import niveuler as nl

from .conftest import needs_ffmpeg


def _tl(n=4, each=2.0):
    tl = nl.Timeline(size=(320, 180), fps=25)
    for _ in range(n):
        tl.add(nl.example("photo"), seconds=each)
    return tl


def test_a_cue_on_a_shot_moves_with_the_edit():
    tl = _tl()
    tl.cue("lights up", on="shot 3", frames=-3)
    assert tl.cue_sheet().at_s[0] == pytest.approx(4.0 - 3 / 25)
    tl.shots[0].seconds = 3.0                                     # the edit lengthens shot 1
    assert tl.cue_sheet().at_s[0] == pytest.approx(5.0 - 3 / 25)


def test_the_prompt_book_numbers_cues_in_order_with_standbys():
    tl = _tl()
    tl.cue("sound out", on="shot 4 end")
    tl.cue("title in", on="t 1.5")
    tl.cue("Act two", on="shot 3", kind="chapter")
    s = tl.cue_sheet()
    assert list(s.name) == ["title in", "Act two", "sound out"] and list(s.number) == [1, 2, 3]
    assert s.standby_s[0] == pytest.approx(0.5)


def test_a_cue_whose_anchor_is_gone_is_said_so():
    tl = _tl()
    tl.cue("flash", on="shot 4")
    tl.shots.pop()
    row = tl.cue_sheet().iloc[0]
    assert row.at_s is None or row.at_s != row.at_s
    assert "gone" in row.note


def test_a_cue_on_a_word_in_the_captions():
    tl = _tl()
    tl.captions = [(1.0, 2.5, "we ask you to"), (3.2, 4.0, "forgive us")]
    tl.cue("title out", on="word forgive", frames=-3)
    assert tl.cue_sheet().at_s[0] == pytest.approx(3.2 - 3 / 25)


def test_anchors_are_checked_and_cues_saved(tmp_path):
    tl = _tl()
    with pytest.raises(ValueError, match="anchor"):
        tl.cue("x", on="somewhere")
    tl.cue("lights up", on="shot 2", frames=2)
    back = nl.Timeline.load(tl.save(tmp_path / "cut.json"))
    assert back.calls == tl.calls


def test_the_music_cue_sheet_lists_each_song():
    tl = _tl()
    tl.song(nl.example("song"))
    m = tl.cue_sheet(kind="music")
    assert list(m.cue) == ["M1"] and m.seconds[0] == pytest.approx(tl.duration, abs=0.05)


@needs_ffmpeg
def test_chapter_cues_become_markers_in_the_file(tmp_path):
    import json
    import subprocess
    tl = nl.Timeline(size=(160, 90), fps=25)
    for _ in range(3):
        tl.add(nl.example("photo"), seconds=1.0)
    tl.cue("The house", on="shot 2", kind="chapter")
    tl.cue("Night; = after", on="shot 3", kind="chapter")
    out = tmp_path / "f.mp4"
    tl.plan(out, draft=True).apply()
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_chapters", "-of", "json", str(out)],
                                     capture_output=True, text=True, check=True).stdout)
    got = [(round(float(c["start_time"]), 2), c["tags"]["title"]) for c in info["chapters"]]
    assert got == [(0.0, "Opening"), (1.0, "The house"), (2.0, "Night; = after")]
    assert any("2 chapter cues written" in str(n) for n in tl.notes)
    assert not list(tmp_path.glob("chapter*"))                      # no temporary files left behind


def test_a_song_carries_its_licence_to_the_music_cue_sheet(tmp_path):
    """0.1.5, found making the Holmes film: the cue sheet read a song's licence, but song() could not take one."""
    tl = _tl()
    tl.song(nl.example("song"), licence="CC BY-SA 4.0, the players")
    assert list(tl.cue_sheet(kind="music").licence) == ["CC BY-SA 4.0, the players"]
    assert nl.Timeline.load(tl.save(tmp_path / "cut.json")).music.licence == "CC BY-SA 4.0, the players"
    with pytest.raises(ValueError, match="licence must be text"):
        tl.song(nl.example("song"), licence=7)

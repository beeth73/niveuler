# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Takes, performance integrity and renditions (0.1.5, #16). Transcripts are made up: no whisper.cpp, no media."""
import pandas as pd
import pytest

import niveuler as nl
from niveuler import _performance as pf
from niveuler.speech import Transcript
from niveuler.timeline import Shot


def heard(*rows):
    return pd.DataFrame(rows, columns=["start_s", "end_s", "text"])


def test_takes_line_up_with_the_script_and_are_not_ranked():
    one = heard((0, 2, " To be or not to be."), (3, 5, " That is the question."))
    two = heard((1, 2, " um"), (2, 4, " To be or not be"), (6, 8, " that is a question"))
    got = pf.takes({"one": one, "two": two}, script="To be or not to be\nThat is the question\nWhether tis nobler")
    t = got.table()
    assert list(t["take"]) == ["one", "two"] * 3 and list(t.line) == [1, 1, 2, 2, 3, 3]
    assert list(t.match[:2]) == [1.0, pytest.approx(0.909, abs=0.01)]
    assert t.start_s[1] == pytest.approx(2.0) and list(t.heard[4:]) == ["", ""]
    assert "not found" in str(got) and not {"score", "best", "rank"} & set(t.columns)
    assert list(pf.takes([one, two]).table().text.unique()) == ["To be or not to be.", "That is the question."]


def test_devanagari_words_keep_their_marks():
    assert pf._plain("नाही,") == "नाही"


def test_word_transcripts_are_gathered_into_lines():
    words = Transcript("a.wav", "x", "en", "m", True,
                       heard((0.0, 0.3, "Hello"), (0.4, 0.8, "there."), (0.9, 1.2, "Again"), (3.0, 3.3, "now")))
    assert [r[2] for r in pf._lines(words)] == ["Hello there.", "Again", "now"]


def cut(*shots):
    tl = nl.Timeline(size=(320, 180))
    tl.shots = [Shot(name, start, seconds, voice=True) for name, start, seconds in shots]
    return tl


LINES = heard((1.0, 3.0, "first line"), (5.0, 7.0, "second line"), (8.0, 9.0, "third line"))


def what(tl, **more):
    paths = {s.source: LINES for s in tl.shots} | more
    return [(r["shot"], r["what"]) for r in pf.integrity(tl, paths).rows]


def test_a_cut_inside_a_line_is_named():
    assert what(cut(("a.mp4", 2.0, 2.0))) == [(1, "cut inside a line")]
    assert what(cut(("a.mp4", 0.5, 3.0))) == []
    assert what(cut(("a.mp4", 0.0, 2.0), ("a.mp4", 2.0, 2.0))) == []          # carried straight on: no cut


def test_a_shortened_pause_and_a_line_left_out():
    assert what(cut(("a.mp4", 0.5, 3.0), ("a.mp4", 4.5, 3.0))) == [(2, "pause shortened")]     # 2 s heard as 1
    assert what(cut(("a.mp4", 0.5, 4.0), ("a.mp4", 4.5, 3.0))) == []
    assert what(cut(("a.mp4", 0.5, 3.0), ("a.mp4", 7.5, 2.0))) == [(2, "lines left out")]
    assert what(cut(("a.mp4", 1.0, 2.0), ("a.mp4", 6.0, 1.0))) == [(2, "cut inside a line")]


def test_takes_joined_mid_line():
    assert (2, "takes joined mid-line") in what(cut(("a.mp4", 0.0, 2.0), ("b.mp4", 6.0, 4.0)))


def test_shots_without_a_transcript_are_said_so():
    got = pf.integrity(cut(("a.mp4", 0.0, 2.0)), {})
    assert got.unchecked == [1] and "no transcript for shot 1" in str(got)


def test_a_voice_played_again_is_a_rendition():
    tl = cut(("a.mp4", 1.0, 2.0), ("b.mp4", 1.0, 2.0), ("a.mp4", 1.0, 2.0), ("a.mp4", 6.0, 1.0))
    assert [(i, j) for i, j, _ in pf.renditions(tl)] == [(1, 3)]

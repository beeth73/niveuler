# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Checked captions, two-script subtitles and verses from taps (0.1.5, #8 and #15)."""
import pandas as pd
import pytest

import niveuler as nl
from niveuler import captions, notes


def cues(*rows):
    return pd.DataFrame(rows, columns=["start_s", "end_s", "text"])


def kinds(report):
    return sorted({notes.kind_of(n) for n in report.notes})


def test_readable_captions_pass():
    r = captions.check(cues((0.0, 2.0, "A short line"), (2.0, 4.0, "and another")))
    assert r.ok and r.cues == 2 and "no problems" in str(r)


@pytest.mark.parametrize("row, kind", [
    ((0.0, 1.0, "far too many words to read in one second"), "captions.fast"),
    ((0.0, 0.4, "Hi"), "captions.short"),
    ((0.0, 9.0, "x" * 50), "captions.long_line"),
    ((0.0, 9.0, "one\ntwo\nthree"), "captions.lines"),
    ((3.0, 2.0, "backwards"), "captions.timing"),
])
def test_each_fault_is_named(row, kind):
    assert kinds(captions.check(cues(row))) == [kind]


def test_overlaps_cuts_and_the_end_of_the_film():
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=2).add(nl.example("portrait"), seconds=2)
    r = captions.check(cues((0.5, 2.5, "across"), (2.2, 3.5, "too soon"), (3.6, 5.0, "past")), tl)
    assert kinds(r) == ["captions.across_cut", "captions.outside", "captions.overlap"]


def test_matras_are_not_counted_twice():
    assert captions._visible("की") == 1 and captions._visible("ab") == 2


def test_two_scripts_make_one_cue_with_both_lines(tmp_path):
    mr = cues((0.0, 2.0, "नमस्कार"), (2.0, 4.0, "पुन्हा भेटू"))
    en = cues((0.1, 1.9, "Hello"), (5.0, 6.0, "Extra"))
    made = captions.two_script(mr, en, tmp_path / "both.srt")
    got = nl.text.read_subtitles(tmp_path / "both.srt")
    assert list(got.text) == ["नमस्कार\nHello", "पुन्हा भेटू", "Extra"]
    assert made.cues == 3 and len(made.notes) == 2
    with pytest.raises(nl.plan.PlanRefused):
        captions.two_script(mr, en, tmp_path / "both.srt")


def test_verses_hold_each_line_until_the_next_tap(tmp_path):
    f = tmp_path / "v.txt"
    f.write_text("पहिली ओळ\n\nदुसरी ओळ\n", encoding="utf-8")
    got = captions.verses(f, [1.0, 4.0], end=9.0)
    assert list(got.start_s) == [1.0, 4.0] and list(got.end_s) == [4.0, 9.0]
    assert list(got.text) == ["पहिली ओळ", "दुसरी ओळ"]
    assert list(captions.verses(["a"], [1.0, 2.5]).end_s) == [2.5]
    assert list(captions.verses(["a"], [1.0]).end_s) == [5.0]


@pytest.mark.parametrize("lines, taps", [(["a", "b"], [1.0]), (["a", "b"], [2.0, 1.0]), ([], []), (["a"], [-1.0])])
def test_taps_that_cannot_be_right_are_refused(lines, taps):
    with pytest.raises(ValueError):
        captions.verses(lines, taps)

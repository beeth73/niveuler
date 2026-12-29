# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Foundations (0.1.4): the critic told the cut's own dissolves, the shared helpers."""

import pytest

import niveuler as nl

from .conftest import needs_ffmpeg


@needs_ffmpeg
def test_the_critic_is_told_the_dissolves_instead_of_guessing(tmp_path):
    from PIL import Image
    for name, c in (("a", (200, 60, 40)), ("b", (40, 90, 210)), ("c", (230, 230, 230))):
        Image.new("RGB", (320, 180), c).save(tmp_path / f"{name}.png")
    tl = nl.Timeline(size=(320, 180), fps=25)
    for name in "abc":
        tl.add(tmp_path / f"{name}.png", seconds=3)
    tl.dissolve([1], seconds=1.2)
    out = tmp_path / "cut.mp4"
    tl.plan(out).apply()
    r = tl.check(out)
    assert r.cuts == [round(c, 3) for c in tl.cuts()]
    assert not any(row.kind == "flash" for row in r.issues.itertuples())
    told = nl.critique.review(out, dissolves={3.0: 1.2})
    assert any(abs(c - 3.0) < 0.05 for c in told.cuts) and any(abs(c - 6.0) < 0.15 for c in told.cuts)
    assert not [c for c in told.cuts if 2.5 < c < 3.5 and abs(c - 3.0) > 0.01]   # nothing else inside the dissolve


def test_notes_are_ranked_and_name_their_tradition():
    from niveuler.notes import Note, rank, ranked, save, tradition
    a = Note("an edit for the record", "edit.trim")
    b = Note("a title sat on removed picture", "edit.dropped")
    c = Note("the logo is near the edge", "layer.safe")
    d = Note("an OTIO gap", "otio.gap")
    plain = "a plain note"
    assert [rank(n) for n in (a, b, c, d, plain)] == [3, 1, 2, 2, 2]
    assert ranked([a, c, b, plain]) == [b, c, plain, a]
    assert "EBU R95" in tradition(c) and "interchange" in tradition(d) and tradition(plain) is None
    assert "persona" in tradition(Note("x", "edit.koma_rounded"))     # a persona review is named as one
    dd = c.to_dict()
    assert dd["rank"] == 2 and "EBU" in dd["tradition"]
    assert save(c) == {"kind": "layer.safe", "words": str(c)}         # saved lean: rank and tradition come from rules


def test_one_ebur128_parser_and_one_keyframe_check():
    from niveuler import _ff, _keys
    log = "noise\nSummary:\n  Integrated loudness:\n    I:         -16.2 LUFS\n  Loudness range:\n    LRA:   7.5 LU\n" \
          "  True peak:\n    Peak:       -1.3 dBFS\n"
    assert _ff.ebur128(log) == {"I": -16.2, "LRA": 7.5, "Peak": -1.3}
    silent = "Summary:\n    I:         -70.0 LUFS\n    LRA:   0.0 LU\n    Peak:      -inf dBFS\n"
    assert _ff.ebur128(silent) == {"I": None, "LRA": 0.0, "Peak": None}
    assert _ff.ebur128(silent, silence_as_none=False)["I"] == -70.0 and _ff.ebur128("") == dict.fromkeys(("I", "LRA", "Peak"))
    assert _keys.times("pan", [0, 1.5], [0, 90], 10, max_keys=5) == [0.0, 1.5]
    for bad, why in [([1, 0], "in order"), ([0, True], "numbers"), ([0, 11], "from 0 to 10"), ([0], "same number")]:
        with pytest.raises(ValueError, match=why):
            _keys.times("pan", bad, [0, 90], 10, max_keys=5)
    with pytest.raises(ValueError, match="must rise"):
        _keys.times("a layer", [0, 0], [1, 2], 10, max_keys=5, rising=True)

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Small items of 0.1.5: the vow (#9), the music cue sheet (#14), openers (#17) and photographs by year (#19).
None of these needs media: the files are empty stand-ins and the timelines are put together by hand."""
import pytest

import niveuler as nl
from niveuler._pipeline import openers
from niveuler.timeline import Shot, Song


def _cut(*seconds):
    tl = nl.Timeline(size=(320, 180))
    tl.shots = [Shot(source=f"{chr(97 + i)}.jpg", seconds=s, still=True) for i, s in enumerate(seconds)]
    return tl


def test_a_vow_says_where_it_was_broken_and_keeps_the_reason():
    tl = _cut(5.0, 2.0, 6.0)
    tl.dissolves = {1: 0.5}
    v = nl.vow("No shot  under 4 s", "no dissolves", "no titles")
    assert v.rules == ["no shot under 4 s", "no dissolves", "no titles"]
    check = v.check(tl, reasons={"no dissolves": "night passes"})
    assert not check.kept
    assert [r["kept"] for r in check.rows] == [False, False, True]
    assert check.rows[0]["found"] == "shot 2" and "night passes" in str(check) and "no reason given" in str(check)
    assert nl.vow("no shot over 6 s", "no layers", "no music", "no speed changes").check(tl).kept


def test_a_vow_refuses_what_it_cannot_check(tmp_path):
    with pytest.raises(ValueError, match="cannot check"):
        nl.vow("no boring shots")
    with pytest.raises(ValueError, match="not in the vow"):
        nl.vow("no titles").check(_cut(1.0), reasons={"no music": "x"})
    p = nl.vow("no grade").save(tmp_path / "vow.json")
    assert type(nl.vow("no grade")).load(p).rules == ["no grade"]


def test_the_cue_sheet_lists_each_song_and_counts_a_crossfade_twice(tmp_path):
    tl = _cut(10.0, 10.0, 10.0)
    tl.music = Song(source="/m/first.wav", start=4.0)
    tl.songs = [Song(source="/m/second.wav", at=12.0, fade=2.0), Song(source="/m/late.wav", at=99.0)]
    sheet = nl.cuesheet.music(tl, {"second.wav": {"title": "Second", "by": "B", "licence": "CC BY 4.0"}})
    assert [(r["title"], r["in_s"], r["out_s"], r["source_from_s"]) for r in sheet.rows] == \
        [("first", 0.0, 14.0, 4.0), ("Second", 12.0, 30.0, 0.0)]
    assert "0:12-0:30  Second, B [CC BY 4.0]" in str(sheet)
    assert sheet.save(tmp_path / "cues.csv").read_text(encoding="utf-8").startswith("number,title,by,licence")
    with pytest.raises(ValueError, match="no song"):
        nl.cuesheet.music(tl, {"other.wav": {}})


def test_openers_move_one_shot_to_the_front_of_a_copy():
    tl = _cut(1.0, 2.0, 3.0)
    tried = openers(tl, [3, 1])
    assert [s.seconds for s in tried[3].shots] == [3.0, 1.0, 2.0]
    assert [s.seconds for s in tried[1].shots] == [s.seconds for s in tl.shots] == [1.0, 2.0, 3.0]
    with pytest.raises(ValueError, match="no shot 4"):
        openers(tl, [4])


def test_photographs_are_ordered_by_the_year_in_their_captions(tmp_path):
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        (tmp_path / name).write_bytes(b"")
    photos = [tmp_path / n for n in ("a.jpg", "b.jpg", "c.jpg")]
    out = nl.archive.by_year(photos, {"a.jpg": "The harbour, about 1952", "c.jpg": "Wedding, 12.5.1931"})
    assert [p[-5:] for p in out.path] == ["c.jpg", "a.jpg", "b.jpg"]
    assert list(out.year[:2]) == [1931, 1952] and out.dated_by[2] == ""

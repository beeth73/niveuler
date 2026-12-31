# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Konte columns and the dailies grouping (#17). No media: rows made by hand, paths that need not exist."""
import pytest

from niveuler import _pipeline as pl


def _konte():
    row = dict.fromkeys(pl.KONTE, "")
    rows = [{**row, "number": n, "file": f"{n}.png", "koma": "1+0", "thumbnail": None, "camera": None,
             "action": None, "sound": False, "voice": False, "reverse": False, "freeze": False} for n in (1, 2)]
    return pl.Konte(rows, 24.0)


def test_notes_are_written_saved_and_taken_up_again(tmp_path):
    sheet = _konte().annotate(camera={1: "  pan   left "}, action={2: "she turns"}, thumbnails={2: "t/2.png"})
    out = sheet.save(tmp_path / "k.csv")
    assert out.read_text(encoding="utf-8").splitlines()[0].endswith("freeze,thumbnail,camera,action")
    again = _konte().annotate(sheet=out, camera={2: "still"})
    assert [(r["thumbnail"], r["camera"], r["action"]) for r in again.rows] == \
           [(None, "pan left", None), ("t/2.png", "still", "she turns")]


def test_notes_are_bounded():
    with pytest.raises(ValueError, match="no cut 3"):
        _konte().annotate(camera={3: "x"})
    with pytest.raises(ValueError, match="at most 200"):
        _konte().annotate(action={1: "x" * 201})


def test_dailies_by_day_and_scene():
    got = pl.dailies_plan(["rushes/2026-05-02/sc12_take10.mov", "rushes/2026-05-02/sc12_take2.mov",
                           "rushes/day 3/Scene 4a/clip.mp4", "rushes/loose.mp4", "rushes/2026-05-02/notes.txt",
                           "rushes/day10/x_sc2.mp4"])
    assert [g["name"] for g in got["dailies"]] == [
        "dailies_day-2026-05-02_scene-12", "dailies_day-3_scene-4A", "dailies_day-10_scene-2",
        "dailies_day-unknown_scene-unknown"]
    assert [f.rsplit("_", 1)[1] for f in got["dailies"][0]["files"]] == ["take2.mov", "take10.mov"]
    assert got["skipped"] == ["rushes/2026-05-02/notes.txt"]

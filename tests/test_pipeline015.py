# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Selects, client notes and the konte (0.1.5, #17)."""
import pytest
from PIL import Image

import niveuler as nl
from niveuler import _pipeline as pl
from niveuler.timeline import Shot


@pytest.fixture
def stills(tmp_path):
    for name, colour in (("a", "red"), ("b", "blue")):
        Image.new("RGB", (320, 180), colour).save(tmp_path / f"{name}.png")
    return tmp_path / "a.png", tmp_path / "b.png"


@pytest.mark.parametrize("sheet", ["s.csv", "s.json"])
def test_selects_are_kept_in_the_named_file_and_strung_out(stills, tmp_path, sheet):
    a, b = stills
    f = tmp_path / sheet
    pl.select(f, a, 0, 2, rating=2, tags=["wide"])
    pl.select(f, b, 0, 3, rating=5, tags=["close"])
    got = pl.select(f, a, 4, 5)
    assert list(pl.load_selects(f).end) == list(got.end) == [2.0, 3.0, 5.0]
    order = {by: [s.seconds for s in pl.stringout(f, by, size=(320, 180)).shots] for by in ("file", "rating", "tag")}
    assert order == {"file": [2.0, 1.0, 3.0], "rating": [3.0, 2.0, 1.0], "tag": [3.0, 2.0, 1.0]}


def test_bad_selects_and_other_files_are_refused(stills, tmp_path):
    a, _ = stills
    for bad in ({"start": 2, "end": 1}, {"start": 0, "end": 1, "rating": 6}, {"start": 0, "end": 1, "rating": 1.5}):
        with pytest.raises(ValueError):
            pl.select(None, a, **bad)
    other = tmp_path / "notes.csv"
    other.write_text("mine\n1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        pl.select(other, a, 0, 1)
    assert other.read_text(encoding="utf-8") == "mine\n1\n"


def test_client_notes_are_imported_and_answered(tmp_path):
    f = tmp_path / "n.csv"
    f.write_text("time,note,who\n1:02.5,shorter here,Asha\n4,louder\n", encoding="utf-8")
    tl = nl.Timeline(size=(320, 180))
    assert [r["time"] for r in pl.notes_import(tl, f).notes] == [62.5, 4.0]
    pl.address(tl, 1, "trimmed one second")
    pl.decline(tl, 2, "it would clip")
    got = pl.notes_table(tl)
    assert "0 open, 1 addressed, 1 declined" in str(got) and list(got.table().status) == ["addressed", "declined"]
    assert pl.check_client_notes(tl.client_notes) == tl.client_notes
    with pytest.raises(ValueError):
        pl.address(tl, 3, "x")
    with pytest.raises(ValueError):
        pl.check_client_notes([{**tl.client_notes[0], "status": "done"}])
    f.write_text("5,fine\nsoon,not a time\n", encoding="utf-8")
    with pytest.raises(ValueError):
        pl.notes_import(tl, f)
    assert len(tl.client_notes) == 2                                  # all or nothing


def test_the_konte_round_trips(stills, tmp_path):
    a, b = stills
    tl = nl.Timeline(size=(320, 180), fps=24)
    tl.shots = [Shot(str(a), 0.0, 2.25, still=True, sound=False, hold="let it sit"),
                Shot(str(b), 0.0, 1.0, still=True, sound=False)]
    sheet = pl.konte(tl)
    assert [r["koma"] for r in sheet.rows] == ["2+6", "1+0"] and "2+6" in str(sheet)
    again = pl.from_konte(sheet.save(tmp_path / "k.csv"), (320, 180), 24)
    assert [(s.source, s.seconds, s.still, s.hold) for s in again.shots] == \
           [(s.source, s.seconds, s.still, s.hold) for s in tl.shots]


@pytest.mark.parametrize("text, error", [
    ("file,seconds\nmissing.png,2\n", FileNotFoundError),
    ("file,seconds\na.png,0\n", ValueError),
    ("file,seconds\na.png,nan\n", ValueError),
    ("file,seconds,koma\na.png,2,3+0\n", ValueError),
    ("file,koma\na.png,1+24\n", ValueError),
    ("name,seconds\na.png,2\n", ValueError),
])
def test_a_bad_konte_is_refused(stills, tmp_path, text, error):
    f = tmp_path / "k.csv"
    f.write_text(text, encoding="utf-8")
    with pytest.raises(error):
        pl.from_konte(f, (320, 180), 24)

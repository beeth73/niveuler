# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The show report (#14): cues against a review made by hand. No media."""
import json

import pandas as pd
import pytest

import niveuler as nl
from niveuler.critique import Review


def _review():
    issues = pd.DataFrame([(20.0, 24.0, "look", "freeze", "picture held")],
                          columns=["start_s", "end_s", "severity", "kind", "detail"])
    return Review("play.mp4", 60.0, [10.5, 30.0], {}, issues=issues)


SHEET = [{"name": "house out", "on": "shot 2", "at_s": 10.0, "frames": 0},
         {"name": "thunder", "on": "t 22", "at_s": 22.0},
         {"name": "dawn", "on": "shot 3", "at_s": 30.0, "frames": 0},
         {"name": "gone", "on": "word sea", "at_s": None, "note": "its anchor is gone from the cut"},
         {"name": "after the end", "on": "t 90", "at_s": 90.0}]


def test_the_review_as_evidence():
    r = nl.showreport.report(_review(), SHEET)
    assert [c["status"] for c in r.cues] == ["late", "held", "went", "missed", "missed"]
    assert [c["number"] for c in r.cues] == [1, 2, 3, 4, 5]
    assert r.issues[0]["basis"] == "measured" and r.issues[0]["after_cue"] == 1
    assert "1 held" in str(r) and "0.50 s after" in str(r)


def test_the_called_times_of_a_live_showing():
    r = nl.showreport.report(_review(), pd.DataFrame(SHEET[:3]), called={"house out": 9.0, "thunder": 22.05})
    assert [c["status"] for c in r.cues] == ["early", "went", "missed"]
    with pytest.raises(ValueError, match="not on the sheet"):
        nl.showreport.report(_review(), SHEET, called={"nobody": 1.0})


def test_saved_as_data_or_a_page(tmp_path):
    r = nl.showreport.report(_review(), SHEET, title="Dress rehearsal")
    r.save(tmp_path / "r.json")
    r.save(tmp_path / "r.txt")
    assert json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))["counts"]["missed"] == 2
    assert (tmp_path / "r.txt").read_text(encoding="utf-8").startswith("Show report: Dress rehearsal")
    with pytest.raises(ValueError, match="json or .txt"):
        r.save(tmp_path / "r.pdf")


def test_acts_interval_and_bows_are_data():
    plan = nl.showreport.acts([95.0, 210.5], duration=300, interval_after=1, bows=["Chorus", "Lead"])
    assert [c["on"] for c in plan["chapters"]] == ["t 0.000", "t 95.000", "t 210.500"]
    assert plan["interval"] == {"text": "Interval", "at_s": 95.0, "seconds": 6.0}
    assert [b["after_s"] for b in plan["bows"]] == [300.0, 303.0]


@pytest.mark.parametrize("kwargs, said", [({"boundaries": [50.0, 40.0]}, "rise"),
                                          ({"boundaries": [50.0], "names": ["one"]}, "one name"),
                                          ({"boundaries": [50.0], "interval_after": 2}, "1 to 1"),
                                          ({"boundaries": [50.0], "bows": ["x"]}, "duration")])
def test_acts_refuse_what_cannot_be(kwargs, said):
    with pytest.raises(ValueError, match=said):
        nl.showreport.acts(**kwargs)

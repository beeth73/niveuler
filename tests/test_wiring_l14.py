# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The Lenovo's L14 pieces wired into the timeline (0.1.5): acts, act rhythm, the show report, dailies."""
import shutil

import pytest

import niveuler as nl

from .conftest import needs_ffmpeg


def _tl(n=6, seconds=2.0):
    tl = nl.Timeline(size=(160, 90), fps=25)
    for _ in range(n):
        tl.add(nl.example("photo"), seconds=seconds)
    return tl


def test_acts_place_chapters_an_interval_and_bows_and_rhythm_follows_them():
    tl = _tl()
    tl.acts([6.0], names=["Morning", "Night"], interval_after=1, interval_seconds=1.0, bows=["A", "B"])
    names = [c["name"] for c in tl.calls if c["kind"] == "chapter"]
    assert names == ["Morning", "Night"]
    assert any(ti.words == "Interval" for ti in tl.titles)
    bows = [ti for ti in tl.titles if ti.words in ("A", "B")]
    assert [b.words for b in bows] == ["A", "B"] and bows[-1].at + bows[-1].seconds == pytest.approx(tl.duration)
    r = tl.act_rhythm()
    assert list(r["shots"]) == [3, 3]


@needs_ffmpeg
def test_the_show_report_reads_the_finished_film(tmp_path):
    tl = _tl(3, 1.0)
    tl.cue("lights", on="shot 2")
    film = tmp_path / "f.mp4"
    tl.plan(film).apply()
    rep = tl.show_report(tl.check(film))
    assert "lights" in str(rep)
    with pytest.raises(ValueError, match="render the cut"):
        tl.show_report()


@needs_ffmpeg
def test_dailies_make_one_draft_per_day_and_scene(tmp_path):
    src = nl.example("clip")
    for rel in ("day 1/scene 3/a.mp4", "day 1/scene 3/b.mp4", "day 2/scene 7/c.mp4"):
        p = tmp_path / "rushes" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, p)
    (tmp_path / "rushes" / "notes.txt").write_text("x", encoding="utf-8")
    files = sorted((tmp_path / "rushes").rglob("*.*"))
    plan = nl.dailies(files, tmp_path / "out")
    assert len(plan.steps) == 2 and any("not video" in str(n) for n in plan.notes)
    plan.apply()
    assert len(list((tmp_path / "out").glob("*.mp4"))) == 2

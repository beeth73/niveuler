# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Proposals: transitions, rhymes, a colour story (0.1.5, #12). Nothing changes until accepted."""
import pytest
from PIL import Image, ImageDraw

import niveuler as nl
from niveuler import _proposals as pr


def picture(path, ground, box=None):
    im = Image.new("RGB", (320, 180), ground)
    if box:
        ImageDraw.Draw(im).rectangle(box, fill="white")
    im.save(path)
    return path


@pytest.fixture
def cut(tmp_path):
    tl = nl.Timeline(size=(320, 180))
    for name, ground, box in (("a", (200, 20, 20), (20, 20, 120, 120)), ("b", (20, 20, 200), (20, 20, 120, 120)),
                              ("c", (200, 20, 20), (200, 60, 300, 160)), ("d", (200, 25, 25), None)):
        tl.add(picture(tmp_path / f"{name}.png", ground, box), seconds=2)
    return tl


def test_rhymes_rank_shared_colour_and_shared_edges_first(cut):
    got = pr.rhymes(cut, 1)
    by_shot = {m["shot"]: m for m in got.matches}
    assert by_shot[2]["edges"] > by_shot[3]["edges"] and by_shot[3]["colour"] > by_shot[2]["colour"]
    assert "shot 1" in str(got)
    with pytest.raises(ValueError):
        pr.rhymes(cut, 9)


def test_the_colour_story_names_the_shot_that_breaks_it(cut):
    story = pr.colour_story(cut)
    assert story.odd == 2 and "shot 2 breaks" in str(story) and len(story.colours) == 4
    assert story.strip(400, 60).size == (400, 60)


def test_transitions_are_proposed_and_applied_only_when_accepted(cut, monkeypatch):
    import pandas as pd
    day = pd.Timestamp("2026-01-01 08:00")
    hours = {"a": 0, "b": 0, "c": 5, "d": 5}
    monkeypatch.setattr(pr, "_taken", lambda s: day + pd.Timedelta(hours=hours[s.source[-5]]))
    cut.shots[2], cut.shots[1] = cut.shots[1], cut.shots[2]            # a, c, b, d: red, red 5 h on, blue, red
    got = pr.propose_transitions(cut)
    assert [p["transition"] for p in got.proposals] == ["dissolve", "cut", "cut"]
    assert not cut.dissolves                                            # proposing changed nothing
    with pytest.raises(ValueError, match="not proposed"):
        pr.accept_transitions(cut, got, cuts=[2])
    pr.accept_transitions(cut, got)
    assert list(cut.dissolves) == [1]
    cut.shots[0], cut.shots[1] = cut.shots[1], cut.shots[0]
    with pytest.raises(ValueError, match="changed"):
        pr.accept_transitions(cut, got)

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


def test_a_short_slow_clip_played_backwards_can_be_rhymed(tmp_path):
    """0.1.5, found making a demo film: a 4.7 s clip at 10 fps (a GIF of 1900) played backwards was read at
    4.65 s for its first movement, after its last frame began, and rhymes stopped with 'could not read a frame'."""
    import subprocess
    clip = tmp_path / "pavement.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=10:duration=4.7",
                    "-pix_fmt", "yuv420p", str(clip)], check=True)
    tl = nl.Timeline()
    tl.add(clip, seconds=4.7, sound=False)
    tl.add(clip, seconds=4.7, sound=False)
    tl.speed(2, 1.0, reverse=True)
    assert isinstance(tl.rhymes(1).matches, list)             # it used to stop here
    from niveuler.effects import _frame_at
    assert _frame_at(clip, 4.65, 32, 24).shape == (24, 32, 3)   # the last frame, on screen until 4.7 s


def test_pictures_laid_over_a_black_base_are_judged_as_seen(tmp_path):
    """0.1.5, found making a demo film: a film of paintings moved as layers over black shots was judged by the
    black, so every cut was a 'jump cut between the same still', and the colour story was all black."""
    black, red, blue = tmp_path / "black.png", tmp_path / "red.png", tmp_path / "blue.png"
    Image.new("RGB", (320, 180)).save(black)
    Image.new("RGB", (320, 180), (200, 30, 30)).save(red)
    Image.new("RGB", (320, 180), (30, 30, 200)).save(blue)
    tl = nl.Timeline()
    for _ in range(3):
        tl.add(black, seconds=3, sound=False)
    tl.layer(red, 0, 3)
    tl.layer(blue, 3, 3)
    tl.layer(red, 6, 3, scale=0.2)              # too small to stand for its shot: shot 3 stays the black under it
    words = tmp_path / "words.png"              # a full-frame title with transparency is over the shot, not the shot
    Image.new("RGBA", (320, 180), (255, 255, 255, 0)).save(words)
    tl.layer(words, 0, 3)
    card = tmp_path / "card.png"                # an opaque picture saved with an alpha channel still covers the shot
    Image.new("RGBA", (320, 180), (20, 160, 60, 255)).save(card)
    tl.layer(card, 3, 3)
    jumps = [line for line in str(tl.review()).splitlines() if "jump cut" in line]
    assert not jumps
    story = tl.colour_story()
    assert story.colours[0] != story.colours[1] and story.colours[2] == "#000000"
    assert story.colours[0] == "#c81e1e"        # the red picture, not the transparent title laid over it
    assert story.colours[1] == "#14a03c"        # the opaque card with an alpha channel, laid over the blue
    assert (1, 3) not in tl.repeats()

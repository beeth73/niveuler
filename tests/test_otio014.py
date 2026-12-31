# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""OpenTimelineIO import (0.1.4): a round trip that loses nothing, and loud notes for what cannot be carried."""
import json

import pytest

import niveuler as nl
from niveuler.notes import of

from .conftest import needs_ffmpeg

pytestmark = needs_ffmpeg


def _cut():
    ex = nl.example("folder")
    photos = sorted(p for p in ex.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
    clip = nl.example("clip")
    tl = nl.Timeline(size=(640, 360), fps=25)
    tl.add(photos[0], seconds=2).add(clip, start=1.0, seconds=2).add(photos[1], seconds=2)
    tl.song(nl.example("song"), start=0.5)
    tl.title("Hello", shot=1)
    tl.dissolve([1], seconds=0.4)
    return tl


def test_an_unchanged_cut_comes_back_whole(tmp_path):
    tl = _cut()
    back = nl.Timeline.from_otio(tl.to_otio(tmp_path / "cut.otio"))
    assert of(back.notes, "otio.unchanged")
    assert [s.id for s in back.shots] == [s.id for s in tl.shots] and back.titles[0].words == "Hello"
    assert back.music.start == pytest.approx(0.5) and back.dissolves == {1: 0.4}


def test_an_edited_cut_is_read_and_says_what_it_could_not_carry(tmp_path):
    tl = _cut()
    path = tl.to_otio(tmp_path / "cut.otio")
    doc = json.loads(path.read_text())
    v1 = doc["tracks"]["children"][0]["children"]
    rt = lambda n: {"OTIO_SCHEMA": "RationalTime.1", "rate": 25.0, "value": float(n)}   # noqa: E731
    clip = next(it for it in v1 if it["OTIO_SCHEMA"].startswith("Clip.") and it["name"].endswith(".mp4"))
    clip["source_range"]["duration"] = rt(25)                              # trimmed to 1 s in the editor
    clip["effects"] = [{"OTIO_SCHEMA": "LinearTimeWarp.1", "time_scalar": 2.0},   # carried since 0.1.5
                       {"OTIO_SCHEMA": "Effect.1", "effect_name": "ColorCorrect"}]  # not carried: said
    clip["markers"] = [{"OTIO_SCHEMA": "Marker.2", "name": "fix sky"}]
    trans = next(it for it in v1 if it["OTIO_SCHEMA"].startswith("Transition."))
    trans["transition_type"] = "SMPTE_Wipe"
    gap = {"OTIO_SCHEMA": "Gap.1", "name": "", "source_range": {"OTIO_SCHEMA": "TimeRange.1", "start_time": rt(0),
                                                                    "duration": rt(12)}}
    web = json.loads(json.dumps(clip))
    web["effects"], web["markers"] = [], []
    web["media_references"]["DEFAULT_MEDIA"]["target_url"] = "https://example.com/shot.mp4"
    v1 += [gap, web]
    doc["tracks"]["children"].append({"OTIO_SCHEMA": "Track.1", "name": "V9", "kind": "Video",
                                      "children": [json.loads(json.dumps(clip))]})
    del doc["metadata"]["niveuler"]["shots"][0]                            # no longer niveuler's own cut
    path.write_text(json.dumps(doc))
    back = nl.Timeline.from_otio(path)
    assert len(back.shots) == 3 and back.shots[1].seconds == pytest.approx(1.0)
    assert back.shots[1].speed == pytest.approx(2.0)                       # the editor's time warp, carried
    assert back.dissolves == {1: 0.4} and back.music is not None and back.titles[0].words == "Hello"
    kinds = {n.kind for n in back.notes}
    assert {"otio.transition", "otio.effect", "otio.marker", "otio.gap", "otio.offline", "otio.track"} <= kinds
    assert "SMPTE_Wipe" in of(back.notes, "otio.transition")[0] and "0.48 s" in of(back.notes, "otio.gap")[0]


def test_otio_import_is_gated_and_checked(tmp_path, monkeypatch):
    import shutil
    mine = tmp_path / "mine.jpg"                         # a person's own file, outside the media roots (niveuler's
    shutil.copy(sorted(nl.example("folder").glob("*.jp*g"))[0], mine)   # examples and cards are allowed, 0.1.4)
    tl = _cut()
    tl.shots[0].source = str(mine)
    path = tl.to_otio(tmp_path / "cut.otio")
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(tmp_path / "elsewhere"))
    with pytest.raises(nl.config.Refused):
        nl.Timeline.from_otio(path, from_agent=True)
    (tmp_path / "not.otio").write_text(json.dumps({"OTIO_SCHEMA": "Clip.2"}))
    with pytest.raises(ValueError, match="not an OpenTimelineIO"):
        nl.Timeline.from_otio(tmp_path / "not.otio")


def test_titles_follow_their_picture_when_a_gap_is_closed_up(tmp_path):
    # found in review: a gap in V1 is closed up, so the shots after it move earlier, but titles on V2 stayed at the
    # file's times, late against their picture
    tl = _cut()
    tl.title("Third", shot=3, at=0.5, seconds=1.0)
    path = tl.to_otio(tmp_path / "cut.otio")
    doc = json.loads(path.read_text())
    rt = lambda n: {"OTIO_SCHEMA": "RationalTime.1", "rate": 25.0, "value": float(n)}   # noqa: E731
    gap = {"OTIO_SCHEMA": "Gap.1", "name": "", "source_range": {"OTIO_SCHEMA": "TimeRange.1", "start_time": rt(0),
                                                                    "duration": rt(50)}}
    for track in doc["tracks"]["children"]:                     # 2 s of nothing at the head of every track
        track["children"].insert(0, json.loads(json.dumps(gap)))
    del doc["metadata"]["niveuler"]["shots"][0]
    path.write_text(json.dumps(doc))
    back = nl.Timeline.from_otio(path)
    third = next(t for t in back.titles if t.words == "Third")
    starts = [0.0, *back.cuts()]
    assert third.at == pytest.approx(starts[2] + 0.5, abs=0.05)


def test_speed_and_freeze_leave_as_otio_time_effects_and_come_back(tmp_path):
    # 0.1.5: speed, reverse, ramps and freezes were niveuler-only, so Resolve or Premiere played the shots at 1x
    import opentimelineio as otio
    clip = nl.example("clip")
    tl = nl.Timeline(size=(320, 180), fps=25)
    for start in (0.0, 0.5, 1.0, 0.2):
        tl.add(clip, start=start, seconds=1.0)
    tl.speed(1, 1.5).speed(2, 0.5, reverse=True).speed(3, 1.0, to=2.0)
    tl.shots[3].freeze, tl.shots[3].sound = True, False
    path = tl.to_otio(tmp_path / "cut.otio")
    clips = [c for c in otio.adapters.read_from_file(str(path)).find_clips() if c.name.endswith(".mp4")][:4]
    warps = [[(type(e).__name__, getattr(e, "time_scalar", None)) for e in c.effects] for c in clips]
    assert warps == [[("LinearTimeWarp", 1.5)], [("LinearTimeWarp", -0.5)], [("LinearTimeWarp", 1.5)],
                     [("FreezeFrame", 0.0)]]
    doc = json.loads(path.read_text())
    del doc["metadata"]["niveuler"]                                        # as another editor writes it
    path.write_text(json.dumps(doc))
    back = nl.Timeline.from_otio(path)
    got = [(s.speed, s.reverse, s.speed_to, s.freeze) for s in back.shots[:4]]
    assert got == [(1.5, False, 0.0, False), (0.5, True, 0.0, False), (1.0, False, 2.0, False),
                   (1.0, False, 0.0, True)]
    assert not [n for n in back.notes if n.kind == "otio.effect"]

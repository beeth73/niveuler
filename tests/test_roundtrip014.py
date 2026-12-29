# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Round trips (0.1.4): J and L cuts, markers and handles in OTIO and EDL exports, and the OTIO reader taking back
what the writer wrote. Nothing is rendered; every file is an example made on this machine."""
import json

import pytest

import niveuler as nl
from niveuler.notes import of

from .conftest import needs_ffmpeg

pytestmark = needs_ffmpeg


def _cut(song: bool = False):
    """A photo, a clip whose sound leads and trails its picture by 10 frames, another clip, a photo; a sound effect
    at 3 s and narration at 5 s. Shot 2's L cut runs 10 frames under shot 3, whose own sound starts on its cut."""
    photo, clip = nl.example("photo"), nl.example("clip")
    tl = nl.Timeline(size=(160, 90), fps=25)
    tl.add(photo, seconds=2).add(clip, start=1.0, seconds=2, lead=0.4, tail=0.4).add(clip, start=4.0, seconds=1.5)
    tl.add(photo, seconds=1)
    if song:
        tl.song(nl.example("song"))
    tl.sound(nl.example("song"), 3.0, seconds=0.5, align="start")
    tl.narrate(nl.example("song"), at=5.0, seconds=1.0)
    return tl


def _frames(rng):
    return rng["start_time"]["value"], rng["duration"]["value"]


def _events(text):
    return [ln.split() for ln in text.splitlines() if ln[:3].isdigit()]


def test_otio_carries_j_and_l_cuts_on_shot_sound_tracks_and_marks_effects(tmp_path):
    tl = _cut()
    doc = json.loads(tl.to_otio(tmp_path / "cut.otio").read_text())
    tracks = doc["tracks"]["children"]
    sound = [t for t in tracks if t["kind"] == "Audio"]
    assert [t["name"] for t in sound] == ["A1 shot sound", "A2 shot sound"]       # the L cut overlaps shot 3
    gap, first = sound[0]["children"]
    assert _frames(gap["source_range"]) == (0, 40)                                  # 10 frames before its picture
    assert _frames(first["source_range"]) == (15, 70)                               # from 0.6 s, 10 + 50 + 10
    assert first["metadata"]["niveuler_sound"] == {"shot": 2, "lead": 0.4, "tail": 0.4}
    gap, second = sound[1]["children"]
    assert _frames(gap["source_range"]) == (0, 100) and _frames(second["source_range"]) == (100, 38)
    marks = doc["tracks"]["markers"]
    assert [(m["name"], m["color"], m["marked_range"]["start_time"]["value"]) for m in marks] == \
        [("sound: song.wav", "CYAN", 75.0), ("narration: song.wav", "GREEN", 125.0)]
    assert marks[1]["marked_range"]["duration"]["value"] == 25.0
    assert not any("J and L cuts (lead, tail) are not" in n for n in tl.notes)
    left = {n.data["what"] for n in of(tl.notes, "otio.left_out")}
    assert {"sound effects", "narration"} <= left and "sound levels" in left
    assert all("marked" in n for n in of(tl.notes, "otio.left_out") if n.data["what"] in ("sound effects", "narration"))


def test_otio_reads_back_j_and_l_cuts_and_niveulers_markers_from_an_edited_file(tmp_path):
    tl = _cut(song=True)
    path = tl.to_otio(tmp_path / "cut.otio")
    whole = nl.Timeline.from_otio(path)
    assert of(whole.notes, "otio.unchanged") and (whole.shots[1].lead, whole.shots[1].tail) == (0.4, 0.4)
    doc = json.loads(path.read_text())
    assert [t["name"] for t in doc["tracks"]["children"] if t["kind"] == "Audio"] == \
        ["A1 song", "A2 shot sound", "A3 shot sound"]
    del doc["metadata"]["niveuler"]                                                  # as if another editor wrote it
    doc["tracks"]["markers"].append({"OTIO_SCHEMA": "Marker.2", "name": "fix sky", "color": "RED", "metadata": {},
                                     "marked_range": _range_at(50)})
    path.write_text(json.dumps(doc))
    back = nl.Timeline.from_otio(path)
    assert len(back.shots) == 4 and back.music is not None
    assert (back.shots[1].lead, back.shots[1].tail) == pytest.approx((0.4, 0.4))
    assert (back.shots[2].lead, back.shots[2].tail) == (0.0, 0.0)
    assert not of(back.notes, "otio.track")                                         # the sound tracks were carried
    assert len(back.cues) == 1 and back.cues[0].at == pytest.approx(3.0) and back.cues[0].seconds == 0.5
    assert len(back.voices) == 1 and back.voices[0].at == pytest.approx(5.0)
    assert of(back.notes, "otio.marker_back")[0].data["count"] == 2
    foreign = of(back.notes, "otio.marker")
    assert len(foreign) == 1 and "fix sky" in foreign[0] and "2.00 s" in foreign[0]


def _range_at(frame):
    rt = lambda n: {"OTIO_SCHEMA": "RationalTime.1", "rate": 25.0, "value": float(n)}   # noqa: E731
    return {"OTIO_SCHEMA": "TimeRange.1", "start_time": rt(frame), "duration": rt(1)}


def test_otio_reads_a_trimmed_picture_with_its_sound_left_long_as_an_l_cut(tmp_path):
    tl = nl.Timeline(size=(160, 90), fps=25).add(nl.example("photo"), seconds=1).add(nl.example("clip"), seconds=3)
    path = tl.to_otio(tmp_path / "cut.otio")
    doc = json.loads(path.read_text())
    del doc["metadata"]["niveuler"]
    v1 = doc["tracks"]["children"][0]["children"]
    v1[-1]["source_range"]["duration"]["value"] = 50.0                               # picture trimmed by a second
    path.write_text(json.dumps(doc))
    back = nl.Timeline.from_otio(path)
    assert back.shots[1].seconds == pytest.approx(2.0) and back.shots[1].tail == pytest.approx(1.0)
    assert not of(back.notes, "otio.track")


def test_edl_splits_sound_from_picture_and_places_locators(tmp_path):
    tl = _cut()
    tl.title("Hi", at=0.5, seconds=1.0)
    text = tl.to_edl(tmp_path / "cut.edl").read_text()
    rows = _events(text)
    a2 = [r for r in rows if r[2] == "A2"]
    assert len(a2) == 2
    assert a2[0][4:] == ["00:00:00:15", "00:00:03:10", "01:00:01:15", "01:00:04:10"]  # leads and trails 10 frames
    assert a2[1][4:] == ["00:00:04:10", "00:00:05:13", "01:00:04:10", "01:00:05:13"]  # comes in after the L cut
    assert "* LOC: 01:00:03:00 CYAN    sound: song.wav" in text
    assert "* LOC: 01:00:05:00 GREEN   narration: song.wav" in text
    assert "* LOC: 01:00:00:12 YELLOW  title: Hi" in text
    lines = text.splitlines()
    assert lines.index("* LOC: 01:00:03:00 CYAN    sound: song.wav") < lines.index(next(ln for ln in lines
                                                                                       if ln.startswith("003")))
    split = of(tl.notes, "edl.split")
    assert len(split) == 1 and "shots 2 and 3 at 01:00:04:10" in split[0]
    assert "M2" not in text
    assert any(n.data.get("what") == "titles" and "locators" in n for n in of(tl.notes, "edl.left_out"))


def test_edl_handles_widen_source_never_record_and_say_where_they_run_short(tmp_path):
    photo, clip = nl.example("photo"), nl.example("clip")
    tl = nl.Timeline(size=(160, 90), fps=25)
    tl.add(photo, seconds=1).add(clip, start=0.2, seconds=1).add(clip, start=2.0, seconds=2)
    plain = _events(tl.to_edl(tmp_path / "cut.edl").read_text())
    tl.notes[:] = []
    text = tl.to_edl(tmp_path / "pull.edl", handles=12).read_text()
    pull = _events(text)
    assert "* HANDLES: 12 FRAMES" in text
    v = [r for r in pull if r[2] == "V"]
    assert [r[6:] for r in v] == [r[6:] for r in plain if r[2] == "V"]               # record times unchanged
    assert v[0][4:6] == ["00:00:00:00", "00:00:01:00"]                                # a still has no handles
    assert v[1][4:6] == ["00:00:00:00", "00:00:01:17"]                                # 5 before (all it has), 12 after
    assert v[2][4:6] == ["00:00:01:13", "00:00:04:12"]                                # 12 either side
    short = of(tl.notes, "edl.handles_short")
    assert len(short) == 1 and "shot 2 (5 before, 12 after)" in short[0]
    assert of(tl.notes, "edl.handles")[0].data["frames"] == 12
    for bad in (-1, 1.5, True, 5000):
        with pytest.raises(ValueError, match="handles"):
            tl.to_edl(tmp_path / "bad.edl", handles=bad)


def test_otio_handles_go_in_metadata_and_leave_the_cut_alone(tmp_path):
    photo, clip = nl.example("photo"), nl.example("clip")
    tl = nl.Timeline(size=(160, 90), fps=25)
    tl.add(photo, seconds=1).add(clip, start=0.2, seconds=1).add(clip, start=2.0, seconds=2)
    plain = json.loads(tl.to_otio(tmp_path / "cut.otio").read_text())["tracks"]["children"][0]["children"]
    v1 = json.loads(tl.to_otio(tmp_path / "pull.otio", handles=12).read_text())["tracks"]["children"][0]["children"]
    assert [c["source_range"] for c in v1] == [c["source_range"] for c in plain]
    assert "niveuler_handles" not in v1[0]["metadata"]
    h = v1[1]["metadata"]["niveuler_handles"]
    assert (h["head"], h["tail"]) == (5, 12) and _frames(h["range"]) == (0, 42)
    assert (v1[2]["metadata"]["niveuler_handles"]["head"], v1[2]["metadata"]["niveuler_handles"]["tail"]) == (12, 12)
    assert "shot 2 (5 before, 12 after)" in of(tl.notes, "otio.handles_short")[0]
    with pytest.raises(ValueError, match="handles"):
        tl.to_otio(tmp_path / "bad.otio", handles=-3)

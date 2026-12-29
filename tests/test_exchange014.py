# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""OTIO and EDL exchange (0.1.4 audit): an edited file is read as edited, every song ends where the render ends it,
imported dissolves follow Timeline.dissolve's rule, a file name cannot write an EDL event, and relative OTIO paths
are the file's own folder's. Nothing is rendered; every file is made here, tiny."""
import json
import sys
from pathlib import Path

import pytest
from PIL import Image

import niveuler as nl
from niveuler.notes import of

from .conftest import needs_ffmpeg

pytestmark = needs_ffmpeg


def _png(path, color):
    Image.new("RGB", (160, 90), color).save(path)
    return path


def _cut(tmp_path, *, songs: bool = False):
    """Three 2 s stills, a song, a title over shot 2 and a layer at 1 s."""
    tl = nl.Timeline(size=(160, 90), fps=25)
    for k, c in enumerate([(200, 30, 30), (30, 200, 30), (30, 30, 200)]):
        tl.add(_png(tmp_path / f"s{k}.png", c), seconds=2)
    tl.song(nl.example("song"))
    if songs:
        tl.song(nl.example("song", seconds=24), at=3.0, crossfade=1.0)
    tl.title("Hello", shot=2)
    tl.layer(_png(tmp_path / "flare.png", (250, 250, 250)), 1.0, 1.0, name="flare")
    return tl


def _rt(n):
    return {"OTIO_SCHEMA": "RationalTime.1", "rate": 25.0, "value": float(n)}


def _track(doc, name):
    return next(t for t in doc["tracks"]["children"] if t["name"] == name)


def _edit(doc, how, tmp_path):
    """What an editor does that keeps niveuler's record in the file (Resolve keeps it)."""
    if how == "transition":
        _track(doc, "V1")["children"].insert(1, {"OTIO_SCHEMA": "Transition.1", "name": "x",
                                                  "transition_type": "SMPTE_Dissolve", "in_offset": _rt(10),
                                                  "out_offset": _rt(10), "metadata": {}})
    elif how == "relink":
        song = _track(doc, "A1 song")["children"][0]
        song["media_references"]["DEFAULT_MEDIA"]["target_url"] = nl.example("song", seconds=24).resolve().as_uri()
    elif how == "title":
        kids = _track(doc, "V3 titles")["children"]
        kids[0]["source_range"]["duration"] = _rt(kids[0]["source_range"]["duration"]["value"] + 25)   # 1 s later
    elif how == "layer":
        _track(doc, "V2 layer")["children"][0]["source_range"]["duration"] = _rt(50)                    # 2 s, not 1


@pytest.mark.parametrize("how", ["transition", "relink", "title", "layer"])
def test_an_otio_edited_after_export_is_read_as_edited(tmp_path, how):
    tl = _cut(tmp_path)
    path = tl.to_otio(tmp_path / "cut.otio")
    doc = json.loads(path.read_text())
    assert doc["metadata"]["niveuler_fingerprint"]
    title_at = _track(doc, "V3 titles")["children"][0]["source_range"]["duration"]["value"] / 25
    _edit(doc, how, tmp_path)
    path.write_text(json.dumps(doc))
    back = nl.Timeline.from_otio(path)
    assert not of(back.notes, "otio.unchanged") and of(back.notes, "otio.edited")
    if how == "transition":
        assert back.dissolves == {1: 0.8}           # 10 frames either side of the cut
    elif how == "relink":
        assert back.music.source == str(nl.example("song", seconds=24).resolve())
    elif how == "title":
        assert back.titles[0].at == pytest.approx(title_at + 1.0)
    # a layer is not read back from an editor's file, but the edit is no longer lost without a word


def test_an_unedited_otio_still_comes_back_whole(tmp_path):
    tl = _cut(tmp_path, songs=True)
    back = nl.Timeline.from_otio(tl.to_otio(tmp_path / "cut.otio"))
    assert of(back.notes, "otio.unchanged") and not of(back.notes, "otio.edited")
    assert back.layers == tl.layers and [s.at for s in back.songs] == [3.0]


def test_otio_ends_each_song_where_the_render_does(tmp_path):
    tl = _cut(tmp_path, songs=True)
    doc = json.loads(tl.to_otio(tmp_path / "cut.otio").read_text())
    first = _track(doc, "A1 song")["children"]
    assert len(first) == 1 and first[0]["source_range"]["duration"]["value"] == 100    # 3 s in + 1 s crossfade
    second = _track(doc, "A2 song")["children"]
    assert [x["source_range"]["duration"]["value"] for x in second] == [75, 75]          # from 3 s to the end, 6 s


def test_edl_writes_every_song_ending_where_the_render_does(tmp_path):
    tl = _cut(tmp_path, songs=True)
    text = tl.to_edl(tmp_path / "cut.edl").read_text()
    audio = [ln.split() for ln in text.splitlines() if ln[:3].isdigit() and ln.split()[2] == "A"]
    # the first song from the start to 3 s; then it is held there while the second dissolves in over 25 frames
    assert [(e[3], e[-2], e[-1]) for e in audio] == [("C", "01:00:00:00", "01:00:03:00"),
                                                     ("C", "01:00:03:00", "01:00:03:00"),
                                                     ("D", "01:00:03:00", "01:00:06:00")]
    assert audio[2][4] == "025" and audio[1][4] == audio[0][5]      # held where the first song's event ends
    assert not any(n.kind == "edl.left_out" and n.data.get("what") == "songs" for n in tl.notes)


def test_otio_dissolves_follow_timeline_dissolve(tmp_path):
    a, b = _png(tmp_path / "a.png", (200, 10, 10)), _png(tmp_path / "b.png", (10, 10, 200))

    def clip(p):
        return {"OTIO_SCHEMA": "Clip.2", "name": p.name,
                "source_range": {"OTIO_SCHEMA": "TimeRange.1", "start_time": _rt(0), "duration": _rt(25)},
                "media_references": {"DEFAULT_MEDIA": {"OTIO_SCHEMA": "ExternalReference.1",
                                                       "target_url": p.as_uri()}},
                "active_media_reference_key": "DEFAULT_MEDIA"}
    long = {"OTIO_SCHEMA": "Transition.1", "transition_type": "SMPTE_Dissolve", "in_offset": _rt(125),
            "out_offset": _rt(125)}
    doc = {"OTIO_SCHEMA": "Timeline.1", "tracks": {"OTIO_SCHEMA": "Stack.1", "children": [
        {"OTIO_SCHEMA": "Track.1", "kind": "Video", "children": [long, clip(a), long, clip(b), long]}]}}
    (tmp_path / "t.otio").write_text(json.dumps(doc))
    tl = nl.Timeline.from_otio(tmp_path / "t.otio")
    assert tl.dissolves == {1: 0.4}                  # 10 s asked, 0.4 of a 1 s shot kept; none before or after
    said = of(tl.notes, "otio.dissolve")[0]
    assert "cut 1's 10.00 s made 0.40 s" in said and "after the last shot" in said and "before the first" in said


@pytest.mark.skipif(sys.platform == "win32", reason="Windows refuses a file name with a line break, so no clip can carry one")
def test_an_edl_clip_name_cannot_write_an_event(tmp_path):
    name = "a\r\n002  EVIL     V     C        00:00:00:00 00:00:10:00 01:00:00:00 01:00:10:00\r\n* x.png"
    tl = nl.Timeline(size=(160, 90), fps=25)
    tl.add(_png(tmp_path / name, (0, 0, 0)), seconds=1)
    text = tl.to_edl(tmp_path / "cut.edl").read_bytes().decode()
    rows = text.split("\r\n")
    assert [ln[:3] for ln in rows if ln[:3].isdigit()] == ["001"]
    assert not any("\r" in ln or "\n" in ln for ln in rows)
    assert any(ln.startswith("* FROM CLIP NAME: a002  EVIL") for ln in rows)


def test_relative_otio_paths_are_the_files_own_folder_and_gated(tmp_path, monkeypatch):
    home = tmp_path / "project"
    home.mkdir()
    _png(home / "a.png", (90, 90, 90))
    clip = {"OTIO_SCHEMA": "Clip.2", "name": "a.png",
            "source_range": {"OTIO_SCHEMA": "TimeRange.1", "start_time": _rt(0), "duration": _rt(25)},
            "media_references": {"DEFAULT_MEDIA": {"OTIO_SCHEMA": "ExternalReference.1", "target_url": "a.png"}},
            "active_media_reference_key": "DEFAULT_MEDIA"}
    doc = {"OTIO_SCHEMA": "Timeline.1", "tracks": {"OTIO_SCHEMA": "Stack.1", "children": [
        {"OTIO_SCHEMA": "Track.1", "kind": "Video", "children": [clip]}]}}
    (home / "cut.otio").write_text(json.dumps(doc))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    _png(elsewhere / "a.png", (255, 0, 0))           # the working folder's a.png is never the one meant
    tl = nl.Timeline.from_otio(home / "cut.otio")
    assert tl.shots[0].source == str((home / "a.png").resolve())
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(elsewhere))
    with pytest.raises(nl.config.Refused, match="project"):     # the gate checks the path as resolved
        nl.Timeline.from_otio(home / "cut.otio", from_agent=True)
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(home))
    assert Path(nl.Timeline.from_otio(home / "cut.otio", from_agent=True).shots[0].source).parts[-2:] == ("project", "a.png")

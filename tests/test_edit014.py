# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Changing a cut once it is made (0.1.4): the edit verbs, what follows them, and tl.diff."""
import pytest

import niveuler as nl
from niveuler.notes import of

from .conftest import needs_ffmpeg


def _cut():
    """Four shots from the example media: photo, photo, clip, photo; each 2 s (the clip as long as it allows)."""
    ex = nl.example("folder")
    files = sorted(p for p in ex.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".mp4", ".mov"))
    photos = [p for p in files if p.suffix.lower() in (".jpg", ".jpeg", ".png")]
    clip = next(p for p in files if p.suffix.lower() in (".mp4", ".mov"))
    tl = nl.Timeline(size=(640, 360), fps=25)
    tl.add(photos[0], seconds=2).add(photos[1], seconds=2).add(clip, start=0.5, seconds=2).add(photos[0], seconds=2)
    return tl, photos, clip


pytestmark = needs_ffmpeg


def test_remove_closes_up_and_takes_what_sat_on_the_shot():
    tl, *_ = _cut()
    ids = [s.id for s in tl.shots]
    tl.title("Second", shot=2).title("Fourth", shot=4)
    tl.title("Loose", at=4.5, seconds=1.0)               # on shot 3's picture (4 to 6 s)
    tl.remove(2)
    assert [s.id for s in tl.shots] == [ids[0], ids[2], ids[3]] and tl.duration == pytest.approx(6.0)
    assert [(t.words, t.shot) for t in tl.titles if t.shot] == [("Fourth", 3)]
    loose = next(t for t in tl.titles if t.words == "Loose")
    assert loose.at == pytest.approx(2.5)                # moved up with its picture
    assert of(tl.notes, "edit.dropped") and "Second" in of(tl.notes, "edit.dropped")[0]
    assert tl.edits[-1].kind == "edit.remove" and tl.edits[-1].data["shots"] == [2]


def test_a_cut_keeps_at_least_one_shot_and_numbers_are_checked():
    tl, *_ = _cut()
    with pytest.raises(ValueError, match="every shot"):
        tl.remove(1, 2, 3, 4)
    for bad in (0, 5, True, 2.0, "2"):
        with pytest.raises(ValueError):
            tl.remove(bad)


def test_move_and_swap_carry_titles_and_keep_dissolves_with_their_shots():
    tl, *_ = _cut()
    ids = [s.id for s in tl.shots]
    tl.title("On three", shot=3)
    tl.dissolve([1], seconds=0.5)                        # cut 1, between shots 1 and 2
    tl.move(4, to=1)
    assert [s.id for s in tl.shots] == [ids[3], ids[0], ids[1], ids[2]]
    assert next(t for t in tl.titles if t.words == "On three").shot == 4
    assert tl.dissolves == {2: 0.5}                      # shots 1 and 2 still meet, now as cut 2
    tl.swap(2, 3)                                        # they no longer meet
    assert tl.dissolves == {} and of(tl.notes, "edit.dropped")


def test_trim_tightens_and_opens_within_the_clip():
    tl, _, clip = _cut()
    tl.trim(3, head=0.3, tail=0.2)
    s = tl.shots[2]
    assert (s.start, s.seconds) == (pytest.approx(0.8), pytest.approx(1.5)) and tl.duration == pytest.approx(7.5)
    tl.trim(3, head=-0.8)                                # back to the clip's first frame
    assert tl.shots[2].start == pytest.approx(0.0)
    with pytest.raises(ValueError, match="at most"):
        tl.trim(3, head=-0.1)                            # nothing before 0
    with pytest.raises(ValueError, match="long"):
        tl.trim(3, seconds=60)                           # past the clip's end
    tl.trim(1, seconds=3.5)                              # a still is as long as asked
    assert tl.shots[0].seconds == pytest.approx(3.5)
    with pytest.raises(ValueError, match="frame"):
        tl.trim(1, seconds=0.01)


def test_trim_moves_sounds_with_their_picture_and_drops_what_was_cut():
    tl, *_ = _cut()
    snd = nl.example("song")
    tl.cues = [nl.timeline.Cue(str(snd), at=0.5), nl.timeline.Cue(str(snd), at=1.9), nl.timeline.Cue(str(snd), at=3.0)]
    tl.trim(1, tail=0.5)                                 # shot 1 now 0 to 1.5 s: the hit at 1.9 s was on cut picture
    assert [round(c.at, 3) for c in tl.cues] == [0.5, 2.5]
    assert any("sat on removed picture" in n for n in of(tl.notes, "edit.dropped"))


def test_split_makes_two_shots_the_diff_can_name():
    tl, *_ = _cut()
    before = tl.copy()
    tl.split(3, at=0.8)
    a, b = tl.shots[2], tl.shots[3]
    assert (a.seconds, b.seconds, b.start) == (pytest.approx(0.8), pytest.approx(1.2), pytest.approx(1.3))
    assert b.id == f"{a.id}.2" and len(tl.shots) == 5
    d = before.diff(tl)
    assert set(d.table.change) == {"split", "trimmed"} and "split" in str(d)


def test_replace_keeps_the_place_and_insert_adds_one():
    tl, photos, clip = _cut()
    before = tl.copy()
    tl.title("Here", shot=2)
    tl.replace(2, clip, start=0.0)
    assert tl.shots[1].source == str(clip) and tl.shots[1].seconds == pytest.approx(2.0)
    assert tl.titles[0].shot == 2
    tl.insert(photos[1], before=1, seconds=1.0)
    assert len(tl.shots) == 5 and tl.titles[0].shot == 3 and tl.shots[0].source == str(photos[1])
    d = before.diff(tl)
    assert set(d.table.change) == {"replaced", "added", "title added"}


def test_edits_unsnap_a_snapped_cut_with_a_note():
    tl, *_ = _cut()
    tl.song(nl.example("song"))
    tl.snapped = "beat"
    tl.trim(2, tail=0.3)
    assert tl.snapped is None and of(tl.notes, "edit.unsnapped")


def test_diff_reads_like_notes_and_matches_by_id():
    tl, *_ = _cut()
    before = tl.copy()
    assert not before.diff(tl).changed and "no changes" in str(before.diff(tl))
    tl.remove(1).move(3, to=1).trim(1, tail=0.25)
    d = before.diff(tl)
    changes = list(d.table.change)
    assert "removed" in changes and "trimmed" in changes
    text = str(d)
    assert text.startswith("4 shots, 8.00 s -> 3 shots") and "removed: shot 1" in text
    assert d.to_dict()["changes"] and d.to_dict()["shots"] == [4, 3]


def test_ids_and_edits_survive_saving_and_loading(tmp_path):
    tl, *_ = _cut()
    tl.remove(2)
    back = nl.Timeline.load(tl.to_dict())
    assert [s.id for s in back.shots] == [s.id for s in tl.shots]
    assert [e.kind for e in back.edits] == ["edit.remove"]
    d = tl.to_dict()
    d["shots"][1]["id"] = d["shots"][0]["id"]
    with pytest.raises(ValueError, match="share an id"):
        nl.Timeline.load(d)
    d["shots"][1]["id"] = "../x y"
    with pytest.raises(ValueError, match="id must be"):
        nl.Timeline.load(d)
    old = tl.to_dict()
    for s in old["shots"]:
        del s["id"]                                      # a cut saved by 0.1.3
    assert len({s.id for s in nl.Timeline.load(old).shots}) == len(old["shots"])


def test_an_edited_cut_renders(tmp_path):
    tl, photos, clip = _cut()
    tl.title("Kept", shot=3)
    tl.remove(1).trim(2, tail=0.5).split(1, at=1.0).insert(photos[1], before=2, seconds=0.6)
    p = tl.plan(tmp_path / "edited.mp4", draft=True).apply()
    info = nl.picture.info(tmp_path / "edited.mp4")
    assert info["seconds"] == pytest.approx(tl.duration, abs=0.1) and p.applied


def test_an_agent_cut_is_gated_in_one_pass_before_any_file_opens(tmp_path, monkeypatch):
    """Every path an agent gives is checked first, together, and refused with one exception naming each (0.1.4)."""
    from niveuler import config, grade
    opened = []
    monkeypatch.setattr(grade, "read_cube", lambda p: opened.append(p))
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(nl.example("folder")))
    d = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=2).to_dict()
    d["shots"][0]["lut"] = str(tmp_path / "secret.cube")
    d["song"] = {"source": str(tmp_path / "song.wav"), "start": 0, "gain_db": 0}
    d["narration"] = [{"source": str(tmp_path / "voice.wav"), "at": 0, "start": 0, "seconds": None, "gain_db": 0}]
    with pytest.raises(config.Refused) as e:
        nl.Timeline.load(d, from_agent=True)
    words = str(e.value)
    assert "shot 1's LUT" in words and "the song" in words and "narration 1" in words and not opened
    assert isinstance(e.value, PermissionError) and isinstance(e.value, ValueError)   # old handlers still catch it


def test_versions_keep_their_lineage(tmp_path):
    tl, *_ = _cut()
    first = tl.save_version(tmp_path, "trip")
    assert first.name.startswith("trip_v001_") and tl.lineage["parent"] is None
    tl.trim(2, tail=0.5)
    second = tl.save_version(tmp_path)                  # the name stays with the cut
    assert second.name.startswith("trip_v002_") and tl.lineage["parent"] == first.name
    old = nl.Timeline.version(tmp_path, "trip", 1)
    assert set(old.diff(tl).table.change) == {"trimmed"}
    branch = nl.Timeline.version(tmp_path, "trip", 1).remove(4)
    third = branch.save_version(tmp_path)
    assert branch.lineage["parent"] == first.name and third.name.startswith("trip_v003_")
    v = nl.Timeline.versions(tmp_path)
    assert list(v.table.version) == [1, 2, 3] and list(v.table.parent)[1:] == [first.name, first.name]
    assert "3 version(s)" in str(v) and nl.Timeline.version(tmp_path, "trip").lineage["version"] == 3
    with pytest.raises(FileNotFoundError, match="not 9"):
        nl.Timeline.version(tmp_path, "trip", 9)
    for bad in ("../up", "a_v2", "", "x" * 65):
        with pytest.raises(ValueError):
            tl.save_version(tmp_path, bad)


def test_an_agent_proposes_edits_and_renders_a_draft(monkeypatch, tmp_path):
    from niveuler import tools
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(nl.example("folder")))
    folder = str(nl.example("folder"))
    found = tools.call("find", {"folder": folder})
    ids = [r["id"] for r in found["rows"] if r["kind"] in ("photo", "video")]
    cut = tools.call("propose_cut", {"folder": folder, "ids": ids, "seconds": 2})
    assert cut.get("kind") != "error", cut
    n = len(cut["timeline"]["shots"])
    out = tools.call("edit_cut", {"timeline": cut["timeline"], "changes": [
        {"verb": "trim", "shot": 1, "tail": 0.5}, {"verb": "move", "shot": n, "to": 1},
        {"verb": "insert", "id": ids[0], "before": 2, "seconds": 1.0}], "folder": folder})
    assert out.get("kind") != "error", out
    assert len(out["timeline"]["shots"]) == n + 1 and "trimmed" in out["changes"] and out["review"]
    for bad, says in (([{"verb": "explode"}], "verb"), ([{"verb": "trim", "shot": 1, "colour": 2}], "takes"),
                      ([{"verb": "move", "shot": 1}], "needs 'to'"), ([{"verb": "remove", "shots": [99]}], "no shot"),
                      ([{"verb": "insert", "id": ids[0]}], "folder")):
        err = tools.call("edit_cut", {"timeline": cut["timeline"], "changes": bad})
        assert err["kind"] == "error" and says in err["message"], (bad, err)
    monkeypatch.setattr(nl.cache, "root", lambda: tmp_path)
    draft = tools.call("render_draft", {"timeline": out["timeline"]})
    assert draft.get("kind") != "error", draft
    assert draft["draft"].startswith(str(tmp_path)) and draft["review"]["cuts"] is not None


def _words(path, rows):
    import pandas as pd

    from niveuler.speech import Transcript
    return Transcript(str(path), "x", "en", "test", True, pd.DataFrame(rows, columns=["start_s", "end_s", "text"]))


def test_cut_words_keeps_breath_and_names_removed_pauses():
    clip = nl.example("clip")                            # 6 s with sound; the words are made up, the times are real
    t = _words(clip, [(0.2, 0.5, "so"), (0.55, 0.9, "this"), (0.95, 1.3, "is"), (2.6, 2.9, "um"),
                      (3.0, 3.4, "the"), (3.45, 3.9, "hills"), (4.0, 4.5, "today")])
    p = t.pauses(0.5)
    assert list(p.after) == [2] and p.seconds[0] == pytest.approx(1.3)
    tl = nl.Timeline(size=(320, 180), fps=25).cut_words(t, keep=[(0, 2), (4, 6)])
    a, b = tl.shots
    assert a.start == pytest.approx(0.1) and a.seconds == pytest.approx(1.6)   # half the 0.2 s before; 0.4 s after
    assert b.start == pytest.approx(3.0 - 0.05) and b.voice                                # half the 0.1 s gap
    assert of(tl.notes, "edit.pause_removed") and "1.3 s after \"is\"" in tl.notes[-1]
    tight = nl.Timeline(size=(320, 180), fps=25).cut_words(t, keep=[(0, 2)], protect_pauses=False)
    assert tight.shots[0].start == pytest.approx(0.15) and tight.shots[0].seconds == pytest.approx(1.2)
    for bad in ([], [(2, 1)], [(0, 9)], [(3, 4), (0, 1)], [(0, 2), (2, 3)], [("a", 1)]):
        with pytest.raises(ValueError):
            nl.Timeline(size=(320, 180)).cut_words(t, keep=bad)
    with pytest.raises(ValueError, match="word transcript"):
        nl.Timeline(size=(320, 180)).cut_words(type(t)(str(clip), "x", "en", "m", False, t.segments), keep=[(0, 1)])

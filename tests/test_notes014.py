# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Notes as data (0.1.4): a note is still its words, and also a kind code can match."""
import copy
import json
import pickle

import numpy as np
import pytest

import niveuler as nl
from niveuler.notes import Note, kind_of, load, of, save, without


def test_a_note_is_its_words():
    n = Note("limited peaks by up to 1.2 dB to stay under -1 dBFS", "mix.limited", depth_db=1.2)
    assert n == "limited peaks by up to 1.2 dB to stay under -1 dBFS" and "dBFS" in n and isinstance(n, str)
    assert (n.kind, n.data) == ("mix.limited", {"depth_db": 1.2})
    assert json.dumps([n]) == json.dumps(["limited peaks by up to 1.2 dB to stay under -1 dBFS"])
    for c in (copy.copy(n), copy.deepcopy(n), pickle.loads(pickle.dumps(n))):  # noqa: S301 - our own bytes
        assert c.kind == "mix.limited" and c.data == {"depth_db": 1.2} and c == n


def test_kinds_are_matched_alone_or_by_family():
    ns = [Note("a", "mix.limited"), "plain words", Note("b", "mix.quiet"), Note("c", "title.kept")]
    assert of(ns, "mix.quiet") == ["b"] and of(ns, "mix.") == ["a", "b"] and of(ns, "note") == ["plain words"]
    assert without(ns, "mix.") == ["plain words", "c"] and kind_of("x") == "note"
    with pytest.raises(ValueError):
        Note("x", "")


def test_saved_notes_load_in_either_form():
    n = Note("held 2.0 dB under the target", "mix.held", held_db=2.0)
    assert save(n) == {"kind": "mix.held", "words": str(n), "data": {"held_db": 2.0}} and save("plain") == "plain"
    back = load(json.loads(json.dumps(save(n))))
    assert (back, back.kind, back.data) == (n, "mix.held", {"held_db": 2.0})
    assert load("a note from 0.1.3").kind == "note"
    for bad in [{"kind": "x"}, {"words": 3}, {"words": "x", "kind": 5}, {"words": "x", "data": []}]:
        with pytest.raises(ValueError):
            load(bad)


def test_the_mixer_writes_kinds_code_can_match():
    sr = 48000
    loud = (0.01 * np.random.default_rng(1).standard_normal(sr * 2)).astype(np.float32)[:, None]
    loud[::4800] = 0.99                                    # a quiet bed with sharp clicks: peaks far above loudness
    m = nl.sound.Mix(len(loud) / sr, sr=sr, layout="stereo")
    m.place(loud, 0.0, track="music")
    r = m.render(target_lufs=-6.0, ceiling_db=-1.0, ceiling_why=" (because)")
    assert of(r.notes, "mix.held", "mix.limited", "mix.quiet")
    lim = of(r.notes, "mix.limited")
    assert all(n.endswith(" (because)") and n.data["ceiling_db"] == -1.0 for n in lim)
    assert not (of(r.notes, "mix.held") and of(r.notes, "mix.quiet"))   # the quiet note replaces the held one


def test_a_saved_cut_keeps_its_notes_kinds(tmp_path):
    tl = nl.Timeline()
    tl.notes = [Note("the room was left out", "mix.room"), "plain"]
    tl._kept = list(tl.notes)
    back = nl.Timeline.load(tl.to_dict())
    assert [kind_of(n) for n in back.notes] == ["mix.room", "note"] and back.notes == ["the room was left out", "plain"]


# Plans carry their theme (0.1.4)
def test_a_plan_applied_later_renders_as_planned(tmp_path):
    lib = nl.scan(nl.example("folder"))
    tl = lib.nl.timeline(song=nl.example("song"), seconds=2)
    with nl.theme("broadcast", video_codec="h264"):         # -23 LUFS, planned here
        p = tl.plan(tmp_path / "cut.mp4")
    nl.set_theme("youtube")                                 # -14 LUFS by the time it is applied
    try:
        p.apply()
    finally:
        nl.set_theme()
    lufs = nl.audio.loudness(nl.audio.read(tmp_path / "cut.mp4"))["integrated_lufs"]
    assert abs(lufs - (-23.0)) < 1.0, lufs


def test_every_plan_keeps_the_theme_it_was_made_under():
    from niveuler.plan import Plan
    with nl.theme("broadcast"):
        p = Plan("x")
    assert p.theme.loudness == -23                      # the broadcast loudness, whatever is set now

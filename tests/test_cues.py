# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""0.1.3: sound effects placed on a cut, in the room (Timeline.sound)."""
import numpy as np
import pytest

import niveuler as nl
from niveuler import audio, layouts

from .conftest import needs_ffmpeg

pytestmark = needs_ffmpeg
SR = 48000


@pytest.fixture
def knock(tmp_path):
    x = np.zeros(SR, np.float32)
    x[12000:12600] = np.hanning(600) * 0.8                      # the hit is 0.25 s into the file
    f = tmp_path / "knock.wav"
    audio.write_plan(x, f).apply()
    return f


@pytest.fixture(autouse=True)
def _theme():
    nl.set_theme()
    yield
    nl.set_theme()


def test_a_knock_lands_on_time_behind_the_viewer(tmp_path, knock):
    nl.set_theme("cinema", loudness=None)
    tl = nl.Timeline(size=(320, 180))
    tl.add(nl.example("photo"), seconds=3).sound(knock, 1.5, pan="rear left", gain_db=0)
    out = tmp_path / "film.mov"
    tl.plan(out, overwrite=True).apply()
    x = audio.read(out, layout="5.1")
    lay = layouts.get("5.1")
    bl = np.abs(x[:, lay.index("BL")])
    assert abs(np.argmax(bl) / SR - 1.5) < 0.02                  # the hit, not the file's start
    loud = np.sqrt((x ** 2).mean(0))
    assert int(np.argmax(loud)) == lay.index("BL") and loud[lay.index("FR")] < loud[lay.index("BL")] / 10
    assert any(e["track"] == "effects" for e in tl.mixed.events.to_dict("records"))


def test_cues_save_and_load_and_refuse_bad_values(tmp_path, knock):
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=3)
    tl.sound(knock, 1.0, pan=([0, 1], [-90, 90]), licence="CC0").sound(knock, 2.0, align="start", seconds=0.5)
    back = nl.Timeline.load(tl.to_dict())
    assert [(c.at, c.pan, c.align, c.licence) for c in back.cues] == [(1.0, [[0, 1], [-90, 90]], "attack", "CC0"),
                                                                       (2.0, None, "start", None)]
    d = tl.to_dict()
    for bad in ({"pan": True}, {"pan": [[1, 0], [0, 0]]}, {"align": "middle"}, {"at": -1}, {"gain_db": 99},
                {"pan": "upstairs"}, {"licence": "x" * 600}, {"wobble": 1}):
        dd = {**d, "sounds": [{**d["sounds"][0], **bad}]}
        with pytest.raises((ValueError, TypeError, KeyError)):
            nl.Timeline.load(dd)
    with pytest.raises(FileNotFoundError):
        tl.sound(tmp_path / "nope.wav", 1.0)
    with pytest.raises(ValueError, match="align"):
        tl.sound(knock, 1.0, align="middle")


def test_an_agent_may_not_place_a_sound_outside_its_folders(tmp_path, knock, monkeypatch):
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=3).sound(knock, 1.0)
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(nl.example("folder")))   # not the test folders, this once
    d = tl.to_dict()
    d["shots"] = []
    with pytest.raises(PermissionError, match="may not use the sound"):
        nl.Timeline.load(d, from_agent=True)


def test_a_cut_with_only_effects_still_has_sound_and_effects_on_the_track(tmp_path, knock):
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=3).sound(knock, 1.0, gain_db=0)
    tl.effects("effects", "hall")
    out = tmp_path / "fx.mp4"
    nl.set_theme(loudness=None)
    tl.plan(out, overwrite=True).apply()
    x = audio.read(out)
    tail = np.abs(x[int(1.3 * SR):int(2.5 * SR)]).max()
    assert tail > 0.005                                           # the hall rings on after the knock
    assert "effects" in tl.mixed.stems


def test_volume_automation_dips_the_song_and_saves(tmp_path):
    nl.set_theme(loudness=None)
    tl = nl.Timeline(size=(320, 180)).song(nl.example("song")).add(nl.example("photo"), seconds=4)
    tl.volume("music", [1.0, 1.2, 2.8, 3.0], [0, -12, -12, 0])
    back = nl.Timeline.load(tl.to_dict())
    assert back.levels == {"music": [[1.0, 1.2, 2.8, 3.0], [0.0, -12.0, -12.0, 0.0]]}
    tl.plan(tmp_path / "v.mov", overwrite=True).apply()
    plain = nl.Timeline(size=(320, 180)).song(nl.example("song")).add(nl.example("photo"), seconds=4)
    plain.plan(tmp_path / "p.mov", overwrite=True).apply()
    a, b = audio.read(tmp_path / "v.mov"), audio.read(tmp_path / "p.mov")
    rms = lambda x, s, e: np.sqrt((x[int(s * SR):int(e * SR)] ** 2).mean())   # noqa: E731
    assert abs(20 * np.log10(rms(a, 1.5, 2.5) / rms(b, 1.5, 2.5)) + 12) < 0.5
    assert abs(20 * np.log10(rms(a, 0.2, 0.8) / rms(b, 0.2, 0.8))) < 0.5
    for bad in (("drums", [0], [0]), ("music", [1, 0], [0, 0]), ("music", [0], [99]), ("music", [0, 1], [0])):
        with pytest.raises(ValueError):
            tl.volume(*bad)
    assert not tl.volume("music").levels

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Layers (0.1.4): any number of sound tracks, several songs, picture layers and blend modes."""
import numpy as np
import pytest

import niveuler as nl
from niveuler import _render, audio

from .conftest import needs_ffmpeg

pytestmark = needs_ffmpeg
SR = audio.SR


def _tone(path, hz, seconds=1.0):
    t = np.arange(int(seconds * SR)) / SR
    audio.write_plan((0.2 * np.sin(2 * np.pi * hz * t)).astype(np.float32)[:, None], path).apply()
    return path


def _cut():
    return nl.Timeline(size=(320, 180), fps=25).add(nl.example("photo"), seconds=4)


def test_any_number_of_named_tracks_with_their_settings(tmp_path):
    a, b = _tone(tmp_path / "a.wav", 220), _tone(tmp_path / "b.wav", 880)
    tl = _cut().track("ambience", gain_db=-6, bus="beds").track("crowd", pan="rear left")
    tl.sound(a, 0.5, align="start", track="ambience").sound(b, 1.5, align="start")
    tl.sound(a, 2.0, align="start", track="crowd").sound(b, 2.5, align="start", track="audience")
    stems = _render.build_bus(tl).stems()
    assert {"beds", "effects", "crowd", "audience"} <= set(stems)
    tl.track("effects", mute=True)
    assert "effects" not in _render.build_bus(tl).stems()
    tl.track("ambience", solo=True)
    assert set(_render.build_bus(tl).stems()) == {"beds"}
    back = nl.Timeline.load(tl.to_dict())
    assert back.tracks == tl.tracks and [c.track for c in back.cues] == ["ambience", "effects", "crowd", "audience"]


def test_track_names_and_unknown_tracks_are_refused(tmp_path):
    a = _tone(tmp_path / "a.wav", 220)
    tl = _cut()
    for bad in ("Room", "room", "", "1st", "x" * 33, 5):
        with pytest.raises(ValueError):
            tl.track(bad)
    with pytest.raises(ValueError, match="tl.track"):
        tl.sound(a, 0.5, track="nowhere")
    with pytest.raises(ValueError, match="true or false"):
        tl.track("pads", mute="yes")
    tl.track("pads").volume("pads", [0, 1], [0, -6]).effects("pads", "small room")
    d = tl.to_dict()
    d["sounds"] = [{"source": str(a), "at": 0.5, "track": "ghost"}]
    with pytest.raises(ValueError, match="ghost"):
        nl.Timeline.load(d)


def test_a_track_pan_places_sounds_that_have_none(tmp_path):
    a = _tone(tmp_path / "a.wav", 440)
    tl = _cut().track("left side", pan="left")
    tl.sound(a, 0.5, align="start", track="left side")
    x = _render.build_bus(tl).stems()["left side"]
    assert np.abs(x[:, 0]).max() > 10 * np.abs(x[:, 1]).max()

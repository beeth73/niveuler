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


def _level(x, hz, a, b):
    seg = x[int(a * SR):int(b * SR)].mean(1)
    spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
    f = np.fft.rfftfreq(len(seg), 1 / SR)
    return float(spec[(f > hz - 15) & (f < hz + 15)].max())


def _chords(path, changes, seconds):
    """Chords struck again and again, changing at `changes`: harmony with no beat, as a slow piano piece has."""
    t = np.arange(int(seconds * SR)) / SR
    roots = [261.6, 349.2, 392.0, 293.7, 261.6]
    x = np.zeros_like(t)
    edges = [0.0, *changes, seconds]
    for k, (a, b) in enumerate(zip(edges, edges[1:])):
        for s in np.arange(a, b, 1.25):
            m = (t >= s) & (t < b)
            for ratio in (1.0, 1.26, 1.5):
                x[m] += np.sin(2 * np.pi * roots[k % 5] * ratio * t[m]) * np.exp(-2.5 * (t[m] - s))
    audio.write_plan((0.1 * x).astype(np.float32)[:, None], path).apply()
    return path


def test_several_songs_crossfade_one_into_the_next(tmp_path):
    a, b = _tone(tmp_path / "a.wav", 220, 10), _tone(tmp_path / "b.wav", 330, 10)
    tl = nl.Timeline(size=(320, 180), fps=25).add(nl.example("photo"), seconds=4).add(nl.example("photo"), seconds=4)
    tl.song(a).song(b, at=4.0, crossfade=1.0)
    x = _render.build_bus(tl).stems()["music"]
    assert _level(x, 220, 1, 3) > 20 * _level(x, 330, 1, 3)           # the first song alone
    assert _level(x, 330, 5.5, 7) > 20 * _level(x, 220, 5.5, 7)       # the second alone, after the fade
    assert _level(x, 220, 4.3, 4.7) > 0 and _level(x, 330, 4.3, 4.7) > 0   # both, crossfading
    back = nl.Timeline.load(tl.to_dict())
    assert [(s.at, s.fade) for s in back.songs] == [(4.0, 1.0)]
    tl.trim(1, tail=1.0)                                               # the second song moves with its picture
    assert tl.songs[0].at == pytest.approx(3.0)
    with pytest.raises(ValueError, match="first one"):
        nl.Timeline(size=(320, 180)).song(b, at=2.0)
    with pytest.raises(ValueError, match="give at"):
        tl.song(b, crossfade=2.0)
    with pytest.raises(ValueError, match="already"):
        tl.song(b, at=3.0)


def test_a_song_comes_in_on_the_harmony(tmp_path):
    first = _chords(tmp_path / "first.wav", [5.0, 10.0, 15.0], 20.0)
    second = _tone(tmp_path / "second.wav", 330, 12)
    tl = nl.Timeline(size=(320, 180), fps=25).add(nl.example("photo"), seconds=16)
    tl.song(first).song(second, at=8.0, crossfade=2.0, on="harmony")
    said = [n for n in tl.notes if n.kind == "song.entry"]
    assert said and "centred" in said[0], said
    assert abs(tl.songs[0].at + 1.0 - 10.0) < 0.3                      # its crossfade centred on the change at 10 s
    with pytest.raises(ValueError, match="on is one of"):
        tl.song(second, at=12.0, on="moon")


def test_further_songs_are_gated_for_agents(tmp_path, monkeypatch):
    a, b = _tone(tmp_path / "a.wav", 220, 3), _tone(tmp_path / "b.wav", 330, 3)
    d = _cut().song(a).song(b, at=2.0).to_dict()
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(nl.example("folder")))
    with pytest.raises(nl.config.Refused, match="song 2"):
        nl.Timeline.load(d, from_agent=True)

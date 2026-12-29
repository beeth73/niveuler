# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Five small faults an independent audit found (audit, 0.1.4)."""
import os

import numpy as np
import pytest

import niveuler as nl
from niveuler import _cadence, _shotcache, audio, critique, text

from .conftest import needs_ffmpeg
from .test_ending014 import SR, I, _song


@pytest.fixture(autouse=True)
def _reset_theme():
    nl.set_theme()
    yield
    nl.set_theme()


@needs_ffmpeg
def test_a_lone_tone_has_no_cadence_and_the_cut_is_left_alone(tmp_path):
    p = tmp_path / "sine.wav"
    t = np.arange(12 * SR) / SR
    audio.write_plan((0.2 * np.sin(2 * np.pi * 440 * t)).astype(np.float32), p, sr=SR).apply()
    assert _cadence.cadences(p, [4.0, 6.0]) == []
    tl = nl.Timeline(size=(160, 90), fps=25).add(nl.example("photo"), seconds=4.0).song(p)
    tl.end()
    assert tl.ending is None and tl.duration == 4.0 and len(tl.shots) == 1
    assert any(getattr(n, "kind", "") == "end.none" for n in tl.notes)


@needs_ffmpeg
def test_a_held_tonic_chord_never_arrives(tmp_path):
    p = _song(tmp_path / "held.wav", [I] * 8)                   # a clear key, but the harmony never changes
    assert _cadence.cadences(p, [4.0, 6.0, 8.0]) == []


def test_nudging_a_cut_keeps_the_film_length():
    tl = nl.Timeline(size=(160, 90), fps=25)
    for s in (1.0, 1.013, 1.0, 1.0):
        tl.add(nl.example("photo"), seconds=s)
    last_starts = sum(s.seconds for s in tl.shots[:3])
    tl.nudge(2, frames=1)
    assert tl.duration == pytest.approx(4.013, abs=1e-9)
    assert sum(s.seconds for s in tl.shots[:3]) == pytest.approx(last_starts, abs=1e-9)


def test_a_title_box_follows_the_theme():
    before = text.title_box("Sa", (160, 90), {})
    nl.set_theme(safe_area=(0.45, 0.0, 0.0, 0.0))                # titles now keep to the lower half
    after = text.title_box("Sa", (160, 90), {})
    assert after != before and after[1] >= 40


def test_same_calls_the_lowest_match_the_worst():
    said = str(critique.Same("a.mp4", "b.mp4", False, (10, 10), 20.0, 1.0, (None, None), (None, None)))
    assert "worst frame match 20.0 dB" in said and "closest" not in said


def test_a_same_size_edit_with_the_same_time_is_a_new_piece(tmp_path):
    f = tmp_path / "a.bin"
    for where in (0, -1):                                       # the first megabyte, then the last
        data = bytearray(3 * (1 << 20))
        f.write_bytes(data)
        os.utime(f, ns=(10**18, 10**18))
        key = _shotcache.fingerprint(["-i", str(f)], [], [])
        data[where] = 1
        f.write_bytes(data)
        os.utime(f, ns=(10**18, 10**18))                        # a coarse clock: the time did not move
        assert key != _shotcache.fingerprint(["-i", str(f)], [], [])


def test_trim_spares_a_piece_another_render_has_just_used(tmp_path, monkeypatch):
    d = _shotcache.folder()
    d.mkdir(parents=True, exist_ok=True)
    old, fresh = d / ("0" * 32 + ".mkv"), d / ("1" * 32 + ".mkv")
    for p in (old, fresh):
        p.write_bytes(b"x" * 1000)
        os.utime(p, (1000, 1000))
    assert _shotcache.find(fresh.stem) == fresh                 # another render finds it, and has not read it yet
    monkeypatch.setenv("NIVEULER_SHOT_CACHE_GB", str(1 / 1e9))
    assert _shotcache.trim() == 1000
    assert fresh.exists() and not old.exists()

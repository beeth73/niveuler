# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Titles with restraint, part of the minimum viable #10 (0.1.5): proposed on a held note, off the peak, in the
frame's emptiest third; placed only when asked."""
import subprocess

import numpy as np
import pytest
from PIL import Image

import niveuler as nl
from niveuler import _titles

from .conftest import needs_ffmpeg


def test_the_emptiest_third_is_found():
    g = np.zeros((90, 160), np.float32)
    rng = np.random.default_rng(0)
    g[:30] = rng.uniform(0, 255, (30, 160))                       # busy top
    g[60:] = rng.uniform(0, 255, (30, 160))                       # busy bottom
    assert _titles.emptiest(g)[0] == "center"


def test_a_title_goes_where_the_picture_is_empty(tmp_path):
    im = np.zeros((180, 320, 3), np.uint8)
    im[:120] = np.random.default_rng(1).integers(0, 255, (120, 320, 3))   # detail above, plain ground below
    p = tmp_path / "sky.png"
    Image.fromarray(im).save(p)
    tl = nl.Timeline(size=(320, 180), fps=25)
    tl.add(str(p), seconds=5.0)
    s = tl.title_spot(2.0)
    assert s["position"] == "lower-third" and "emptiest" in s["why"] and tl.titles == []


@needs_ffmpeg
def test_a_title_waits_for_the_held_note_off_the_peak(tmp_path):
    song = tmp_path / "s.wav"
    # four seconds of quick loud clicks, then four of one held quieter tone, then loud clicks again
    sr = 48000
    t = np.arange(sr * 12) / sr
    clicks = (np.sin(2 * np.pi * 60 * t) * ((t * 8) % 1 < 0.05)) * 0.9
    x = np.where((t >= 4) & (t < 8), 0.2 * np.sin(2 * np.pi * 220 * t), clicks).astype(np.float32)
    subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-", str(song)],
                   input=x.tobytes(), check=True)
    tl = nl.Timeline(size=(320, 180), fps=25)
    for _ in range(4):
        tl.add(nl.example("photo"), seconds=3.0)
    tl.song(str(song))
    s = tl.title_spot(2.0)
    assert 3.5 <= s["at"] <= 6.0 and "holds" in s["why"]
    tl.title_spot(2.0, words="Evening")
    assert tl.titles[0].words == "Evening" and tl.titles[0].at == pytest.approx(s["at"])

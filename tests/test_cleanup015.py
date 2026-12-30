# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Sound cleanup with no model, part of the minimum viable #10 (0.1.5): steady noise and wind taken down by FFmpeg's
own filters, and `nl.dsp.removed` shows what went, so a cleanup that ate the voice is heard, not trusted."""
import numpy as np

import niveuler as nl
from niveuler import dsp

from .conftest import needs_ffmpeg

pytestmark = needs_ffmpeg
SR = 48000


def _tone_in_hiss(seed=3):
    rng = np.random.default_rng(seed)
    t = np.arange(SR * 3) / SR
    tone = 0.3 * np.sin(2 * np.pi * 440 * t) * (t % 1.0 < 0.6)       # a voice-like on and off
    hiss = rng.normal(0, 0.02, len(t))
    x = (tone + hiss).astype(np.float32)
    return np.stack([x, x], 1), np.stack([tone, tone], 1).astype(np.float32)


def _floor_db(x):
    b = SR // 20
    n = len(x) // b
    e = (x[: n * b, 0].reshape(n, b) ** 2).mean(1)
    return 10 * np.log10(np.percentile(e, 10) + 1e-20)


def test_denoise_lowers_the_hiss_between_sounds():
    x, _ = _tone_in_hiss()
    y = dsp.apply(x, [dsp.denoise()])
    assert _floor_db(y) < _floor_db(x) - 6


def test_denoise_keeps_the_sound_itself():
    x, clean = _tone_in_hiss()
    y = dsp.apply(x, [dsp.denoise()])
    on = slice(int(0.1 * SR), int(0.5 * SR))
    assert abs(20 * np.log10(np.abs(y[on, 0]).max() / np.abs(clean[on, 0]).max())) < 1.0


def test_wind_takes_out_the_rumble():
    rng = np.random.default_rng(1)
    t = np.arange(SR * 2) / SR
    rumble = np.convolve(rng.normal(0, 1, len(t)), np.ones(400) / 400, mode="same") * 3   # low, gusty
    x = np.stack([rumble, rumble], 1).astype(np.float32)
    y = dsp.apply(x, [dsp.wind()])
    assert np.sqrt((y ** 2).mean()) < 0.5 * np.sqrt((x ** 2).mean())


def test_named_cleanups_and_what_they_removed():
    x, _ = _tone_in_hiss()
    assert "denoise" in nl.dsp.describe() and "wind" in nl.dsp.describe()
    r = dsp.removed(x, "denoise")
    assert 0 < r.share < 0.2 and "denoise" in str(r)

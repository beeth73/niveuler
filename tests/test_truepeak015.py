# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""True peak sees between the samples (0.1.5; second outside review, 30 Dec 2026: "verify the oversampling").

A tone at a quarter of the sample rate, a quarter cycle off, has every sample at 0.707 of its crest: a sample meter
reads 3 dB low. Both meters niveuler uses must find the crest: its own (4x oversampled, which drives the limiter)
and FFmpeg's ebur128 (which measures). Measured 31 Dec 2026: truth -6.02 dBTP, niveuler -5.92, ebur128 -5.4; both
read slightly high, the safe side for a limiter."""
import numpy as np

from niveuler import audio, sound

from .conftest import needs_ffmpeg

SR = 48000
TRUTH = 20 * np.log10(0.5)                       # -6.02 dBTP


def _hidden_peak():
    t = np.arange(SR * 2)
    x = np.sin(2 * np.pi * (SR / 4) * t / SR + np.pi / 4).astype(np.float32) * np.float32(0.5)
    return np.stack([x, x], 1)


def test_niveulers_own_meter_finds_the_peak_between_samples():
    x = _hidden_peak()
    assert 20 * np.log10(np.abs(x).max()) < TRUTH - 2.9          # the samples alone miss 3 dB
    tp = 20 * np.log10(sound.true_peaks(x).max())
    assert TRUTH - 0.2 <= tp <= TRUTH + 0.3


@needs_ffmpeg
def test_ffmpegs_meter_finds_it_too_and_never_reads_low():
    tp = audio.loudness(_hidden_peak())["true_peak_db"]
    assert TRUTH - 0.2 <= tp <= TRUTH + 1.0

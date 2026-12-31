# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Denoising must take the noise and leave a held note alone (#19): a 55 Hz drone with harmonics and an organ-like
chord with a slow tremulant, synthesised here, each under white noise. Every partial stays within 1 dB of what
went in while the noise between the partials falls."""
import numpy as np
import pytest

from niveuler import audio, dsp

SR = 48_000
DRONE = [55.0 * k for k in range(1, 7)]                       # Hz: the fundamental and five harmonics
CHORD = [f * k for f in (261.63, 329.63, 392.00) for k in (1, 2, 3)]
TREMULANT = 3.0                                               # Hz


def _sound(partials: list, levels: list, tremulant: float = 0.0) -> tuple:
    t = np.arange(8 * SR) / SR
    tone = sum(a * np.sin(2 * np.pi * f * t + i) for i, (f, a) in enumerate(zip(partials, levels, strict=True)))
    if tremulant:
        tone = tone * (1 + 0.2 * np.sin(2 * np.pi * tremulant * t))
    noise = np.random.default_rng(19).normal(0, 10 ** (-50 / 20), len(t))
    return (tone + noise).astype(np.float32)[:, None], partials


def drone() -> tuple:
    return _sound(DRONE, [0.1 / k for k in range(1, 7)])


def chord() -> tuple:
    return _sound(CHORD, [0.06 / k for _ in range(3) for k in range(1, 4)], TREMULANT)


def _levels(x: np.ndarray, partials: list) -> tuple:
    """Each partial's level and the noise between the partials, in dB, over the middle six seconds."""
    y = np.asarray(x, np.float64)[SR:7 * SR, 0]
    power = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2
    f = np.fft.rfftfreq(len(y), 1 / SR)
    near = [np.abs(f - p) <= TREMULANT + 1 for p in partials]     # a partial and the tremulant's sidebands
    between = (f > 20) & (f < 12_000) & ~np.any([np.abs(f - p) <= 8 for p in partials], axis=0)
    return (np.array([10 * np.log10(power[n].sum()) for n in near]),
            float(10 * np.log10(power[between].sum())))


def _keeps_the_tone(before: np.ndarray, after: np.ndarray, partials: list) -> None:
    assert after.shape == before.shape
    tone0, noise0 = _levels(before, partials)
    tone1, noise1 = _levels(after, partials)
    change = {f"{p:g} Hz": round(float(d), 2) for p, d in zip(partials, tone1 - tone0, strict=True)}
    assert np.abs(tone1 - tone0).max() <= 1.0, f"a tone moved by more than 1 dB: {change}"
    assert noise0 - noise1 >= 3.0, f"the noise fell by only {noise0 - noise1:.1f} dB"


@pytest.mark.parametrize("make", [drone, chord])
def test_denoise_keeps_a_held_tone(make):
    x, partials = make()
    _keeps_the_tone(x, dsp.apply(x, [dsp.denoise()]), partials)


@pytest.mark.parametrize("make", [drone, chord])
def test_archive_cleanup_keeps_a_held_tone_with_the_low_end_kept(make):
    x, partials = make()
    _keeps_the_tone(x, audio.clean(x, rumble=None).audio, partials)


@pytest.mark.parametrize("make", [drone, chord])
def test_archive_cleanup_as_it_comes_keeps_a_held_tone(make):
    x, partials = make()
    _keeps_the_tone(x, audio.clean(x).audio, partials)

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""A changing tempo followed (0.1.4): sections at two tempi, a laya that speeds up, rubato; a steady song unchanged."""
import numpy as np
import pytest

from niveuler import audio, sound

from .conftest import needs_ffmpeg

SR = 22050


def _clicks(path, bpm_at, dur):
    """A click on every beat of a tempo that changes as `bpm_at(t)` says; returns the true beat times."""
    y, t, times = np.zeros(int(dur * SR)), 0.0, []
    k = np.arange(int(0.05 * SR))
    click = 0.5 * np.sin(2 * np.pi * 1000 * k / SR) * np.exp(-k / (0.01 * SR))
    while t < dur - 0.2:
        i = int(t * SR)
        y[i:i + len(k)] += click[:len(y) - i]
        times.append(t)
        t += 60 / bpm_at(t)
    audio.write_plan(y.astype(np.float32), path, sr=SR).apply()
    return np.array(times)


CASES = {
    "sections": (lambda t: 100 if t < 16 else 132, 32),            # a verse at 100, a chorus at 132
    "laya speeding up": (lambda t: 80 + 60 * t / 40, 40),          # vilambit towards drut, 80 to 140 BPM
    "rubato": (lambda t: 100 + 12 * np.sin(2 * np.pi * t / 12), 36),
    "steady": (lambda t: 120, 30),
}


@needs_ffmpeg
@pytest.mark.slow
@pytest.mark.parametrize("name", list(CASES))
def test_beats_follow_a_changing_tempo(tmp_path, name):
    f, dur = CASES[name]
    truth = _clicks(tmp_path / "t.wav", f, dur)
    m = sound.analyze(tmp_path / "t.wav")
    b = np.array(m.beats)
    hit = np.mean([np.min(np.abs(b - t)) < 0.07 for t in truth[2:-2]])
    assert hit >= 0.95, f"{name}: {hit:.2f} of beats found"
    assert abs(len(b) - len(truth)) <= 2                            # neither doubled nor halved anywhere
    if name == "steady":
        assert m.tempo_range is None and abs(m.bpm - 120) < 1
    else:
        assert m.tempo_range is not None and "the beats follow it" in str(m)


def test_a_per_frame_period_bends_the_tracker():
    fps = sound.FPS
    n = int(20 * fps)
    oe = np.zeros(n)
    t, beats = 0.0, []
    while t < 19.5:
        oe[int(t * fps)] = 1.0
        beats.append(int(t * fps))
        t += 60 / (90 if t < 10 else 135)
    per = np.where(np.arange(n) < 10 * fps, 60 * fps / 90, 60 * fps / 135)
    got = sound._beats(oe, per, tight=60)
    assert sum(min(abs(g - b) for g in got) <= 1 for b in beats[1:-1]) >= len(beats) - 3
    assert sound._local_period([(4.0, 120.0, 0.9), (8.0, 121.0, 0.9)], n) is None    # jitter is no tempo change

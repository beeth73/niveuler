# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Time that follows the voice (0.1.4): sung lines found, so a cut lands only on a line's landing."""
import numpy as np
import pytest

from niveuler import _follow, audio

from .conftest import needs_ffmpeg

SR = 22050
DUR = 20
TRUTH = [(1.2, 4.0), (5.1, 8.7), (10.0, 11.4), (13.0, 17.5)]


def _parts():
    rng = np.random.default_rng(0)
    secs = np.arange(DUR * SR) / SR
    drone = 0.05 * sum(np.sin(2 * np.pi * 130.8 * k * secs) / k for k in range(1, 6)) + 0.03 * np.sin(2 * np.pi * 196 * secs)
    clicks = np.zeros_like(secs)
    for b in np.arange(0, DUR, 0.5):                               # a tabla-like stroke on every beat
        i, n = int(b * SR), int(0.03 * SR)
        clicks[i:i + n] += 0.3 * rng.standard_normal(n) * np.exp(-np.arange(n) / (0.005 * SR))
    voice = np.zeros_like(secs)
    for a, b in TRUTH:                                              # sung lines: moving notes with vibrato
        m = (secs >= a) & (secs < b)
        tt = secs[m] - a
        f0 = 330 * 2 ** (np.round(4 * np.sin(2 * np.pi * 0.7 * tt)) / 12) * (1 + 0.01 * np.sin(2 * np.pi * 6 * tt))
        ph = 2 * np.pi * np.cumsum(f0) / SR
        env = np.minimum(1, np.minimum(tt / 0.05, (b - a - tt) / 0.08))
        voice[m] = 0.15 * env * sum(np.sin(k * ph) * 0.7 ** k for k in range(1, 6))
    return voice, drone, clicks


def _write(tmp_path, x):
    p = tmp_path / "s.wav"
    audio.write_plan(x.astype(np.float32), p, sr=SR, overwrite=True).apply()
    return p


@needs_ffmpeg
@pytest.mark.parametrize("bed", ["strokes", "drone and strokes"])
def test_sung_lines_are_found_over_strokes_and_a_drone(tmp_path, bed):
    voice, drone, clicks = _parts()
    found, conf = _follow.lines(_write(tmp_path, voice + clicks + (drone if bed != "strokes" else 0)))
    assert len(found) == len(TRUTH)
    for (a, b), (ta, tb) in zip(found, TRUTH):
        assert abs(a - ta) < 0.2 and abs(b - tb) < 0.2
    assert conf > (0.8 if bed == "strokes" else 0.2)                # over a drone it is less sure, and says so


@needs_ffmpeg
@pytest.mark.parametrize("bed", ["strokes", "drone"])
def test_no_voice_no_lines(tmp_path, bed):
    _, drone, clicks = _parts()
    assert _follow.lines(_write(tmp_path, clicks + (drone if bed == "drone" else 0))) == ([], 0.0)


def test_the_grid_keeps_only_points_a_voice_allows():
    grid = [0.5, 1.0, 2.0, 3.5, 4.5, 6.0, 9.0]
    got = _follow.follow(grid, [(1.2, 4.0), (5.1, 8.7)])
    assert got == [0.5, 1.0, 4.0, 4.5, 8.7, 9.0]                    # nothing inside a line; each landing added
    assert _follow.inside(2.0, [(1.2, 4.0)]) and not _follow.inside(4.0, [(1.2, 4.0)])


@needs_ffmpeg
def test_analyze_follows_the_voice_and_snap_never_cuts_a_line(tmp_path):
    import niveuler as nl
    from niveuler import sound
    voice, drone, clicks = _parts()
    p = _write(tmp_path, voice + clicks)
    plain = sound.analyze(p)
    m = sound.analyze(p, follow="voice")
    assert len(m.lines) == len(TRUTH) and m.voice_confidence > 0.8 and "lines" in m.to_dict()
    assert any(_follow.inside(b, m.lines) for b in plain.beats)               # the plain grid cuts into lines
    assert not any(_follow.inside(b, m.lines) for b in m.beats + m.bars + m.phrases)
    assert all(any(abs(b - e) < 1e-3 for b in m.bars) for _, e in m.lines)    # each landing offered
    assert sound.analyze(p, follow="voice").lines == m.lines                  # cached
    tl = nl.Timeline(size=(160, 90), fps=25)
    for s in (2.6, 3.0, 2.5, 3.4):
        tl.add(nl.example("photo"), seconds=s)
    tl.song(p).snap("bar", follow="voice")
    assert not any(_follow.inside(c, m.lines) for c in tl.cuts())
    with pytest.raises(ValueError, match="voice"):
        sound.analyze(p, follow="drums")


@needs_ffmpeg
def test_a_held_note_on_a_noisy_record_is_not_ended_halfway(tmp_path):
    # Gene heard cuts inside Caruso's held notes in the Indo-Gothic film: the 1902 record's surface noise made a
    # note with vibrato fall just under the starting test halfway through, and the line was ended there
    rng = np.random.default_rng(3)
    secs = np.arange(10 * SR) / SR
    m = (secs >= 2.0) & (secs < 8.0)
    tt = secs[m] - 2.0
    ph = 2 * np.pi * np.cumsum(330 * (1 + 0.012 * np.sin(2 * np.pi * 6 * tt))) / SR
    voice = np.zeros_like(secs)
    voice[m] = 0.15 * np.minimum(1, np.minimum(tt / 0.05, (6.0 - tt) / 0.08)) * sum(np.sin(k * ph) * 0.7 ** k for k in range(1, 6))
    hiss = rng.standard_normal(len(secs)) * np.where(secs < 5.0, 0.004, 0.03)   # the surface noise rises at 5 s
    spans, _ = _follow.lines(_write(tmp_path, voice + hiss))
    assert any(a <= 2.3 and b >= 7.6 for a, b in spans), spans        # one line to the note's real end
    assert not _follow.inside(5.5, [(0.0, 0.0)]) and _follow.inside(5.5, spans)

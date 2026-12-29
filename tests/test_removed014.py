# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Cleanups show what they took away (0.1.4), measured on drones, harmonium, breaths, consonants and applause."""
import numpy as np
import pytest

from niveuler import dsp

from .conftest import needs_ffmpeg

SR = 48000
secs = np.arange(4 * SR) / SR
RNG = np.random.default_rng(3)


def _voice():
    v = np.zeros_like(secs)
    for s in (0.3, 1.5, 2.7):
        m = (secs > s) & (secs < s + 0.8)
        v[m] = 0.1 * np.sin(2 * np.pi * 180 * secs[m]) * (1 + 0.5 * np.sin(2 * np.pi * 5 * secs[m]))
    return v


def _sounds():
    drone = sum(np.sin(2 * np.pi * 110 * k * secs) / k for k in range(1, 9)) * 0.03          # a tanpura-like drone
    harm = np.zeros_like(secs)
    for s in (0.2, 1.4, 2.6):                                                               # reedy harmonium chords
        m = (secs > s) & (secs < s + 1.0)
        harm[m] = 0.05 * np.sign(np.sin(2 * np.pi * 220 * secs[m]))
    breaths = _voice()
    for s in (1.15, 2.35):                                                                  # quiet breaths between lines
        m = (secs > s) & (secs < s + 0.25)
        breaths[m] = 0.0008 * RNG.standard_normal(m.sum())
    cons = _voice()
    for s in (0.5, 1.7, 2.9):                                                               # sharp consonants
        m = (secs > s) & (secs < s + 0.04)
        cons[m] += 0.08 * RNG.standard_normal(m.sum())
    applause = 0.05 * RNG.standard_normal(len(secs)) * (RNG.random(len(secs)) < 0.3)
    return {"drone": drone, "harmonium": harm, "breaths": breaths, "consonants": cons, "applause": applause}


@needs_ffmpeg
@pytest.mark.parametrize("name", ["drone", "harmonium", "breaths", "consonants", "applause"])
def test_the_removed_sound_is_before_minus_after(name):
    x = _sounds()[name].astype(np.float32)
    for fx in ("noise gate", "voice clarity"):
        r = dsp.removed(x, fx)
        y = dsp.apply(x, fx)
        g = 10 ** (-r.gain_db / 20)
        assert np.allclose(r.audio[:, 0], x - g * y[:, 0], atol=1e-5)                       # exactly what changed
        assert 0 <= r.share <= 1 and r.audio.shape == (len(x), 1)
        assert fx in str(r) and r.to_dict()["what"] == fx


@needs_ffmpeg
def test_a_gate_keeps_held_music_and_a_voice_setting_reshapes_a_drone():
    s = _sounds()
    for name in ("drone", "harmonium", "applause"):
        assert dsp.removed(s[name], "noise gate").share < 0.01                              # held sound is never gated
    drone = dsp.removed(s["drone"], "voice clarity")
    assert drone.share > 0.3 and drone.spans == [(0.0, 4.0)]                                # heard, and said, all through
    assert "took away" in str(drone) and "0.00-4.00 s" in str(drone)


@needs_ffmpeg
def test_a_gate_on_quiet_breaths_shows_them_in_the_removed_sound():
    x = _voice()
    for s in (1.15, 2.35):
        m = (secs > s) & (secs < s + 0.25)
        x[m] = 0.0005 * RNG.standard_normal(m.sum())
    r = dsp.removed(x, dsp.gate(-30, ratio=20, release_ms=50))
    assert any(a < 1.25 < b for a, b in r.spans) and any(a < 2.45 < b for a, b in r.spans)
    assert not any(a < 0.6 < b for a, b in r.spans)                                         # the voice itself is kept


@needs_ffmpeg
def test_the_removed_sound_is_written_unclipped(tmp_path):
    r = dsp.removed(_sounds()["drone"], "voice clarity")
    out = tmp_path / "removed.wav"
    r.plan(out).apply()
    assert out.stat().st_size > 0


@needs_ffmpeg
def test_a_timeline_shows_what_its_track_effects_took_away(tmp_path):
    import niveuler as nl
    from niveuler import audio
    voice = tmp_path / "v.wav"
    audio.write_plan(_sounds()["breaths"].astype(np.float32), voice, sr=SR).apply()
    tl = nl.Timeline(size=(160, 90), fps=25)
    tl.add(nl.example("photo"), seconds=4)
    tl.narrate(voice, at=0)
    tl.track("dialogue", effects=["voice clarity"])
    r = tl.removed("dialogue")
    assert 0 < r.share < 1 and "dialogue" in str(r)
    with pytest.raises(ValueError):
        tl.removed("nonsense")

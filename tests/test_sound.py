# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import json

import numpy as np
import pytest

import niveuler as nl
from niveuler import audio, sound
from niveuler.plan import PlanRefused

from .conftest import needs_ffmpeg

pytestmark = needs_ffmpeg
SR = audio.SR


def click_track(seconds=40.0, bpm=120.0, drop_at=20.0, seed=0):
    """Clicks on every beat (louder on each bar's first beat), a quiet pad, and a loud noisy layer from drop_at."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    y = np.zeros(n, np.float32)
    spb = 60 / bpm
    click = (np.sin(2 * np.pi * 1500 * np.arange(int(0.03 * SR)) / SR) * np.exp(-np.arange(int(0.03 * SR)) / 200)).astype(np.float32)
    for k, t in enumerate(np.arange(0, seconds, spb)):
        i = int(t * SR)
        amp = 0.9 if k % 4 == 0 else 0.45
        y[i:i + len(click)] += amp * click[: n - i]
    t = np.arange(n) / SR
    y += 0.03 * np.sin(2 * np.pi * 220 * t).astype(np.float32)
    loud = t >= drop_at
    # steady noise: a swell at the beat rate would put a competing onset before every click
    y[loud] += (0.15 * rng.standard_normal(loud.sum())).astype(np.float32)
    y[loud] += 0.2 * np.sin(2 * np.pi * 55 * t[loud]).astype(np.float32)
    return np.clip(y, -1, 1)


@pytest.fixture
def song(tmp_path):
    p = tmp_path / "song.wav"
    audio.write_plan(click_track(), p).apply()
    return p


def test_read_write_round_trip_and_shapes(song):
    x = audio.read(song)
    assert x.dtype == np.float32 and x.shape[1] == 2 and abs(len(x) / SR - 40.0) < 0.05
    part = audio.read(song, start=10, dur=2.5)
    assert abs(len(part) / SR - 2.5) < 0.01
    with pytest.raises(ValueError, match="must be shaped"):
        audio.as_stereo(np.zeros((10, 3)))


def test_memory_guard_refuses_before_allocating(song, monkeypatch):
    monkeypatch.setattr(audio, "MAX_BYTES", 1000)
    with pytest.raises(audio.TooBig, match="limit"):
        audio.read(song)
    with pytest.raises(audio.TooBig):
        sound.Mix(10.0)


def test_loudness_matches_the_standard_meter(song):
    L = audio.loudness(audio.read(song))
    assert -40 < L["integrated_lufs"] < -5 and L["true_peak_db"] < 3  # the test signal clips at 0 dBFS
    assert L["true_peak_db"] >= audio.peak_db(audio.read(song)) - 0.1  # true peak is never below sample peak
    assert audio.loudness(np.zeros((SR, 2), np.float32))["integrated_lufs"] is None


def test_analyze_tempo_beats_bars(song):
    m = sound.analyze(song)
    assert m.bpm == pytest.approx(120, abs=1.5)
    d = np.diff(m.beats)
    assert np.median(d) == pytest.approx(0.5, abs=0.02)
    assert len(m.beats) == pytest.approx(80, abs=4)
    assert m.bars and np.median(np.diff(m.bars)) == pytest.approx(2.0, abs=0.05)
    # the accented clicks fall on 0, 2, 4 ... s, so bar starts should sit on even seconds
    assert np.mean([abs(b - round(b / 2) * 2) < 0.05 for b in m.bars]) > 0.8


def test_beats_are_on_time_not_early(song):
    m = sound.analyze(song)
    err = [b - round(b * 2) / 2 for b in m.beats]  # true beats are every 0.5 s from 0
    assert abs(float(np.median(err))) < 0.03, f"median beat error {np.median(err) * 1000:.0f} ms"


def test_analyze_finds_the_drop_and_a_phrase_change(song):
    m = sound.analyze(song)
    assert any(abs(t - 20.0) < 0.3 for t in m.drops), m.drops
    assert any(abs(t - 20.0) < 2.1 for t in m.phrases), m.phrases
    assert m.snap(19.8, to="bar") in m.bars
    json.dumps(m.to_dict())
    assert "BPM" in str(m)


def test_analysis_is_cached_by_content(song):
    first = sound.analyze(song)
    again = sound.analyze(song)
    assert again.cached and not first.cached and again.beats == first.beats


def test_mix_places_with_curves_and_hits_the_target(song, tmp_path):
    x = audio.read(song, dur=10)
    mix = sound.Mix(12.0)
    ev = mix.place(x, 1.0, curve=([0, 5, 10], [-20, -6, 0]), fade_out=0.5, label="song", source="song.wav",
                   licence="test")
    assert ev["curve"] and ev["at_s"] == 1.0
    assert np.abs(mix.bus[: SR // 2]).max() == 0  # nothing before the clip
    early = np.abs(mix.bus[int(1.5 * SR):int(2.5 * SR)]).mean()
    late = np.abs(mix.bus[int(9.5 * SR):int(10.5 * SR)]).mean()
    assert late > early * 3  # the rise is real
    out = mix.render(target_lufs=-14)
    lufs = out.loudness["integrated_lufs"]
    held = any("below the target" in n for n in out.notes)
    assert (lufs == pytest.approx(-14, abs=0.6)) or (held and lufs < -14)
    assert audio.peak_db(out.audio) <= -0.99
    json.dumps(out.to_dict())
    p = out.write_plan(tmp_path / "mix.wav").apply()
    assert p.applied and abs(len(audio.read(tmp_path / "mix.wav")) / SR - 12.0) < 0.01


def test_mix_refuses_clips_outside_and_trims_overhang():
    mix = sound.Mix(2.0)
    with pytest.raises(ValueError, match="does not overlap"):
        mix.place(np.ones((SR, 2), np.float32), 5.0)
    mix.place(np.ones((SR * 3, 2), np.float32) * 0.1, -0.5)  # starts before 0, ends after 2 s
    assert len(mix.bus) == 2 * SR and np.allclose(mix.bus[0], 0.1)


def test_mix_never_writes_into_originals(song):
    nl.scan(song.parent, probe=False)
    out = sound.Mix(1.0).render()
    with pytest.raises(PlanRefused, match="holds originals"):
        out.write_plan(song.parent / "mix.wav").apply()


def test_unlicensed_sources_are_called_out():
    mix = sound.Mix(2.0)
    mix.place(np.ones((SR // 2, 2), np.float32) * 0.1, 0.5, source="whoosh.wav")
    assert "no licence recorded" in str(mix.render())


def test_silence_has_no_beats_and_says_so(tmp_path):
    """Review finding 10: silence came back as 120 BPM with a full beat grid."""
    p = tmp_path / "quiet.wav"
    audio.write_plan(np.zeros((SR * 20, 2), np.float32), p).apply()
    m = sound.analyze(p)
    assert m.beats == [] and m.bars == [] and m.bpm == 0
    text = str(m)
    assert "no beat found" in text and "none found s" not in text
    noise = tmp_path / "hiss.wav"
    rng = np.random.default_rng(1)
    audio.write_plan((rng.standard_normal((SR * 20, 2)) * 0.01).astype(np.float32), noise).apply()
    assert sound.analyze(noise).beats == []                     # steady hiss has no pulse either


def test_loudness_shortfall_is_measured_after_limiting():
    """Review finding 11: the note promised the target even when the limiter left the mix quieter."""
    rng = np.random.default_rng(2)
    t = np.arange(SR * 10) / SR
    x = (0.02 * rng.standard_normal(len(t)))[:, None].repeat(2, 1).astype(np.float32)
    x[:: SR // 4] = 0.99                                        # sharp peaks, quiet body: needs heavy limiting
    mix = sound.Mix(10.0)
    mix.place(x, 0.0, label="peaky", source="peaky.wav", licence="test")
    out = mix.render(target_lufs=-9)
    got = out.loudness["integrated_lufs"]
    if got < -9 - 0.5:
        assert any("below the target" in n and f"{got:.1f}" in n for n in out.notes), out.notes


def test_snapping_to_a_song_without_beats_keeps_the_cuts_and_says_why(tmp_path):
    p = tmp_path / "quiet.wav"
    audio.write_plan(np.zeros((SR * 20, 2), np.float32), p).apply()
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=2).add(nl.example("photo"), seconds=3).song(p)
    tl.snap("beat")
    assert [s.seconds for s in tl.shots] == [2, 3] and any("no steady beat" in n for n in tl.notes)

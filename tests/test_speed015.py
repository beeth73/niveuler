# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Speed, reverse and freeze, part of the minimum viable #10 (0.1.5): a shot played faster, slower or backwards, or a
frame held; its own sound muted with a note rather than shifted in pitch; never a performance unasked."""
import subprocess

import numpy as np
import pytest

import niveuler as nl

from .conftest import needs_ffmpeg

pytestmark = needs_ffmpeg


@pytest.fixture
def counter(tmp_path):
    """Ten seconds whose brightness rises with time, so a frame says which second it came from."""
    p = tmp_path / "ramp.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "color=black:size=64x36:rate=25:duration=10,geq=lum='min(255,T*25)':cb=128:cr=128",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=10", "-shortest",
                    "-c:v", "mpeg4", "-q:v", "2", "-c:a", "aac", str(p)], check=True)
    return p


def _lum(film, t):
    out = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(film), "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    return float(np.frombuffer(out, np.uint8).mean())


def _film(tl, tmp_path, name="f.mp4"):
    out = tmp_path / name
    tl.plan(out, draft=True).apply()
    return out


def test_double_speed_reaches_twice_as_far_into_the_clip(counter, tmp_path):
    tl = nl.Timeline(size=(64, 36), fps=25)
    tl.add(str(counter), start=0, seconds=4)
    tl.speed(1, 2.0)
    assert tl.shots[0].seconds == 4 and tl.shots[0].speed == 2.0
    f = _film(tl, tmp_path)
    assert _lum(f, 3.5) == pytest.approx(7 * 25, abs=20)             # second 7 of the source at 3.5 s


def test_reverse_plays_backwards(counter, tmp_path):
    tl = nl.Timeline(size=(64, 36), fps=25)
    tl.add(str(counter), start=2, seconds=4)
    tl.speed(1, 1.0, reverse=True)
    f = _film(tl, tmp_path)
    assert _lum(f, 0.2) > _lum(f, 3.5) + 50                           # brightest first


def test_freeze_holds_one_frame_and_the_critic_leaves_it(counter, tmp_path):
    tl = nl.Timeline(size=(64, 36), fps=25)
    tl.add(str(counter), start=0, seconds=6)
    tl.freeze(1, at=2.0, seconds=2.0)
    assert len(tl.shots) == 3 and tl.shots[1].freeze and tl.shots[1].seconds == 2.0
    assert tl.duration == pytest.approx(8.0)
    f = _film(tl, tmp_path)
    assert abs(_lum(f, 2.3) - _lum(f, 3.7)) < 4                       # the same frame
    assert _lum(f, 4.5) > _lum(f, 2.3) + 5                            # and moving again after
    kinds = " ".join(tl.review().issues.kind)
    assert "freeze" not in kinds and "jump cut" not in kinds


def test_changed_speed_mutes_the_clips_sound_with_a_note(counter, tmp_path):
    tl = nl.Timeline(size=(64, 36), fps=25)
    tl.add(str(counter), start=0, seconds=3)
    tl.speed(1, 0.5)
    _film(tl, tmp_path)
    assert any("speed" in n and "sound" in n for n in tl.notes)


def test_a_performance_is_not_sped_up_unasked(counter):
    tl = nl.Timeline(size=(64, 36), fps=25)
    tl.add(str(counter), start=0, seconds=3, voice=True)
    with pytest.raises(ValueError, match="performance"):
        tl.speed(1, 1.5)
    tl.speed(1, 1.5, performance=True)
    assert tl.shots[0].speed == 1.5


def test_speed_needs_enough_clip_and_a_sane_factor(counter):
    tl = nl.Timeline(size=(64, 36), fps=25)
    tl.add(str(counter), start=5, seconds=4)
    with pytest.raises(ValueError, match="clip"):
        tl.speed(1, 2.0)                                              # 8 s of source from 5 s: only 5 there
    with pytest.raises(ValueError, match="from"):
        tl.speed(1, 50)


def test_speed_survives_save_and_load(counter, tmp_path):
    tl = nl.Timeline(size=(64, 36), fps=25)
    tl.add(str(counter), start=0, seconds=3)
    tl.speed(1, 0.5, reverse=True)
    p = tl.save(tmp_path / "cut.json")
    back = nl.Timeline.load(p)
    assert back.shots[0].speed == 0.5 and back.shots[0].reverse


@needs_ffmpeg
def test_a_ramp_shows_the_clip_at_its_mean_speed_and_pitch_kept_sound_plays(tmp_path):
    from niveuler import audio
    tl = nl.Timeline(size=(160, 90), fps=25)
    tl.add(nl.example("clip"), start=0.0, seconds=2.0)
    tl.speed(1, 1.0, to=2.0)
    assert tl.shots[0].speed_to == 2.0
    out = _film(tl, tmp_path)
    assert 1.9 < audio.duration(out) < 2.2
    with pytest.raises(ValueError, match="pitch kept"):
        tl.speed(1, 1.0, to=2.0, sound="pitch kept")
    tl2 = nl.Timeline(size=(160, 90), fps=25)
    tl2.add(nl.example("clip"), start=0.0, seconds=2.0)
    tl2.speed(1, 1.5, sound="pitch kept")
    out2 = _film(tl2, tmp_path, "g.mp4")
    x = audio.read(out2)
    assert float(abs(x).max()) > 0.01 and any("pitch kept" in str(n) for n in tl2.notes)
    back = nl.Timeline.load(tl2.save(tmp_path / "c.json"))
    assert back.shots[0].keep_pitch and back.shots[0].speed == 1.5


@needs_ffmpeg
def test_pitch_kept_sound_stays_at_its_note(tmp_path, counter):
    from niveuler import audio
    tl = nl.Timeline(size=(160, 90), fps=25)
    tl.add(str(counter), start=0.5, seconds=2.0)
    tl.speed(1, 2.0, sound="pitch kept")
    x = audio.read(_film(tl, tmp_path), channels=1)[:, 0]
    spec = np.abs(np.fft.rfft(x[48000 // 4: 48000 * 7 // 4]))
    peak = np.fft.rfftfreq(len(x[48000 // 4: 48000 * 7 // 4]), 1 / 48000)[int(spec.argmax())]
    assert abs(peak - 440) < 5                                       # 2x faster, still an A, not 880 Hz

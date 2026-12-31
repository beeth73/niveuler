# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Sync by waveform and multicam, the minimum viable #7 (0.1.5): recordings of one moment found and lined up by
their shared sound, what does not match reported rather than guessed, and angles cut over one unedited sound."""
import subprocess

import numpy as np
import pytest

import niveuler as nl

from .conftest import needs_ffmpeg

pytestmark = needs_ffmpeg
SR = 48000


def _bursts(path, seconds=14.0, seed=7):
    """Sound with irregular bursts (no repeating pattern, so only one offset fits)."""
    rng = np.random.default_rng(seed)
    x = np.zeros(int(seconds * SR), np.float32)
    t = 0.2
    while t < seconds - 0.5:
        n = int(rng.uniform(0.05, 0.4) * SR)
        i = int(t * SR)
        x[i:i + n] = rng.normal(0, 0.3, n).astype(np.float32)[: len(x[i:i + n])]
        t += rng.uniform(0.25, 1.3)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", str(path)],
                   input=x.tobytes(), check=True)
    return path


def _camera(sound, out, start, seconds, colour):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color={colour}:size=160x90:rate=25",
                    "-ss", str(start), "-t", str(seconds), "-i", str(sound), "-t", str(seconds),
                    "-map", "0:v", "-map", "1:a", "-c:v", "mpeg4", "-c:a", "aac", str(out)], check=True)
    return out


@pytest.fixture
def shoot(tmp_path):
    rec = tmp_path / "audio"
    cams = tmp_path / "video"
    rec.mkdir(), cams.mkdir()
    full = _bursts(rec / "recorder.wav")
    other = _bursts(rec / "elsewhere.wav", seed=99)                # a recording of something else
    a = _camera(full, cams / "wide.mp4", 0.0, 12.0, "red")
    b = _camera(full, cams / "close.mp4", 3.0, 9.0, "blue")
    c = _camera(_bursts(tmp_path / "x.wav", seed=5), cams / "stranger.mp4", 0.0, 8.0, "green")
    return {"rec": rec, "cams": cams, "full": full, "other": other, "wide": a, "close": b, "stranger": c}


def test_offset_finds_where_one_recording_starts_in_another(shoot):
    from niveuler import _sync
    off, conf = _sync.offset(shoot["full"], shoot["close"])
    assert off == pytest.approx(3.0, abs=0.02) and conf >= _sync.MIN_CONFIDENCE


def test_an_offset_between_frames_is_found_to_the_hundredth(shoot, tmp_path):
    from niveuler import _sync
    c = _camera(shoot["full"], tmp_path / "odd.mp4", 1.37, 6.0, "red")
    assert _sync.offset(shoot["full"], c)[0] == pytest.approx(1.37, abs=0.02)


def test_sync_matches_cameras_to_the_recorder_and_reports_the_rest(shoot):
    r = nl.sync(shoot["cams"], shoot["rec"])
    got = {row.video: (row.audio, row.offset_s) for row in r.itertuples()}
    assert got["wide.mp4"][0] == "recorder.wav" and got["wide.mp4"][1] == pytest.approx(0.0, abs=0.02)
    assert got["close.mp4"][0] == "recorder.wav" and got["close.mp4"][1] == pytest.approx(3.0, abs=0.02)
    assert "stranger.mp4" in r.attrs["unmatched"]["videos"]
    assert "elsewhere.wav" in r.attrs["unmatched"]["audio"]


def test_multicam_cuts_angles_over_one_unedited_sound(shoot):
    tl = nl.multicam([shoot["wide"], shoot["close"]], sound=shoot["full"], every=2.0, size=(160, 90))
    sources = [s.source for s in tl.shots]
    assert str(shoot["wide"]) in sources and str(shoot["close"]) in sources
    assert all(not s.sound for s in tl.shots)                      # the angles' own sound is not used
    assert tl.music is not None and tl.music.source == str(shoot["full"])
    assert tl.music.start == pytest.approx(3.0, abs=0.05)          # from where both angles run
    starts = [0.0] + tl.cuts()
    for T, s in zip(starts, tl.shots):                             # each angle at the same moment of the sound
        lag = 3.0 if s.source == str(shoot["close"]) else 0.0
        assert s.start == pytest.approx(3.0 + T - lag, abs=0.06)


def test_multicam_refuses_an_angle_of_something_else(shoot):
    with pytest.raises(ValueError, match="could not be synced"):
        nl.multicam([shoot["wide"], shoot["stranger"]], every=2.0, size=(160, 90))

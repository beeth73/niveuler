# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Correcting a transfer's speed (#19): the tone search on sound made in numpy, the plan on a real file."""
import numpy as np
import pytest

from niveuler import archive

SR = archive.TONE_SR


def _hum(hz, seconds=10, noise=0.02):
    t = np.arange(seconds * SR) / SR
    return 0.3 * np.sin(2 * np.pi * hz * t) + noise * np.random.default_rng(0).standard_normal(len(t))


@pytest.mark.parametrize("hz, expected", [(51.2, 50.0), (58.9, 60.0), (446.3, 440.0)])
def test_the_reference_is_measured(hz, expected):
    assert abs(archive.find_tone(_hum(hz), SR, expected) - hz) < 0.05


def test_noise_is_not_a_tone():
    with pytest.raises(ValueError, match="no clear tone"):
        archive.find_tone(np.random.default_rng(1).standard_normal(10 * SR), SR, 440.0)


def test_the_plan_corrects_and_records(tmp_path):
    import niveuler as nl
    from niveuler import audio
    src = tmp_path / "reel.wav"
    audio.write_plan(np.stack([_hum(51.2, 5, 0.0)] * 2, axis=1).astype(np.float32), src, sr=SR).apply()
    plan = archive.pitch(src, tmp_path / "out.wav", expected=50, measured=51.2)
    assert not (tmp_path / "out.wav").exists()
    done = plan.apply()
    got = audio.read(tmp_path / "out.wav", sr=SR, channels=1)[:, 0]
    assert len(got) / SR == pytest.approx(5 * 51.2 / 50, abs=0.02)
    assert abs(archive.find_tone(got, SR, 50.0) - 50.0) < 0.05
    m = nl.Manifest("cut")
    m.add_restoration(done.check)
    assert "51.20 Hz" in m.restorations[0]["done"][0]


def test_what_cannot_be_right_is_refused(tmp_path):
    src = tmp_path / "a.wav"
    src.write_bytes(b"x")
    with pytest.raises(ValueError, match="wav or .flac"):
        archive.pitch(src, tmp_path / "o.mp3", expected=50, measured=51)
    with pytest.raises(ValueError, match="more than twice"):
        archive.pitch(src, tmp_path / "o.wav", expected=440, measured=50)

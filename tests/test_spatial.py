# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""0.1.3: Ambisonics and binaural sound (D72)."""
import wave

import numpy as np
import pytest

import niveuler as nl
from niveuler import layouts, spatial

SR = 48000


def noise(seconds=1.0, seed=0):
    return (np.random.default_rng(seed).standard_normal(int(seconds * SR)) * 0.1).astype(np.float32)


def ears(x, angle):
    h = spatial.head_response(angle)
    return np.convolve(x, h[:, 0])[: len(x)], np.convolve(x, h[:, 1])[: len(x)]


def band_db(a, b, lo, hi):
    f = np.fft.rfftfreq(len(a), 1 / SR)
    m = (f > lo) & (f < hi)
    A, B = np.abs(np.fft.rfft(a))[m], np.abs(np.fft.rfft(b))[m]
    return 10 * np.log10((A ** 2).sum() / (B ** 2).sum())


def lag_ms(a, b):
    c = np.correlate(a[:12000], b[:12000], "full")
    return (np.argmax(c) - 11999) / SR * 1000


def test_ambix_channels_point_where_the_sound_is():
    n = noise()
    rms = lambda a: np.sqrt((a ** 2).mean(0))                   # noqa: E731
    W, Y, Z, X = rms(spatial.encode(n, 0))
    assert np.isclose(X, W) and Y < 1e-6 and Z < 1e-6                # ahead: all in X
    W, Y, Z, X = rms(spatial.encode(n, -90))
    assert np.isclose(Y, W) and X < 1e-6                             # AmbiX: hard left (-90) is all +Y
    assert spatial.encode(n, "left")[:, 1] @ n > 0         # "left" is the front-left speaker, -30
    assert spatial.encode(n, "right")[:, 1] @ n < 0
    W, Y, Z, X = rms(spatial.encode(n, 0, elevation=90))
    assert np.isclose(Z, W, atol=1e-5) and X < 1e-5                  # overhead: all in Z


def test_speaker_mix_round_trips_to_the_right_speaker():
    x = np.zeros((SR, 4), np.float32)
    x[:, 2] = noise()                                                # quad's back left
    q = spatial.decode(spatial.ambisonics(x, "quad"), "quad")
    loud = np.sqrt((q ** 2).mean(0))
    assert int(np.argmax(loud)) == 2 and loud[2] > 2 * loud[1]
    lfe = np.zeros((SR, 6), np.float32)
    lfe[:, 3] = noise()
    assert np.abs(spatial.ambisonics(lfe, "5.1")).max() == 0         # no LFE in the field


def test_binaural_cues_match_the_spherical_head():
    n = noise()
    L, R = ears(n, -90)
    assert 0.6 < -lag_ms(L, R) < 0.75                               # Woodworth: about 0.66 ms at 90 degrees
    assert band_db(L, R, 3000, 8000) > 8 and abs(band_db(L, R, 20, 300)) < 2   # shadow in the treble only
    L, R = ears(n, 0)
    assert abs(band_db(L, R, 20, 8000)) < 0.1 and abs(lag_ms(L, R)) < 0.05
    L2, R2 = ears(n, 30)
    assert band_db(R2, L2, 3000, 8000) > 3                           # mirror image on the right


def test_binaural_of_a_51_mix(tmp_path):
    x = np.zeros((SR, 6), np.float32)
    x[:, 4] = noise()                                                # rear left
    x[:, 3] = noise(seed=5)                                          # LFE: left out
    b = spatial.binaural(x, "5.1")
    assert b.shape == (SR, 2)
    assert band_db(b[:, 0], b[:, 1], 3000, 8000) > 6
    c = np.zeros((SR, 6), np.float32)
    c[:, 2] = noise()
    ref = layouts.fold_down(c)
    got = spatial.binaural(c, "5.1")
    assert abs(10 * np.log10((got ** 2).mean() / (ref ** 2).mean())) < 1.0    # a centre sound at the fold's level
    nl.audio.write_plan(b, tmp_path / "ears.wav").apply()
    assert nl.audio.read(tmp_path / "ears.wav").shape[1] == 2


def test_ambix_file_has_four_unlabelled_channels(tmp_path):
    a = spatial.ambisonics(np.stack([noise(seed=i) for i in range(6)], 1), "5.1")
    f = tmp_path / "field.wav"
    spatial.write_ambix_plan(a, f).apply()
    with wave.open(str(f)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (4, 3, SR)
        raw = np.frombuffer(w.readframes(100), np.uint8).reshape(-1, 3)
    back = (raw[:, 0].astype(np.int32) | raw[:, 1].astype(np.int32) << 8 | raw[:, 2].astype(np.int32) << 16)
    back = np.where(back >= 2 ** 23, back - 2 ** 24, back) / 2 ** 23
    assert np.allclose(back.reshape(-1, 4), np.clip(a[:100], -1, 1), atol=1e-6)
    assert f.read_bytes()[20:22] == b"\x01\x00"                     # plain PCM: no channel mask, no speaker names
    with pytest.raises(ValueError, match="four channels"):
        spatial.write_ambix_plan(np.zeros((10, 2)), f)
    with pytest.raises(ValueError, match=".wav"):
        spatial.write_ambix_plan(a, tmp_path / "f.flac")

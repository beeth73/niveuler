# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""audio.clean (0.1.4): the crackle and hiss come off an old record, the music stays, and what came off is kept."""
import numpy as np
import pytest

from niveuler import audio

from .conftest import needs_ffmpeg

SR = 48000


def _record(seconds=6.0, seed=1):
    """A held note with vibrato, as on an old 78, under hiss and a crackle every few hundred milliseconds."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * SR)) / SR
    ph = 2 * np.pi * np.cumsum(330 * (1 + 0.01 * np.sin(2 * np.pi * 5.5 * t))) / SR
    sung = (t % 1.5) < 1.0                                   # a note a second long, then half a second of record
    env = np.convolve(sung.astype(float), np.ones(480) / 480, mode="same")
    note = 0.25 * sum(np.sin(k * ph) * 0.6 ** k for k in range(1, 6)) * env
    hiss = rng.standard_normal(len(t)) * 0.02
    crackle = np.zeros(len(t))
    for at in rng.integers(0, len(t) - 20, int(seconds * 4)):
        crackle[at:at + 6] += rng.choice([-1, 1]) * 0.5 * np.exp(-np.arange(6) / 2)
    x = note + hiss + crackle
    return np.stack([x, x], axis=1).astype(np.float32), np.stack([note, note], axis=1).astype(np.float32)


@needs_ffmpeg
def test_clean_takes_off_hiss_and_clicks_and_keeps_the_note():
    x, note = _record()
    c = audio.clean(x)
    assert c.floor[1] < c.floor[0] - 6, str(c)                       # the hiss is well down
    assert c.clicks[1] < c.clicks[0] / 3, str(c)                     # most crackles mended
    s = np.arange(len(x)) / SR % 1.5
    sung, quiet = (s > 0.1) & (s < 0.9), s > 1.05
    a, b = c.audio[sung, 0], note[sung, 0]
    assert np.corrcoef(a, b)[0, 1] > 0.97                             # the note is the note
    assert abs(20 * np.log10(np.sqrt((a ** 2).mean() / (b ** 2).mean()))) < 0.5      # at its own level
    rms = lambda y: float(np.sqrt((y[quiet, 0] ** 2).mean()))         # noqa: E731
    assert rms(c.audio) < rms(x) / 2                                  # the hiss between notes, well down
    assert np.allclose(c.audio + c.removed, x, atol=1e-6)            # what came off is kept, to the sample
    assert c.tonal < 0.05 and not c.notes                             # what came off is noise, not music
    assert c.to_dict()["kind"] == "cleaned" and "the hiss" in str(c)


@needs_ffmpeg
def test_clean_says_when_there_is_little_to_take_off():
    _, note = _record()
    c = audio.clean(note)
    assert any(getattr(n, "kind", "") == "audio.clean_little" for n in c.notes), str(c)


@pytest.mark.parametrize("kw", [{"amount": 0}, {"amount": 2}, {"amount": True}, {"rumble": 5}, {"rumble": "low"}])
def test_bad_cleaning_is_refused(kw):
    with pytest.raises(ValueError):
        audio.clean(np.zeros((SR, 2), np.float32), **kw)


@needs_ffmpeg
def test_clean_says_when_music_went_with_the_noise():
    # what came off is measured against what stayed: here a third of the note is taken away on purpose
    x, note = _record()
    c = audio.clean(x)
    took = c.removed + 0.3 * c.audio
    assert audio._music_in(took, c.audio, SR) > 0.05 > audio._music_in(c.removed, c.audio, SR)


@needs_ffmpeg
def test_the_rumble_filter_takes_only_the_rumble():
    # found in review: a two-pole high-pass turned the phase of the bass, so `removed` held a sixth of a 110 Hz
    # note and the "took music" note fired on music with a low end. The high-pass is now zero-phase
    t = np.arange(SR * 4) / SR
    x = 0.3 * np.sin(2 * np.pi * 110 * t) + 0.2 * np.sin(2 * np.pi * 220 * t) + 0.3 * np.sin(2 * np.pi * 20 * t)
    x = np.stack([x, x], 1).astype(np.float32)
    c = audio.clean(x)
    mid = slice(SR, 3 * SR)
    assert c.tonal < 0.05 and not [n for n in c.notes if n.kind == "audio.clean_took_music"], str(c)
    spec = np.abs(np.fft.rfft(c.removed[mid, 0]))
    f = np.fft.rfftfreq(len(c.removed[mid, 0]), 1 / SR)
    at = lambda hz: spec[np.argmin(np.abs(f - hz))]                  # noqa: E731
    assert at(20) > 20 * at(110)                                      # the 20 Hz rumble came off, the bass did not


@needs_ffmpeg
def test_the_end_of_a_cleaned_record_is_not_cut_to_silence():
    # found in review: the cleaned sound came back a click window short and was padded with zeros, so the last
    # 25 ms of a record that ends on a note fell to digital silence: a click the cleaner made
    x, _ = _record(seconds=3.0)
    t = np.arange(len(x)) / SR
    x = (x + 0.2 * np.sin(2 * np.pi * 330 * t)[:, None]).astype(np.float32)   # still sounding at the very end
    c = audio.clean(x)
    tail = np.abs(c.audio[-2400:, 0])
    assert (tail == 0).sum() < 10 and tail[-480:].mean() > 0.05


@needs_ffmpeg
def test_a_failed_trial_never_picks_the_strongest_setting(monkeypatch):
    # found in review: a trial run that failed counted as "nothing taken", so the strongest noise floor was chosen
    from niveuler import _ff
    real = _ff.run

    def fail_afftdn(cmd, **kw):
        if any("afftdn" in str(a) for a in cmd) and len(kw.get("input", b"")) < 11 * SR * 8:
            class R:
                returncode, stdout, stderr = 1, b"", b"no"
            return R()
        return real(cmd, **kw)
    monkeypatch.setattr(_ff, "run", fail_afftdn)
    x, _ = _record()
    assert audio._noise_setting(x, SR, 12.0, 0.5) == -70.0

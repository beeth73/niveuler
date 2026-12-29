# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Endings (0.1.4): tl.end(on="cadence") cuts to black where the music resolves, the music ringing on."""
import numpy as np
import pytest

import niveuler as nl
from niveuler import _cadence, audio

from .conftest import needs_ffmpeg

SR = 44100
I, IV, V, VI = [0, 4, 7], [5, 9, 12], [7, 11, 14], [9, 12, 16]


def _note(f, d):
    t = np.arange(int(d * SR)) / SR
    return sum(np.sin(2 * np.pi * f * k * t) * 0.6 ** k for k in range(1, 5)) * np.exp(-3 * t)


def _song(path, prog, root=261.63):
    """Struck piano-like chords on every beat at 120 BPM, one chord a 2 s bar, the bass on the root."""
    y = np.zeros(int(len(prog) * 2 * SR) + SR)
    for b, ch in enumerate(prog):
        for beat in range(4):
            st = int((b * 2 + beat * 0.5) * SR)
            seg = sum(_note(root * 2 ** (n / 12), 0.5) for n in ch) + _note(root * 2 ** ((ch[0] - 12) / 12), 0.5)
            y[st:st + len(seg)] += 0.08 * (1.0 if beat == 0 else 0.5) * seg
    audio.write_plan(y.astype(np.float32), path, sr=SR).apply()
    return path


def _cut(n=5, seconds=2.7):
    tl = nl.Timeline(size=(160, 90), fps=25)
    for _ in range(n):
        tl.add(nl.example("photo"), seconds=seconds)
    return tl


@needs_ffmpeg
def test_the_key_and_the_cadences_of_a_progression(tmp_path):
    p = _song(tmp_path / "c.wav", [I, IV, V, I, VI, IV, V, I] * 2)
    assert _cadence.tonic_name(p).startswith("C major")
    best = [round(t) for t, _ in _cadence.cadences(p, [2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26])[:3]]
    assert set(best) <= {6, 14, 22, 30}                              # each V to I, never I to IV or I to vi
    g = _song(tmp_path / "g.wav", [I, IV, V, I] * 3, root=392.0)
    assert _cadence.tonic_name(g).startswith("G major")             # a transposed song finds its own home


@needs_ffmpeg
def test_the_film_ends_on_the_cadence_with_its_tail_over_black(tmp_path):
    p = _song(tmp_path / "c.wav", [I, IV, V, I, VI, IV, V, I] * 2)
    tl = _cut().song(p)
    tl.end()
    assert abs(tl.ending["at"] - 14.0) < 0.1 and tl.shots[-1].id == "ending" and tl.shots[-1].seconds == 3.0
    assert abs(tl.duration - (tl.ending["at"] + 3.0)) < 1e-6
    note = [n for n in tl.notes if getattr(n, "kind", "") == "end.cadence"][-1]
    assert "C major" in note and note.data["was"] == pytest.approx(13.5)
    tl.end(tail=1.5)                                                 # again: replaced, never stacked
    assert sum(s.id == "ending" for s in tl.shots) == 1 and tl.shots[-1].seconds == 1.5
    tl.disclose("Music made for this test")
    tl.end()
    assert tl.shots[-1].id == "disclosure" and tl.shots[-2].id == "ending"      # the card stays last
    back = nl.Timeline.load(tl.save(tmp_path / "cut.json"))
    assert back.ending == tl.ending


@needs_ffmpeg
def test_no_cadence_near_leaves_the_end_and_says_so(tmp_path):
    p = _song(tmp_path / "c.wav", [I, IV, V, I] * 6)
    tl = _cut(n=2, seconds=3.0).song(p)
    tl.end(reach=0.5)                                                # 6.0 s: the bar at 6 s is V to I, just in reach
    tl2 = _cut(n=2, seconds=4.0).song(p)
    tl2.end(reach=0.5)                                               # 8.0 s: I to IV, the only point in reach
    assert tl2.ending is None or tl2.ending["score"] < tl.ending["score"]
    with pytest.raises(ValueError, match="needs a song"):
        _cut().end()
    with pytest.raises(ValueError, match="cadence or tonic"):
        _cut().song(p).end(on="drop")


@needs_ffmpeg
@pytest.mark.slow
def test_the_rendered_tail_is_black_with_the_music_still_heard(tmp_path):
    p = _song(tmp_path / "c.wav", [I, IV, V, I, VI, IV, V, I] * 2)
    tl = _cut().song(p).end(tail=2.0)
    out = tmp_path / "end.mp4"
    tl.plan(out).apply()
    import subprocess
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{tl.duration - 1.2:.2f}", "-i", str(out), "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    assert raw and max(raw) < 20                                             # the tail is black
    x = audio.read(out, sr=SR, channels=1)[:, 0]
    tail = x[int((tl.duration - 1.8) * SR):int((tl.duration - 1.2) * SR)]
    assert float(np.sqrt((tail ** 2).mean())) > 1e-3                         # and the music is still heard

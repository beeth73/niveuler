# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Where a song resolves, so a film can end there (0.1.4, `tl.end(on="cadence")`).

A cadence here is a moment where the harmony arrives home: the pitch classes after it match the song's tonic chord
better than those before it, and best of all after the dominant. The key is estimated from the whole song with the
Krumhansl-Kessler profiles; for music over a drone (a tanpura's Sa and Pa) the tonic chord is the drone, so the same
test finds the return to the tonic. It hears pitch-class energy only: it cannot tell a deceptive cadence from a real
one when both land on similar notes, and it says how sure it is rather than guessing quietly. A point counts only
if the harmony changes into the tonic there and the key is clear enough to name one (audit, 0.1.4)."""
from __future__ import annotations

from pathlib import Path

import numpy as np

# Krumhansl and Kessler (1982) key profiles, tonic first
MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
WINDOW_S = 1.5                                   # how much music either side of a point is heard
MIN_SURE = 0.1                                   # below this (a lone tone, hiss) there is no tonic to come home to
MIN_ARRIVAL = 0.08                               # how much nearer the tonic chord the music must get at the point
NAMES = ["A", "A#", "B", "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#"]   # pitch class 0 is A (sound._features)


def _chroma(path) -> tuple[np.ndarray, float]:
    from . import audio, sound
    y = audio.read(Path(path), sr=sound.ASR, channels=1)[:, 0]
    S = sound._stft_mag(y)
    return sound._features(S)[:, :12], sound.FPS


def key(C: np.ndarray) -> tuple[int, str, float]:
    """The song's tonic (pitch class, 0 = A), mode and confidence: the best profile's correlation less the
    runner-up's, times 4, so 0.25 ahead is sure (1.0). A relative major and minor share their notes, so they are
    often close: the margin, not the best score, says how far to trust it (0.1.4: a 1904 aria read as D minor at
    0.88 with F major at 0.78 was said to be 0.96 sure)."""
    m = C.mean(0)
    scores = []
    for mode, prof in (("major", MAJOR), ("minor", MINOR)):
        for k in range(12):
            scores.append((float(np.corrcoef(m, np.roll(prof, k))[0, 1]), k, mode))
    scores.sort(reverse=True)
    (best, k, mode), second = scores[0], scores[1][0]
    return k, mode, float(np.clip((best - second) * 4, 0, 1))


def _triad(root: int, mode: str) -> np.ndarray:
    t = np.zeros(12)
    t[[root % 12, (root + (4 if mode == "major" else 3)) % 12, (root + 7) % 12]] = [1.0, 0.8, 0.9]
    return t / np.linalg.norm(t)


def cadences(path, points: list[float]) -> list[tuple[float, float]]:
    """Each candidate point with its cadence score, best first: how much nearer the tonic chord the music is just
    after the point than just before it, with a bonus when it comes from the dominant. Only real arrivals are listed, so the list is empty
    for music with no clear key or no change into the tonic: the best of weak points is not a cadence (audit, 0.1.4)."""
    C, fps = _chroma(path)
    k, mode, conf = key(C)
    if conf < MIN_SURE:
        return []
    home, dom = _triad(k, mode), _triad(k + 7, "major")
    w = int(WINDOW_S * fps)
    out = []
    for p in points:
        i = int(round(p * fps))
        if i - w < 0 or i + w > len(C):
            continue
        before, after = C[i - w:i].mean(0), C[i:i + w].mean(0)
        nb, na = np.linalg.norm(before) + 1e-9, np.linalg.norm(after) + 1e-9
        arrive = float(after @ home / na) - float(before @ home / nb)
        if arrive < MIN_ARRIVAL:
            continue
        from_dom = float(before @ dom / nb)
        out.append((round(float(p), 3), round(float(after @ home / na) + arrive + 0.5 * from_dom, 4)))
    return sorted(out, key=lambda x: -x[1])


def tonic_name(path) -> str:
    """The song's key in words, e.g. "C major (sure 0.82)"."""
    C = _chroma(path)[0]
    k, mode, conf = key(C)
    if conf >= 0.6:
        return f"{NAMES[k]} {mode} (sure {conf:.2f})"
    rel = (k + 3) % 12 if mode == "minor" else (k - 3) % 12        # the relative key, which shares its notes
    other = "major" if mode == "minor" else "minor"
    return f"{NAMES[k]} {mode} or {NAMES[rel]} {other} (unsure, {conf:.2f})"

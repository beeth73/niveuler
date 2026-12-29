# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Time that follows the voice (0.1.4, `analyze(..., follow="voice")`): where a sung line or a taan runs, so a cut
never lands inside one, only on its landing.

A sung line is a stretch where a pitched voice sounds: energy in the voice's band (150 Hz to 1.2 kHz fundamentals,
with their harmonics) that is harmonic rather than noisy, held together across breaths shorter than `gap_s`. Its
landing is where it ends, moved back to the last held note when the line closes on one. It hears a voice as
pitched sound in that band: a melodic instrument playing the same register (a sarangi, a violin) counts as a voice,
and a whispered or spoken line does not. Over a loud drone it listens for what changes above the drone, which is a
weaker test, and says so with a lower confidence."""
from __future__ import annotations

from pathlib import Path

import numpy as np

FORMAT = 2              # bump when what is heard changes, so cached lines are measured again
GAP_S = 0.35            # breaths shorter than this stay inside the line
MIN_LINE_S = 0.6        # anything shorter is an ornament or a stray note, not a line


def _harmonicity(S: np.ndarray, freqs: np.ndarray) -> np.ndarray:
    """Per frame: how much of the voice band's energy sits on a harmonic series (0 to 1), by summing the spectrum
    at multiples of each candidate fundamental from 150 Hz to 1.2 kHz and keeping the best."""
    band = (freqs >= 120) & (freqs <= 5000)
    total = S[:, band].sum(1) + 1e-9
    df = freqs[1] - freqs[0]
    best = np.zeros(len(S))
    for f0 in np.geomspace(150, 1200, 48):
        idx = [int(round(f0 * h / df)) for h in range(1, 7) if f0 * h <= 5000]
        e = sum(S[:, max(0, i - 1):i + 2].sum(1) for i in idx)
        best = np.maximum(best, e / total)
    return np.clip(best, 0, 1)


def lines(path, *, gap_s: float = GAP_S, min_line_s: float = MIN_LINE_S) -> tuple[list[tuple[float, float]], float]:
    """The sung lines in a song, (start, end) in seconds, and a confidence from 0 to 1 that what was found is a
    voice standing out from what is under it."""
    from . import audio, sound
    y = audio.read(Path(path), sr=sound.ASR, channels=1)[:, 0]
    S = sound._stft_mag(y)
    freqs = np.fft.rfftfreq(sound.NFFT, 1 / sound.ASR)
    fps = sound.FPS
    h = _harmonicity(S, freqs)
    vb = (freqs >= 150) & (freqs <= 4000)
    e = 10 * np.log10((S[:, vb].astype(np.float64) ** 2).sum(1) + 1e-12)
    # what changes above a held bed: the voice band's level against its own slow floor (the quietest tenth of the
    # 12 s around each moment; a drone sits on the floor), measured every 10 frames and joined smoothly
    k = max(1, int(6.0 * fps))
    pad = np.pad(e, (k, k), mode="edge")
    at = np.arange(0, len(e), 10)
    floor = np.interp(np.arange(len(e)), at, [np.percentile(pad[i:i + 2 * k], 10) for i in at])
    loud = e > floor + 6
    on = loud & (h > 0.35)                   # a line starts where a pitched voice clearly stands out
    # and goes on while the voice still sounds, less clearly: a held note with vibrato on a noisy old record falls
    # just under the starting test and was taken for the line's end, so cuts landed inside it (Gene, 0.1.4)
    held = (e > floor + 4) & (h > 0.22)
    n = len(on)
    out: list[tuple[float, float]] = []
    gap = int(gap_s * fps)
    i = 0
    while i < n:
        if not on[i]:
            i += 1
            continue
        j, last = i, i
        while j < n and (on[j] or held[j] or j - last <= gap):
            if on[j] or held[j]:
                last = j
            j += 1
        a, b = i / fps, (last + 1) / fps
        if b - a >= min_line_s:
            out.append((round(a, 3), round(b, 3)))
        i = j
    stand = float(np.median(e[on] - floor[on])) if on.any() else 0.0
    conf = float(np.clip((stand - 6) / 12, 0, 1)) * (1.0 if out else 0.0)
    return out, round(conf, 2)


def inside(t: float, spans: list[tuple[float, float]], margin: float = 0.05) -> bool:
    """Whether `t` falls inside a line (beyond `margin` seconds of its ends)."""
    return any(a + margin < t < b - margin for a, b in spans)


def follow(grid: list[float], spans: list[tuple[float, float]]) -> list[float]:
    """The grid with every point inside a line removed and each line's landing added: the cut points a voice
    allows; a landing replaces any grid point within 0.25 s of it, so no cut is offered twice."""
    lands = [round(b, 3) for _, b in spans]
    keep = [round(g, 3) for g in grid if not inside(g, spans) and all(abs(g - b) > 0.25 for b in lands)]
    return sorted(set(keep + lands))                       # a landing stands in for any grid point within 0.25 s

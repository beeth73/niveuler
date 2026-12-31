# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Time that follows Hindustani music: avartans with sam and khali, held notes (nyas) and tihais (0.1.4).

    >>> song = nl.sound.analyze("teentaal.wav", system="hindustani")   # or tala="teentaal" when you know it
    >>> print(song.cycles)          # one row per avartan: sam, khali, matras, laya, confidence
    >>> tl.snap("sam")              # cuts on the sam; a tihai's third landing wins when one is near
    >>> tl.snap("nyas")             # alaap: cuts on held notes after a resolution, never at even intervals

A beat tracker hears a pulse; an editor of Indian classical music cuts on the cycle. Sam (matra 1) is where the
cycle resolves and the strongest place to cut; khali, the "empty" vibhag where the bayan (the bass drum) falls
silent, is a quieter one. This module finds the matra pulse, then fits each tala's theka (which matras carry the
bayan) and the accent on sam to it, so the cycle is read from what the tabla plays, not from counting alone.

What it can hear: a tabla (or pakhawaj) theka with its bass strokes on the bhari matras and none on the khali ones,
a louder stroke on sam, a laya that drifts or speeds up slowly; a sung or played line over a steady drone, and where
that line holds a pitch; a phrase played three times that lands on sam. What it cannot hear: a tala whose theka is
not played (a solo voice in tala with no drum, a lehra alone), heavy layakari that hides the theka, a laya that
changes in a jump, ornamented nyas that wavers wider than about a third of a semitone, a tihai played on
subdivisions finer than the matra grid, ragas (it never names one). When the fit is weak it does not guess: it asks,
with the cycle length and the confidence ("16 matras at 0.62: teentaal?"), and its cycle table is kept out of
snapping until a tala is given.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd

from . import notes as notes_mod
from .result import Result

if TYPE_CHECKING:
    from .sound import SongMap
    from .timeline import Timeline

FORMAT = 1                 # bump whenever the analysis changes, so cached cycle tables are recomputed
SNAPS = ("sam", "khali", "nyas", "tihai")
SURE_GIVEN = 0.5           # with the tala given, only its phase is fitted, so less evidence is enough
# Levels are natural logs of energy; a spread under half of one (about 2 dB) between strokes is not a pattern.
# Measured on equal synthetic strokes: 0.014; a played theka 1.5 to 4.
LEVEL_FLOOR = 0.5
SURE = 0.8                 # below this the tala is asked about, never named, and its sams are not snapped to
FLOOR = 0.3                # below this there is no usable cycle at all: no rows, only the question


@dataclass(frozen=True)
class Tala:
    """One tala's shape: its matras, vibhags, where the khali falls and which matras of the theka carry the bayan."""

    name: str
    matras: int
    vibhags: tuple[int, ...]
    khali: tuple[int, ...]          # matra numbers (1-based) that are khali
    bass: tuple[int, ...]           # 1 where the standard theka strikes the bayan (dha, dhin, ge), 0 where it does not

    @property
    def tali(self) -> tuple[int, ...]:
        starts, at = [], 1
        for v in self.vibhags:
            starts.append(at)
            at += v
        return tuple(s for s in starts if s not in self.khali)


# The standard thekas, as most tabla players play them; the bass pattern is what the fit listens for.
TALAS: dict[str, Tala] = {t.name: t for t in (
    # dha dhin dhin dha | dha dhin dhin dha | dha tin tin ta | ta dhin dhin dha
    Tala("teentaal", 16, (4, 4, 4, 4), (9,), (1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 1, 1, 1)),
    # dhi na | dhi dhi na | ti na | dhi dhi na
    Tala("jhaptaal", 10, (2, 3, 2, 3), (6,), (1, 0, 1, 1, 0, 0, 0, 1, 1, 0)),
    # tin tin na | dhi na | dhi na  (sam is itself khali)
    Tala("rupak", 7, (3, 2, 2), (1,), (0, 0, 0, 1, 0, 1, 0)),
    # dhin dhin | dhage tirakita | tu na | kat ta | dhage tirakita | dhi na
    Tala("ektaal", 12, (2, 2, 2, 2, 2, 2), (3, 7), (1, 1, 1, 0, 0, 0, 0, 0, 1, 0, 1, 0)),
)}


def laya_name(per_min: float) -> str:
    """Vilambit, madhya or drut for a laya in matras per minute. The borders are a rough convention (vilambit
    below about 60, drut above about 160); musicians draw them differently, so the number is what to trust."""
    return "vilambit" if per_min < 60 else "drut" if per_min > 160 else "madhya"


# ---------------------------------------------------------------- the matra pulse

def _fastest(ac: np.ndarray, period: float, fps: float) -> float:
    """The tempo estimate leans towards common tempi, so at a drut laya it can land on two or three matras at once:
    when the onsets also repeat, as a clear peak, at a half, third or quarter of it, that faster pulse is struck."""
    for d in (4, 3, 2):
        sub = int(round(period / d))
        if sub < max(3, 60 * fps / 480) or sub + 1 >= len(ac):
            continue
        peak = ac[sub] >= ac[sub - 1] and ac[sub] >= ac[sub + 1]
        if peak and ac[sub] > 0.6 * ac[int(round(period))] and ac[sub] > 0.3 * ac[0]:
            return period / d
    return period


def _period_of(w: np.ndarray, fps: float) -> tuple[float, float]:
    """(period in frames, regularity 0-1) of one stretch of onset curve; 0 period when there is none."""
    from . import sound
    _, per = sound._tempo(w, 30, 400, prior=90)
    if per <= 0:
        return 0.0, 0.0
    o = w - w.mean()
    ac = np.fft.irfft(np.abs(np.fft.rfft(o, 2 * len(o))) ** 2)[:len(o)]
    per = _fastest(ac, per, fps)
    return per, sound._pulse(w, per)


def _local_periods(oe: np.ndarray, fps: float) -> tuple[np.ndarray, float]:
    """The pulse period around every frame, and how regular the pulse is. Each 10 s window (hop 2.5 s) finds its
    own period, so a laya that speeds up is followed instead of fought; windows that heard a double or half of the
    others' pulse are folded back to the median, which a steady acceleration (at most 1.6 times within the piece's
    usual range) never needs."""
    n = len(oe)
    win, hop = int(10 * fps), int(2.5 * fps)
    found = []
    for a in range(0, max(1, n - win + 1), hop):
        p, r = _period_of(oe[a:a + win], fps)
        if p > 0 and r > 0.15:
            found.append((a + min(win, n) / 2, p, r))
    if len(found) < 2:
        p0, r0 = _period_of(oe, fps)
        return np.full(n, p0), r0
    centres = np.array([f[0] for f in found])
    ps = np.array([f[1] for f in found])
    mid = float(np.median(ps))
    for i in range(len(ps)):                 # a window heard at 2 or 3 times (or a half, a third) of the beat, folded
        up, down = ps[i] / mid, mid / ps[i]  # back by its nearest whole ratio (2 was tried first, so 3x became 1.5x)
        if up > 1.6:
            ps[i] /= min(3, round(up))
        elif down > 1.6:
            ps[i] *= min(3, round(down))
    ps = np.array([np.median(ps[max(0, i - 1):i + 2]) for i in range(len(ps))])    # one misheard window is outvoted
    return np.interp(np.arange(n), centres, ps), float(np.median([f[2] for f in found]))


def _track(oe: np.ndarray, per: np.ndarray, tight: float = 100) -> np.ndarray:
    """Ellis's dynamic-programming beat tracker with a period that may change from frame to frame."""
    n = len(oe)
    score = oe.astype(np.float64).copy()
    back = np.full(n, -1)
    for i in range(n):
        p = per[i]
        lo, hi = max(0, int(i - 1.6 * p)), int(i - 0.6 * p)
        if hi <= lo:
            continue
        prev = np.arange(lo, hi)
        pen = -tight * np.log((i - prev) / p) ** 2
        j = int(np.argmax(score[prev] + pen))
        score[i] = oe[i] + score[prev[j]] + pen[j]
        back[i] = prev[j]
    tail = max(2, int(1.6 * per[-1]))
    i = int(np.argmax(score[-tail:])) + n - tail
    out = []
    while i >= 0:
        out.append(i)
        i = back[i]
    return np.array(out[::-1], int)


def _onsets(S: np.ndarray) -> np.ndarray:
    """Spectral flux above its local mean, as sound._onset_env, except that the local mean near the ends of the
    piece is taken over the frames that exist, and the three frames at either end, which straddle the edge of the
    file, are not taken for strokes: noise that starts with the file read as a loud stroke at 0.02 s."""
    L = np.log1p(100 * S)
    flux = np.concatenate([[0.0], np.maximum(0, np.diff(L, axis=0)).sum(1)])
    k = np.ones(32)
    local = np.convolve(flux, k, mode="same") / np.convolve(np.ones_like(flux), k, mode="same")
    flux = np.maximum(flux - local, 0)
    flux[:3] = flux[-3:] = 0.0        # the first and last frames see the padding's edge, not a stroke
    return flux / (flux.std() + 1e-9)


def _pulse_grid(y: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Onset frames of the fastest clear pulse, with per-beat features (bass and treble attacks, accent, timbre),
    the onset curve and how regular the pulse is (0 to 1). Matras may be this pulse or a multiple of it."""
    from . import sound
    S = sound._stft_mag(y)
    oe = _onsets(S)
    fps = sound.FPS
    if len(oe) < 4 * fps or float(np.abs(y).max(initial=0.0)) < 1e-4:
        return np.array([], int), np.zeros((0, 11)), oe, 0.0
    per, regular = _local_periods(oe, fps)
    if per[0] <= 0:
        return np.array([], int), np.zeros((0, 11)), oe, 0.0
    frames = _track(oe, per)
    # The tracker trades a beat's onset against an even pulse; a matra is struck, so each beat goes to the strongest
    # attack within an eighth of a period (the tracker is kept for where nothing is struck, an empty khali).
    floor = 0.3 * float(np.median(oe[frames])) if len(frames) else 0.0
    for i, f in enumerate(frames):
        r = max(2, int(0.12 * per[f]))
        a, b = max(0, f - r), min(len(oe), f + r + 1)
        if oe[a:b].max() > floor:                       # nothing struck nearby: keep the tracker's even place
            frames[i] = a + int(np.argmax(oe[a:b]))
    # The tracker runs from the first frame to the last; beats in the silence before and after the playing go.
    strong = oe[frames] > 0.3 * float(np.median(oe[frames])) if len(frames) else np.zeros(0, bool)
    if strong.any():
        frames = frames[int(np.argmax(strong)):len(frames) - int(np.argmax(strong[::-1]))]
    freqs = np.fft.rfftfreq(sound.NFFT, 1 / sound.ASR)
    P = S.astype(np.float64) ** 2
    # Energy summed over a stretch after each beat, not the peak of one frame: a peak depends on where the stroke
    # falls inside the 23 ms frames, which made a metronome of equal strokes look patterned. The bayan rings for a
    # quarter of a second, so its stretch is longer.
    bass = P[:, (freqs >= 40) & (freqs < 220)].sum(1)
    treble = P[:, (freqs >= 300) & (freqs < 6000)].sum(1)
    total = P.sum(1)
    edges = np.geomspace(60, sound.ASR / 2, 9)
    bands = np.stack([np.log1p(S[:, (freqs >= a) & (freqs < b)].sum(1)) for a, b in zip(edges[:-1], edges[1:])], 1)
    n = len(oe)
    rows = []
    for f in frames:
        a, b = max(0, f - 1), min(n, f + 4)
        rows.append([np.log(bass[a:min(n, f + 7)].sum() + 1e-9), np.log(treble[a:b].sum() + 1e-9),
                     np.log(total[a:b].sum() + 1e-9), *bands[a:min(n, f + 3)].max(0)])
    F = np.asarray(rows, float).reshape(-1, 11)
    if len(F):           # silence is "no stroke", not minus infinity: an empty khali must not swamp the scores
        F[:, :3] = np.maximum(F[:, :3], np.percentile(F[:, :3], 95, axis=0) - 6)
        F[:, 3:] = np.maximum(F[:, 3:], np.percentile(F[:, 3:], 95, axis=0) - 3)
    return frames, F, oe, float(regular)


def _attacks(y: np.ndarray, times: np.ndarray, sr: int, reach: float = 0.05) -> np.ndarray:
    """Each beat moved to the steepest rise of a 1 ms peak envelope within +-reach seconds, where the stroke is.
    (sound._refine does the same, but counts its 22-sample blocks as whole milliseconds, which runs 0.2% early:
    76 ms by the 33rd second, so it is not used here.)"""
    step = max(1, sr // 1000)
    n = len(y) // step
    out = np.asarray(times, float).copy()
    if n < 10:
        return out
    e1 = np.abs(y[:n * step]).reshape(n, step).max(1)
    # the loudest sample of the last 12 ms: a ringing bayan (95 Hz) makes 1 ms peaks ripple, which hid the softer
    # strokes after it; 12 ms spans a whole period of its tone, so the envelope only rises when something is struck
    e = np.lib.stride_tricks.sliding_window_view(np.r_[np.zeros(11), e1], 12).max(1)
    d = np.diff(e, prepend=e[0])
    typical = float(np.median(np.abs(d))) + 0.01 * float(np.abs(d).max()) + 1e-9
    r = int(reach * sr / step)
    for i, t in enumerate(out):
        c = int(t * sr / step)
        a, b = max(0, c - r), min(n, c + r + 1)
        if b - a < 3:
            continue
        j = a + int(np.argmax(d[a:b]))
        if d[j] > 8 * typical:
            out[i] = j * step / sr
    return out


def _z(x: np.ndarray, floor: float = 0.0) -> np.ndarray:
    """Standard scores. With a floor (in the column's own units) a column that barely moves, such as the level of
    equal strokes, stays near 0 instead of magnifying its noise into a pattern."""
    return (x - x.mean(0)) / (np.maximum(x.std(0), floor) + 1e-9)


# ---------------------------------------------------------------- fitting a tala

def _lagcorr(x: np.ndarray, lag: int) -> float:
    if lag <= 0 or len(x) < lag + 8:
        return 0.0
    r = np.corrcoef(x[:-lag], x[lag:])[0, 1]
    return float(r) if np.isfinite(r) else 0.0


def _fit(F: np.ndarray, tala: Tala, k: int) -> dict[str, Any]:
    """How well the theka of `tala` explains the beats, with `k` beats to a matra. Per avartan, the bass pattern
    (correlation with the theka) and the accent on sam (how far sam stands out from its avartan);
    over the piece, whether the bass repeats every avartan and not already every shorter span (so 2 avartans of
    jhaptaal are not read as one longer cycle). About 1 is a clear theka; 0 or less, none."""
    L = tala.matras
    m = np.asarray(tala.bass, float)
    tm = m - m.mean()
    zb, za = _z(F[:, 0], LEVEL_FLOOR), _z(F[:, 2], LEVEL_FLOOR)
    lag = L * k
    shorter = max((_lagcorr(zb, d) for d in range(2, lag) if lag % d == 0), default=0.0)
    repeat = float(np.clip(_lagcorr(zb, lag) - 0.5 * max(0.0, shorter), 0, 1))
    scores = []
    for ph in range(L * k):
        idx = np.arange(ph, len(F), k)                  # the beats that are matras, from this phase
        cyc = len(idx) // L
        if cyc < 2:
            break
        B = zb[idx[:cyc * L]].reshape(cyc, L)
        A = za[idx[:cyc * L]].reshape(cyc, L)
        Bc = B - B.mean(1, keepdims=True)
        # Pearson correlation, except that a bass line that barely changes (equal strokes) cannot score high
        corr = (Bc @ tm) / (np.maximum(np.linalg.norm(Bc, axis=1), 0.5 * np.sqrt(L)) * np.linalg.norm(tm) + 1e-9)
        accent = np.clip(A[:, 0] - np.median(A[:, 1:], axis=1), -1, 1)      # 1: sam stands out from its avartan
        per = 0.75 * corr + 0.25 * accent
        scores.append((0.75 * float(np.mean(per)) + 0.25 * repeat, ph, per))
    if not scores:
        return {"score": -2.0}
    scores.sort(key=lambda x: -x[0])
    s, ph, per = scores[0]
    return {"score": s, "phase": ph, "per": per, "next_phase": scores[1][0] if len(scores) > 1 else -1.0,
            "repeat": repeat}


def _choose(F: np.ndarray, given: str | None) -> dict[str, Any]:
    """The tala, matra multiple and phase that explain the beats best, with a confidence that counts how clear the
    fit is and how far ahead it is of the next explanation (another tala, speed or phase)."""
    names = list(TALAS)              # a given tala is still compared with the others, so a wrong one is noticed
    cands = []
    for name in names:
        for k in (1, 2, 3, 4):
            if len(F) < 2 * TALAS[name].matras * k:
                break
            f = _fit(F, TALAS[name], k)
            if f["score"] > -2:
                cands.append({**f, "name": name, "k": k})
    if not cands:
        return {"score": 0.0, "confidence": 0.0}
    cands.sort(key=lambda c: -c["score"])
    other = None
    if given:
        mine = [c for c in cands if c["name"] == given]
        if not mine:
            return {"score": 0.0, "confidence": 0.0}
        other = next((c for c in cands if c["name"] != given), None)
        best, rivals = mine[0], [c["score"] for c in mine[1:]]          # only its phase and speed are in doubt
    else:
        best, rivals = cands[0], [c["score"] for c in cands[1:]]
    s = best["score"]
    rival = max(rivals + [best["next_phase"]])
    fit = float(np.clip((s - 0.25) / 0.5, 0, 1))
    margin = float(np.clip((s - rival) / 0.2, 0, 1))
    # most avartans must fit, not one loud one; a few may not (a tihai or a solo departs from the theka)
    steady = float(np.clip(np.mean(best["per"] > 0.4) / 0.75, 0, 1))
    out = {**best, "rival": rival, "confidence": round(fit * (0.3 + 0.7 * margin) * steady, 3)}
    if other is not None and other["score"] > s + 0.1:   # the music fits another tala clearly better
        out["better"] = (other["name"], round(other["score"], 2))
    return out


# ---------------------------------------------------------------- tihais

def _tihais(F: np.ndarray, sam_idx: list[int], cycle: int) -> list[dict[str, Any]]:
    """Phrases played three times that land on a sam: three runs of beats that sound alike (timbre and loudness,
    correlated), end on sam with the third exactly on it, and depart from what the theka plays at those places in
    the other avartans (so the theka's own repeats are not taken for a tihai). Needs four or more avartans, so the
    theka can be told from what departs from it."""
    if len(sam_idx) < 4 or cycle < 4:
        return []
    Z = _z(F)
    first = sam_idx[0]
    pos = (np.arange(len(Z)) - first) % cycle
    prof = np.stack([np.median(Z[pos == p], axis=0) for p in range(cycle)])
    D = Z - prof[pos]
    norm = np.linalg.norm(D, axis=1)
    typical = float(np.median(norm)) + 1e-9
    out = []
    for s in sam_idx:
        best: dict[str, Any] | None = None
        for P in range(2, cycle // 2 + 1):
            for G in range(P + 1):
                step = P + G
                span = 3 * P + 2 * G
                if span > 2 * cycle or step >= cycle:
                    continue
                ends = [s - 2 * step, s - step, s]
                if ends[0] - P + 1 < 0 or s >= len(D):
                    continue
                ph = [Z[e - P + 1:e + 1].ravel() for e in ends]
                cs = [float(np.corrcoef(ph[i], ph[j])[0, 1]) for i, j in ((0, 1), (0, 2), (1, 2))]
                sim = min(cs) if all(np.isfinite(cs)) else 0.0
                dev = float(np.mean([norm[e - P + 1:e + 1].mean() for e in ends])) / typical
                score = sim * min(1.0, (dev - 1.0) / 1.5)
                # of explanations that score alike (3 strokes and a rest, or 2 and 2 rests, land alike), the
                # longest phrase is kept
                if sim >= 0.75 and dev >= 1.8 and (best is None or score > best["score"] + 0.05
                                                    or (score > best["score"] - 0.05 and best["P"] < P)):
                    best = {"score": score, "P": P, "G": G, "ends": ends, "sim": sim, "dev": dev}
        if best:
            out.append(best)
    return out


# ---------------------------------------------------------------- nyas: held notes

def _pitch(y: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float | None]:
    """Frame times, pitch in Hz (0 where no line is heard) and voicing clarity, with the drone's tonic if one is
    heard. The drone is what stays the same all piece long, so the median spectrum is taken away first and what is
    left is the moving line; harmonic summation over 10-cent steps then finds its pitch."""
    nfft, hop = 4096, 512
    win = np.hanning(nfft).astype(np.float32)
    if len(y) < 2 * nfft:
        return np.zeros(0), np.zeros(0), np.zeros(0), None
    frames = 1 + (len(y) - nfft) // hop
    M = np.empty((frames, nfft // 2 + 1), np.float32)
    for a in range(0, frames, 1024):
        b = min(frames, a + 1024)
        idx = np.arange(nfft)[None, :] + hop * np.arange(a, b)[:, None]
        M[a:b] = np.abs(np.fft.rfft(y[idx] * win, axis=1))
    med = np.median(M, axis=0)
    R = np.maximum(0, M - 1.5 * med)
    df = sr / nfft
    f0 = 100 * 2 ** (np.arange(0, 3 * 1200, 10) / 1200)              # 100 to 800 Hz in 10-cent steps
    H = 6
    w = 0.8 ** np.arange(H)

    def salience(X: np.ndarray) -> np.ndarray:
        out = np.zeros((X.shape[0], len(f0)), np.float32)
        for h in range(H):
            pos = (h + 1) * f0 / df
            i0 = np.floor(pos).astype(int)
            fr = (pos - i0).astype(np.float32)
            ok = i0 + 1 < X.shape[1]
            out[:, ok] += w[h] * ((1 - fr[ok]) * X[:, i0[ok]] + fr[ok] * X[:, i0[ok] + 1])
        return out

    Sal = salience(R)
    j = np.argmax(Sal, axis=1)
    peak = Sal[np.arange(len(j)), j]
    clarity = peak / (Sal.mean(1) + 1e-9)
    loud = R.sum(1)
    # Measured on synthetic audio: a sung line over a drone 20-23, white noise 4.5-7.
    voiced = (clarity > 10.0) & (loud > 0.05 * (np.percentile(loud, 95) + 1e-9))
    hz = np.where(voiced, f0[j], 0.0)
    tonic = None
    ds = salience(med[None, :])[0]
    # a drone: sound that is there all the time (the median spectrum carries much of the mean) with a clear pitch
    if med.sum() > 0.5 * M.mean(0).sum() and ds.max() > 8 * ds.mean():
        tonic = float(f0[int(np.argmax(ds))])
    t = (np.arange(frames) * hop + nfft / 2) / sr
    return t, hz, clarity, tonic


def _nyas(y: np.ndarray, sr: int, hold_s: float = 0.8) -> tuple[list[dict[str, Any]], float | None, float]:
    """Held notes: runs where the line keeps one pitch (within 35 cents) for `hold_s` or longer. Each says whether it
    came after a resolution (the line descended onto it from above, or it lands on the drone's tonic) and how
    strong a place to cut it is. Returns the notes, the tonic in Hz (None if no drone pitch is heard) and the share
    of the piece where a line was heard at all."""
    t, hz, clarity, tonic = _pitch(y, sr)
    if not len(t):
        return [], tonic, 0.0
    dt = float(t[1] - t[0]) if len(t) > 1 else 0.023
    voiced = hz > 0
    cents = np.where(voiced, 1200 * np.log2(np.maximum(hz, 1) / 100), np.nan)
    out: list[dict[str, Any]] = []
    i, n = 0, len(t)
    while i < n:
        if not voiced[i]:
            i += 1
            continue
        j, last, ref = i, i, cents[i]                   # last: the run's last voiced frame (short gaps allowed)
        run = [cents[i]]
        while j + 1 < n and j + 1 - last <= 4:
            c = cents[j + 1]
            j += 1
            if np.isnan(c):
                continue
            if abs(c - ref) > 35:
                break
            last = j
            run.append(c)
            ref = float(np.median(run))         # the whole run: a slow glide (meend) drifts away and ends
        j = last
        held = (j - i + 1) * dt
        if held >= hold_s and np.percentile(run, 90) - np.percentile(run, 10) <= 40:   # held, not a slow glide
            pc = float(np.median(run))
            before = cents[max(0, i - int(2.5 / dt)):i]
            before = before[~np.isnan(before)]
            descent = bool(len(before) >= 5 and np.median(before[-int(len(before) / 2) - 1:]) - pc > 80)
            on_sa = bool(tonic is not None and abs(((pc - 1200 * np.log2(tonic / 100)) + 600) % 1200 - 600) < 40)
            spread = float(np.std(run))
            strength = min(1.0, held / 3.0) * (0.5 + 0.3 * descent + 0.2 * on_sa)
            conf = float(np.clip(np.median(clarity[i:j + 1]) / 12, 0, 1) * np.clip(1 - spread / 35, 0, 1))
            out.append({"time_s": round(float(t[i]), 3), "end_s": round(float(t[j]), 3), "held_s": round(held, 2),
                        "pitch_hz": round(float(100 * 2 ** (pc / 1200)), 1), "resolved": descent or on_sa,
                        "descent": descent, "on_sa": on_sa, "strength": round(strength, 3),
                        "confidence": round(conf, 3)})
        i = j + 1
    return out, tonic, float(voiced.mean())


# ---------------------------------------------------------------- the result

class CycleMap(Result):
    """A piece's cycles: one row per avartan (sam, khali, end, matras, laya, confidence), the tala when it is sure,
    the question it asks when it is not, the tihais that land on sam and the held notes (nyas) to cut on."""

    kind = "cycle_map"

    def __init__(self, *, system: str = "hindustani", tala: str | None = None, guess: str | None = None,
                 confidence: float = 0.0, given: bool = False, matras: int = 0, rows=None, sams=(), tihais=(),
                 nyas=(), tonic_hz: float | None = None, voiced: float = 0.0, question: str | None = None,
                 notes=(), path: str = ""):
        self.system, self.tala, self.guess, self.confidence, self.given = system, tala, guess, confidence, given
        self.matras = matras
        self.rows = rows if rows is not None else pd.DataFrame(
            columns=["avartan", "sam_s", "khali_s", "end_s", "matras", "laya", "laya_name", "confidence"])
        self.sams = [float(x) for x in sams]                 # every sam, the last avartan's closing one included
        self.tihais = [dict(x) for x in tihais]
        self.nyas = [dict(x) for x in nyas]
        self.tonic_hz, self.voiced, self.question = tonic_hz, voiced, question
        self.notes = [notes_mod.load(n) if not isinstance(n, str) else n for n in notes]
        self.path = path

    @property
    def sure(self) -> bool:
        """True when the cycle can be cut on: the tala was given, or heard at SURE confidence or more."""
        return bool(self.tala) and len(self.rows) > 0

    @property
    def khalis(self) -> list[float]:
        """The khali of every avartan, in seconds (rupak's khali is its sam)."""
        return [float(x) for x in self.rows["khali_s"]] if len(self.rows) else []

    def grid(self, to: str = "sam") -> list[float]:
        """Times to cut on: "sam", "khali", "tihai" (third landings only) or "nyas" (held notes, landing time).
        Sam and khali are empty until the tala is sure, so an unsure cycle never moves a cut."""
        if to == "nyas":
            return sorted(n["time_s"] for n in self.nyas)
        if to == "tihai":
            return sorted(x["landings_s"][2] for x in self.tihais) if self.sure else []
        if to in ("sam", "khali"):
            return (self.sams if to == "sam" else self.khalis) if self.sure else []
        raise ValueError(f"no {to!r} in a cycle map: snap to one of {', '.join(SNAPS)}")

    def preferred(self, to: str = "sam") -> tuple[list[float], float]:
        """The strongest cuts of a grid and how far (seconds) a cut may move to reach one instead of a nearer point:
        a tihai's third landing over a plain sam (within one avartan), a resolved nyas over any held note (within
        3 s)."""
        if to in ("sam", "tihai") and self.sure:
            span = float(np.median(self.rows["end_s"] - self.rows["sam_s"])) if len(self.rows) else 0.0
            return self.grid("tihai"), span
        if to == "nyas":
            return sorted(n["time_s"] for n in self.nyas if n["resolved"]), 3.0
        return [], 0.0

    def snap(self, t: float, to: str = "sam") -> float:
        """The nearest point of a grid to time t (seconds), or t itself when there is none."""
        g = self.grid(to)
        return float(min(g, key=lambda x: abs(x - t))) if g else float(t)

    def _fields(self) -> dict:
        return {"system": self.system, "tala": self.tala, "guess": self.guess, "confidence": self.confidence,
                "given": self.given, "matras": self.matras, "rows": self.rows, "sams": self.sams,
                "khalis": self.khalis, "tihais": self.tihais, "nyas": self.nyas, "tonic_hz": self.tonic_hz,
                "voiced": self.voiced, "question": self.question, "notes": [notes_mod.save(n) for n in self.notes]}

    def __str__(self) -> str:
        name = Path(self.path).name + ": " if self.path else ""
        if self.sure:
            r = self.rows
            laya = f"{r['laya'].min():.0f}-{r['laya'].max():.0f}" if r["laya"].max() > r["laya"].min() * 1.05 \
                else f"{r['laya'].median():.0f}"
            how = "given" if self.given else f"heard at {self.confidence:.2f}"
            head = (f"{name}{self.tala} ({self.matras} matras, {how}), {len(r)} avartans, laya {laya} matras a "
                    f"minute ({laya_name(float(r['laya'].median()))})")
            lines = [head, "  sam at " + ", ".join(f"{t:.1f}" for t in self.sams[:8]) +
                     (" ..." if len(self.sams) > 8 else "") + " s"]
        elif self.question:
            lines = [f"{name}{self.question}"]
        else:
            lines = [f"{name}no cycle heard"]
        if self.tihais:
            lines.append(f"  {len(self.tihais)} tihai(s), landing on sam at " +
                         ", ".join(f"{x['landings_s'][2]:.1f}" for x in self.tihais[:6]) + " s: the strongest cuts")
        if self.nyas:
            res = sum(1 for n in self.nyas if n["resolved"])
            lines.append(f"  {len(self.nyas)} held notes (nyas), {res} after a resolution: cut on them with "
                         f"tl.snap(\"nyas\")")
        lines += [f"  {n}" for n in self.notes if n != self.question]
        return "\n".join(lines)


# ---------------------------------------------------------------- analysis

def cycles(y: np.ndarray, *, tala: str | None = None, sr: int | None = None, path: str = "") -> CycleMap:
    """The cycle map of mono audio `y` (at sound.ASR unless `sr` says otherwise). `tala` names the tala when you
    know it; otherwise it is estimated, and named only when the fit is sure (confidence SURE or more)."""
    from . import sound
    sr = sr or sound.ASR
    if tala is not None and tala not in TALAS:
        raise ValueError(f"tala={tala!r} is not one niveuler knows: {', '.join(TALAS)}: use one of those")
    y = np.asarray(y, np.float32).reshape(-1)
    if sr != sound.ASR:                                   # resample by linear interpolation: onsets only need 23 ms
        y = np.interp(np.arange(0, len(y), sr / sound.ASR), np.arange(len(y)), y).astype(np.float32)
    notes: list = []
    nyas, tonic, voiced = _nyas(y, sound.ASR)
    frames, F, _oe, regular = _pulse_grid(y)
    pick: dict[str, Any] = _choose(F, tala) if len(F) >= 14 and regular >= 0.05 else {"score": 0.0, "confidence": 0.0}
    conf = float(pick["confidence"])
    name = pick.get("name")
    kw: dict[str, Any] = {"nyas": nyas, "tonic_hz": tonic, "voiced": round(voiced, 3), "path": path,
                          "given": tala is not None}
    q: str | None = None
    if name is None or (tala is None and conf < FLOOR) or (tala is not None and pick["score"] < 0.2):
        if tala:
            q = (f"this does not sound like {tala} (fit {pick['score']:.2f}): no theka with its bass pattern was "
                 f"heard, so no sam is marked. Is a tabla playing the theka?")
        else:
            q = "no tala heard clearly: which tala is it? Pass tala=\"teentaal\" (or jhaptaal, rupak, ektaal)"
        notes.append(notes_mod.Note(q, "tala.ask", confidence=conf))
        if nyas:
            notes.append(notes_mod.Note("with no cycle to cut on, cut on the held notes: tl.snap(\"nyas\")",
                                        "tala.nyas"))
        return CycleMap(confidence=conf, question=q, notes=notes, **kw)
    T = TALAS[name]
    k, ph = int(pick["k"]), int(pick["phase"])
    times = _attacks(y, frames / sound.FPS, sound.ASR)
    idx = np.arange(ph, len(frames), k)
    cyc = len(idx) // T.matras
    strength = _oe[frames]
    typical = float(np.median(strength))
    rows: list[dict[str, Any]] = []
    sam_idx: list[int] = []
    uneven: list[float] = []
    for c in range(cyc):
        m = idx[c * T.matras:(c + 1) * T.matras]
        start = float(times[m[0]])
        nxt = idx[(c + 1) * T.matras] if (c + 1) * T.matras < len(idx) else None
        end = float(times[nxt]) if nxt is not None else float(times[m[-1]] + (times[m[-1]] - times[m[-2]]))
        gaps = np.diff(np.r_[times[m], end])
        struck = strength[m[0]] >= 0.5 * typical                 # sam is played, not only counted
        if gaps.min() <= 0 or gaps.max() > 1.35 * gaps.min() or not struck:   # the grid slipped (noise, a gap)
            uneven.append(round(start, 1))
            continue
        laya = 60 * T.matras / max(end - start, 1e-6)
        rows.append({"avartan": c + 1, "sam_s": round(start, 3), "khali_s": round(float(times[m[T.khali[0] - 1]]), 3),
                     "end_s": round(end, 3), "matras": T.matras, "laya": round(laya, 1),
                     "laya_name": laya_name(laya),
                     "confidence": round(float(np.clip((pick["per"][c] - 0.1) / 0.7, 0, 1)), 3)})
        sam_idx.append(int(m[0]))
    sams = [r["sam_s"] for r in rows]
    if uneven:
        notes.append(notes_mod.Note(f"avartans starting near {', '.join(f'{t:.1f}' for t in uneven[:6])} s have "
                                    f"uneven matras or no stroke on sam (the pulse slipped there), so their sam is left "
                                    f"out",
                                    "tala.uneven", at_s=uneven))
    if rows and rows[-1]["avartan"] == cyc and cyc * T.matras < len(idx) \
            and strength[idx[cyc * T.matras]] >= 0.5 * typical:            # the sam closing the last avartan
        sams.append(round(float(times[idx[cyc * T.matras]]), 3))
        sam_idx.append(int(idx[cyc * T.matras]))
    if tala is None:
        sure = conf >= SURE
        if not sure:
            q = (f"{T.matras} matras at {conf:.2f}: {name}? Pass tala=\"{name}\" if so; until then no cut snaps to "
                 f"its sam")
    elif "better" in pick:      # told one tala, hearing another: ask, never quietly follow either
        sure = False
        q = (f"you gave {tala}, but the theka fits {pick['better'][0]} better ({pick['better'][1]:.2f} against "
             f"{pick['score']:.2f}): which is it? Until then no cut snaps to its sam")
    else:                       # the tala is known; only where its sam falls can be in doubt
        sure = conf >= SURE_GIVEN
        if not sure:
            q = (f"{tala} as given, but where its sam falls is unclear ({conf:.2f}): is a tabla playing its theka? "
                 f"Until then no cut snaps to its sam")
    if q:
        notes.append(notes_mod.Note(q, "tala.ask", matras=T.matras, guess=name, confidence=conf))
    tih = []
    for x in _tihais(F, sam_idx, T.matras * k):
        lands = [round(float(times[e]), 3) for e in x["ends"]]
        tih.append({"start_s": round(float(times[x["ends"][0] - x["P"] + 1]), 3), "landings_s": lands,
                    "phrase_beats": x["P"], "gap_beats": x["G"],
                    "confidence": round(float(min(1.0, x["score"])) * conf, 3)})
    weak = [r["avartan"] for r in rows if r["confidence"] < 0.4]
    if sure and weak:
        notes.append(notes_mod.Note(f"avartans {', '.join(map(str, weak[:8]))} fit the theka weakly: check their sam "
                                    f"by ear", "tala.weak", avartans=weak))
    return CycleMap(tala=name if sure else None, guess=name, confidence=round(conf, 3),
                    matras=T.matras, rows=pd.DataFrame(rows) if sure else None, sams=sams if sure else (),
                    tihais=tih if sure else (), question=q, notes=notes, **kw)


def attach(m: SongMap, *, system: str | None, tala: str | None) -> SongMap:
    """Give a song map its cycle map (`m.cycles`), cached by the file's content and tala apart from the song map,
    so callers who never ask for cycles keep the song map and its cache exactly as before."""
    from . import audio, cache, config, sound
    system = system or "hindustani"
    if system != "hindustani":
        raise ValueError(f"system={system!r}: only \"hindustani\" is known so far")
    if tala is not None and tala not in TALAS:
        raise ValueError(f"tala={tala!r} is not one niveuler knows: {', '.join(TALAS)}: use one of those")
    key = cache.root() / "songs" / f"{m.file_id[:32]}-{system}-{tala or 'heard'}.json"
    cm = None
    if key.exists():
        try:
            d = json.loads(key.read_text(encoding="utf-8"))
            if d.get("format") == FORMAT:
                d.pop("format")
                d["rows"] = pd.DataFrame(d["rows"]) if d["rows"] else None
                cm = CycleMap(path=m.path, **d)
        except (ValueError, KeyError, TypeError):
            cm = None
    if cm is None:
        y = audio.read(m.path, sr=sound.ASR, channels=1)[:, 0]
        cm = cycles(y, tala=tala, path=m.path)
        d = cm._fields()
        d.pop("khalis")
        d["rows"] = cm.rows.to_dict(orient="records") if len(cm.rows) else []
        key.parent.mkdir(parents=True, exist_ok=True)
        config.write_text_atomic(key, json.dumps({"format": FORMAT, **d}))
    setattr(m, "cycles", cm)        # noqa: B010 (a SongMap only has cycles when asked for them)
    return m


# ---------------------------------------------------------------- the timeline's side

def _of(tl: Timeline, tala: str | None = None) -> CycleMap | None:
    from . import sound
    if tl.music is None:
        return None
    m = sound.analyze(tl.music.source, system="hindustani", tala=tala or getattr(tl, "_tala", None))
    cm: CycleMap = getattr(m, "cycles")         # noqa: B009
    return cm


def snap_grid(tl: Timeline, to: str, tala: str | None) -> tuple[np.ndarray, np.ndarray, float, str]:
    """For Timeline.snap: the grid in the cut's own time, the strongest points in it, how far a cut may go to reach
    one, and why the grid is empty when it is (the question, when the tala is unsure)."""
    cm = _of(tl, tala)
    assert cm is not None and tl.music is not None   # noqa: S101 (snap checks for a song first)
    start = tl.music.start
    grid = np.asarray(cm.grid(to), float) - start
    pref, reach = cm.preferred(to)
    why = ""
    if not len(grid[grid > 0]):
        if to == "nyas":
            why = ("no held note was found (a line holding one pitch for 0.8 s or more over the drone)" if cm.voiced
                   else "no sung or played line was heard over the drone")
        elif cm.question:
            why = cm.question
        else:
            why = f"it has no {to} after {start:.1f} s"
    return grid[grid > 0], np.asarray(pref, float) - start, reach, why


def tihai_spans(tl: Timeline, cuts=(), asked=None) -> set[int]:
    """Titles and dissolves that run across a tihai, as notes; called where titles and dissolves are placed, and
    after snapping to the cycle. A tihai builds to its third landing, the strongest cut in the music, and a title or
    dissolve across it blurs that landing. Of the new dissolves `cuts`, those not `asked` for by number (picked by
    `on=`) are returned for the caller to leave hard; ones asked for, and ones already placed, stay, with the note.
    Does nothing (and analyses nothing) unless the cut was snapped to the cycle, so a cut that never asked about
    tala pays nothing for it."""
    if tl.music is None or (getattr(tl, "_tala", None) is None and tl.snapped not in SNAPS):
        return set()
    cm = _of(tl)
    if cm is None or not cm.tihais:
        return set()
    asked = set(cuts) if asked is None else set(asked)
    start = tl.music.start
    spans = [(x["start_s"] - start, x["landings_s"][2] - start) for x in cm.tihais]
    have = {(n.data.get("what"), n.data.get("at")) for n in notes_mod.of(tl.notes, "tala.tihai_crossed")}
    drop: set[int] = set()

    def note(what: str, at: float, a: float, b: float, extra: str) -> None:
        if (what, round(at, 2)) in have:
            return
        have.add((what, round(at, 2)))
        tl._note(notes_mod.Note(f"the {what} at {at:.2f} s runs across a tihai ({a:.1f}-{b:.1f} s), blurring its "
                                f"third landing, the strongest cut{extra}", "tala.tihai_crossed", what=what,
                                at=round(at, 2), tihai_s=[round(a, 2), round(b, 2)]))

    titles, _ = tl._fitted_titles()
    for ti in titles:
        for a, b in spans:
            if ti.at < b + 0.05 and ti.at + ti.seconds > a:
                note("title", ti.at, a, b, ": move it before or after, or keep it if you meant it")
    edges = tl.cuts()
    pending = dict(tl.dissolves)
    pending.update({i: 0.6 for i in cuts if i not in pending})
    for i, secs in pending.items():
        if not 1 <= i <= len(edges):
            continue
        c = edges[i - 1]
        for a, b in spans:
            if c - secs / 2 < b + 0.05 and c + secs / 2 > a:
                if i in asked or i in tl.dissolves:
                    note("dissolve", c, a, b, ": kept because it was asked for")
                else:
                    drop.add(i)
                    note("dissolve", c, a, b, ": left hard; ask for it by number to keep it")
    return drop

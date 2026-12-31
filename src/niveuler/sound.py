# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Songs as maps you can cut to, and a mix bus that lands at the right loudness (decisions D20, D21).

    >>> song = analyze("meri_kahani.mp3")
    >>> print(song)                     # tempo, beats, bars, phrase changes, drops
    >>> song.snap(13.2, to="bar")       # the nearest bar start, for a cut
    >>> mix = Mix(220.5)
    >>> mix.place(audio.read("meri_kahani.mp3", start=12.3), at_s=11.7,
    ...           curve=([1.3, 6.3, 10.7, 12.3], [-20, -13, -6, 0]), label="Meri Kahani")
    >>> out = mix.render(target_lufs=-14)   # measured with EBU R128, peaks kept under -1 dBFS
    >>> out.write_plan("mix.wav").apply()

The analysis is the year-end film's own (onset strength by spectral flux, tempo by autocorrelation,
beats by Ellis's dynamic programming), rewritten on numpy alone and cached by file content.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from . import _codec, audio, cache
from .catalog import sha256
from .result import Result

ASR, HOP, NFFT = 22050, 512, 2048
FPS = ASR / HOP
# How regular the onsets must be to count as a beat: the onset curve's autocorrelation at the chosen period,
# as a share of its energy. Measured (D49): a click track and the example song 0.73-0.74; silence 0, steady
# hiss 0.03, random hits 0.06. Below this the song map has no beats and says so (review finding 10).
PULSE_MIN = 0.2
# The same test inside 8 s windows (median over the song) reads higher on everything, so it has its own bar.
# Measured (D50): non-music windows up to 0.114 (dense random hits); drifting or swung music 0.34 and up.
PULSE_MIN_LOCAL = 0.25
FORMAT = 11  # 11: beat refinement keeps time (its 22-sample blocks were read as whole ms, 0.2% early). 10: a changing tempo followed beat by beat (0.1.4). 9: harmony cuts look 0.6 s either side for the attack. 8: harmony changes as phrases when there is no beat (classical, ambient; 0.1.2). 7: pulse judged in windows, tempo changes kept. 6: no beats without a pulse. 5: curve has "busy" (onset density) for pacing. Bump whenever the analysis changes, so old cached maps are recomputed (D21)


# ---------------------------------------------------------------- analysis

def _stft_mag(y: np.ndarray) -> np.ndarray:
    win = np.hanning(NFFT).astype(np.float32)
    # Centre each frame on its time stamp (frame i is at i * HOP / ASR). Without this padding every
    # beat came out about 70 ms early, because a frame was timed from the start of its window (D21).
    y = np.pad(y, (NFFT // 2, NFFT // 2), mode="reflect" if len(y) > NFFT // 2 else "constant")
    if len(y) < NFFT:
        y = np.pad(y, (0, NFFT - len(y)))
    frames = 1 + (len(y) - NFFT) // HOP
    out = np.empty((frames, NFFT // 2 + 1), np.float32)
    for a in range(0, frames, 2048):  # in blocks, so a long song never builds one huge index array
        b = min(frames, a + 2048)
        idx = np.arange(NFFT)[None, :] + HOP * np.arange(a, b)[:, None]
        out[a:b] = np.abs(np.fft.rfft(y[idx] * win, axis=1))
    return out


def _smooth(x: np.ndarray, n: int) -> np.ndarray:
    return np.convolve(x, np.ones(n) / n, mode="same")


def _onset_env(S: np.ndarray) -> np.ndarray:
    L = np.log1p(100 * S)
    flux = np.concatenate([[0.0], np.maximum(0, np.diff(L, axis=0)).sum(1)])
    flux = flux - _smooth(flux, 32)
    flux = np.maximum(flux, 0)
    return flux / (flux.std() + 1e-9)


def _tempo(oe: np.ndarray, lo: float = 70, hi: float = 180, prior: float = 115) -> tuple[float, float]:
    n = len(oe)
    f = np.fft.rfft(oe - oe.mean(), 2 * n)
    ac = np.fft.irfft(np.abs(f) ** 2)[:n]
    lags = np.arange(1, n)
    bpm = 60 * FPS / lags
    ok = (bpm >= lo) & (bpm <= hi)
    if not ok.any():
        return 0.0, 0.0
    w = np.exp(-0.5 * (np.log2(bpm / prior) / 0.9) ** 2)  # gentle preference for common tempi
    i = np.argmax((ac[1:] * w)[ok])
    lag = lags[ok][i]
    # refine to a fractional lag by fitting a parabola through the peak
    a, b, c = ac[lag - 1], ac[lag], ac[min(lag + 1, n - 1)]
    d = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) != 0 else 0.0
    lagf = lag + float(np.clip(d, -0.5, 0.5))
    return 60 * FPS / lagf, lagf


def _pulse(oe: np.ndarray, period: float) -> float:
    """How strongly the onsets repeat at `period` frames: 0 (no pulse) to 1 (a metronome)."""
    n = len(oe)
    o = oe - oe.mean()
    e = float(np.dot(o, o))
    if period <= 0 or e < 1e-12 or n < 2 * period:
        return 0.0
    ac = np.fft.irfft(np.abs(np.fft.rfft(o, 2 * n)) ** 2)[:n]
    return float(ac[int(round(period))] / ac[0])


def _windows(oe: np.ndarray, lo: float, hi: float, near: float, secs: float = 8.0) -> list[tuple[float, float, float]]:
    """(centre in s, bpm, pulse) for each 8 s window, hop 4 s. A tempo that drifts over a song is steady
    inside one window, so the windows see a pulse that one test over the whole song misses (QA round 2,
    finding 6). Each window's tempo is moved by octaves to the one nearest `near`, so 60 and 120 agree."""
    n, hop = int(secs * FPS), int(secs * FPS / 2)
    out = []
    for a in range(0, max(1, len(oe) - n + 1), hop):
        w = oe[a:a + n]
        if len(w) < n:
            break
        bpm, per = _tempo(w, lo, hi)
        if per <= 0:
            continue
        if near > 0:
            while bpm > near * 1.414:
                bpm /= 2
            while bpm < near / 1.414:
                bpm *= 2
        out.append(((a + n / 2) / FPS, float(bpm), _pulse(w, per)))
    return out


def _local_period(wins: list, n: int) -> np.ndarray | None:
    """Each frame's beat period, from the windows' tempi (centre in s, bpm), held at the ends and interpolated
    between; None when they agree within 6% (one tempo is then the better grid: windows jitter by a few per cent
    on a steady song)."""
    t = np.array([w[0] for w in wins]) * FPS
    b = np.array([w[1] for w in wins])
    if b.max() <= b.min() * 1.06:
        return None
    return 60 * FPS / np.interp(np.arange(n), t, b)


def _beats(oe: np.ndarray, period, tight: float = 100) -> np.ndarray:
    """Ellis (2007) dynamic-programming beat tracker. Returns beat frames. `period` is one beat period in frames,
    or one for every frame (0.1.4): a tempo that changes by section or speeds up is followed beat by beat instead of
    forced onto one grid."""
    n = len(oe)
    per = np.broadcast_to(np.asarray(period, np.float64), (n,)) if n else np.zeros(0)
    if n == 0 or float(np.min(per)) <= 0 or n < 2 * float(per.mean()):
        return np.array([], int)
    score = oe.astype(np.float64).copy()
    back = np.full(n, -1)
    for i in range(n):
        period = float(per[i])
        lo, hi = max(0, int(i - 2 * period)), int(i - period / 2)
        if hi <= lo:
            continue
        prev = np.arange(lo, hi)
        pen = -tight * np.log((i - prev) / period) ** 2
        j = int(np.argmax(score[prev] + pen))
        score[i] = oe[i] + score[prev[j]] + pen[j]
        back[i] = prev[j]
    tail = min(n, int(2 * float(per[-1])))
    i = int(np.argmax(score[-tail:])) + n - tail
    out = []
    while i >= 0:
        out.append(i)
        i = back[i]
    return np.array(out[::-1])


def _refine(y: np.ndarray, times: np.ndarray, reach: float = 0.05) -> np.ndarray:
    """Move each beat to the sharpest rise in a 1 ms loudness envelope within +-reach seconds.

    Frame-based onsets react as a hit enters the analysis window, so they run early (about 36 ms
    at these settings). The envelope's steepest rise is where the hit actually is (D21). A beat with
    no clear rise nearby (a soft passage) keeps its frame time."""
    step = ASR // 1000
    n = len(y) // step
    if n < 10 or not len(times):
        return times
    e = np.abs(y[: n * step]).reshape(n, step).max(1)          # 1 ms peak envelope
    e = np.convolve(e, np.ones(3) / 3, mode="same")
    d = np.diff(e, prepend=e[0])
    out = times.copy()
    per_s = ASR / step                                          # blocks a second: 1002.3, not 1000 (0.1.4)
    r = int(reach * per_s)
    typical = np.median(np.abs(d)) + 1e-9
    for k, t in enumerate(times):
        c = int(t * per_s)
        a, b = max(0, c - r), min(n, c + r + 1)
        if b - a < 3:
            continue
        j = a + int(np.argmax(d[a:b]))
        if d[j] > 8 * typical:  # a clear hit, not noise
            out[k] = j / per_s
    return out


def _features(S: np.ndarray) -> np.ndarray:
    """Per-frame timbre and harmony: 12 pitch-class energies plus 8 log-spaced band energies."""
    freqs = np.fft.rfftfreq(NFFT, 1 / ASR)
    ok = (freqs > 60) & (freqs < 4000)
    pc = (np.round(12 * np.log2(freqs[ok] / 440)) % 12).astype(int)
    C = np.stack([S[:, ok][:, pc == k].sum(1) for k in range(12)], 1)
    C = C / (np.linalg.norm(C, axis=1, keepdims=True) + 1e-9)
    edges = np.geomspace(40, ASR / 2, 9)
    B = np.stack([S[:, (freqs >= a) & (freqs < b)].sum(1) for a, b in zip(edges[:-1], edges[1:])], 1)
    B = np.log1p(B)
    B = (B - B.mean(0)) / (B.std(0) + 1e-9)
    return np.concatenate([C, 0.5 * B], 1)


def _novelty(F: np.ndarray, half: int = 8) -> np.ndarray:
    """Foote's checkerboard novelty on a cosine self-similarity matrix of beat features."""
    n = len(F)
    if n < 2 * half + 2:
        return np.zeros(n)
    Fn = F / (np.linalg.norm(F, axis=1, keepdims=True) + 1e-9)
    Sm = Fn @ Fn.T
    g = np.exp(-0.5 * (np.linspace(-1.5, 1.5, 2 * half)) ** 2)
    k = np.outer(g, g) * np.outer(np.r_[-np.ones(half), np.ones(half)], np.r_[-np.ones(half), np.ones(half)])
    nov = np.zeros(n)
    for i in range(half, n - half):
        nov[i] = np.sum(Sm[i - half:i + half, i - half:i + half] * k)
    return np.maximum(nov, 0)


def _peaks(x: np.ndarray, min_gap: int, thresh: float) -> list[int]:
    cand = [i for i in range(1, len(x) - 1) if x[i] >= x[i - 1] and x[i] >= x[i + 1] and x[i] > thresh]
    cand.sort(key=lambda i: -x[i])
    keep: list = []
    for i in cand:
        if all(abs(i - j) >= min_gap for j in keep):
            keep.append(i)
    return sorted(keep)


class SongMap(Result):
    """What a song offers an editor: tempo, beat and bar times, phrase changes, drops and a loudness curve."""

    kind = "song_map"

    def __init__(self, path, file_id, duration_s, bpm, beats, bars, phrases, drops, curve, cached=False, tempi=()):
        self.path, self.file_id, self.duration_s, self.bpm = str(path), file_id, duration_s, bpm
        self.beats, self.bars, self.phrases, self.drops = list(beats), list(bars), list(phrases), list(drops)
        self.curve = curve  # DataFrame: t_s, db (RMS in dB), busy (onset density), every 0.5 s
        self.cached = cached
        self.tempi = [list(x) for x in tempi]   # [time s, BPM] in 8 s windows with a clear pulse
        self.lines: list | None = None          # sung lines (start, end), with follow="voice" (0.1.4)
        self.voice_confidence: float | None = None

    @property
    def tempo_range(self) -> tuple[float, float] | None:
        """(lowest, highest) local tempo when it varies by more than 15% across the song, else None."""
        if len(self.tempi) < 2:
            return None
        b = sorted(x[1] for x in self.tempi)
        k = max(1, len(b) // 10) if len(b) >= 5 else 0          # ignore the odd window that misheard (QA round 3)
        lo, hi = b[k], b[-1 - k]
        return (lo, hi) if hi > lo * 1.15 else None

    def snap(self, t: float, to: str = "beat") -> float:
        """The nearest beat, bar start or phrase change to time t (seconds)."""
        grid = {"beat": self.beats, "bar": self.bars, "phrase": self.phrases}[to]
        if not grid:
            return float(t)
        g = np.asarray(grid)
        return float(g[np.argmin(np.abs(g - t))])

    def between(self, a: float, b: float, what: str = "beat") -> list[float]:
        """The song's beats (or bars, phrases or drops: `what`) from `a` up to, but not including, `b` seconds."""
        grid = {"beat": self.beats, "bar": self.bars, "phrase": self.phrases, "drop": self.drops}[what]
        return [t for t in grid if a <= t < b]

    def _fields(self) -> dict:
        return {"path": self.path, "file_id": self.file_id, "duration_s": self.duration_s, "bpm": self.bpm,
                "beats": self.beats, "bars": self.bars, "phrases": self.phrases, "drops": self.drops,
                "curve": self.curve, "cached": self.cached, "tempi": self.tempi,
                **({"lines": [list(s) for s in self.lines], "voice_confidence": self.voice_confidence}
                   if self.lines is not None else {})}

    def __str__(self) -> str:
        def at(ts):
            return ("at " + ", ".join(f"{t:.1f}" for t in ts[:8]) + (" ..." if len(ts) > 8 else "") + " s") if ts \
                else "none found"
        cached = " (from cache)" if self.cached else ""
        if not self.beats and self.phrases:
            return (f"{Path(self.path).name}: {self.duration_s:.1f} s, no steady beat (slow or free time), so cuts "
                    f"follow the harmony instead{cached}\n  {len(self.phrases)} harmony changes: {at(self.phrases)}\n"
                    f"  cut on them with tl.snap(\"phrase\")")
        if not self.beats:
            return (f"{Path(self.path).name}: {self.duration_s:.1f} s, no beat found (silence, speech or no steady "
                    f"pulse), so cuts cannot follow it{cached}")
        changes = ""
        if self.tempo_range:
            lo, hi = self.tempo_range
            changes = f"\n  tempo changes between {lo:.0f} and {hi:.0f} BPM: the beats follow it (0.1.4)"
        return (f"{Path(self.path).name}: {self.duration_s:.1f} s, {self.bpm:.1f} BPM, {len(self.beats)} beats, "
                f"{len(self.bars)} bars{cached}{changes}\n"
                f"  phrase changes: {at(self.phrases)}\n"
                f"  drops: {at(self.drops)}")


def _harmony_changes(S: np.ndarray, oe: np.ndarray, block_s: float = 0.5, min_gap_s: float = 3.0) -> list[float]:
    """Where the harmony moves, for music with no beat to cut on (a slow piano piece, a choir, ambient): Foote
    novelty on pitch-class energy in half-second blocks, each change moved to the strongest note attack within
    0.6 s, so a cut lands with the new chord rather than just before it (0.1.2)."""
    nb = max(1, int(round(block_s * FPS)))
    F = _features(S)[:, :12]                                   # harmony only: timbre barely moves in a solo piece
    n = len(F) // nb
    if n < 16:
        return []
    Fb = F[:n * nb].reshape(n, nb, 12).mean(1)
    nov = _novelty(Fb, half=4)
    gap = max(1, int(round(min_gap_s / block_s)))
    idx = _peaks(nov, min_gap=gap, thresh=nov.mean() + 0.3 * nov.std())
    reach = int(0.6 * FPS)      # a half-second block can centre a change late: look either side
    out = []
    for i in idx:
        c = int(i * nb + nb // 2)
        a, b = max(0, c - reach), min(len(oe), c + reach + 1)
        if b <= a:
            out.append(round(c / FPS, 3))
            continue
        out.append(round(float((a + int(np.argmax(oe[a:b]))) / FPS), 3))   # the new chord's own attack
    return sorted(set(out))


def analyze(path, *, bpm_range: tuple[float, float] = (70, 180), system: str | None = None,
            tala: str | None = None, follow: str | None = None) -> SongMap:
    """Map a song for editing. Cached by the file's content, so the second call is instant.

    `system="hindustani"` (or a `tala=` such as "teentaal") also reads the cycle (0.1.4): the map gains `cycles`,
    one row per avartan with sam, khali, matras, laya and confidence, plus tihais and held notes (nyas). It is
    cached apart, so a map asked for without them is the same as before. See niveuler._tala for what it hears.

    `follow="voice"` (0.1.4) makes the map follow a singer: `m.lines` holds each sung line or taan as (start, end),
    `m.voice_confidence` how sure that is, and beats, bars and phrases lose every point inside a line while bars
    and phrases gain each line's landing, so whatever snaps to them never cuts a line, only lands with it. See
    niveuler._follow for what it hears."""
    if follow not in (None, "voice"):
        raise ValueError(f"follow is \"voice\" or None, not {follow!r}")
    m = _analyze(path, bpm_range=bpm_range)
    if system is not None or tala is not None:
        from . import _tala
        m = _tala.attach(m, system=system, tala=tala)
    if follow == "voice":
        m = _follow_voice(m)
    return m


def _follow_voice(m: SongMap) -> SongMap:
    """The map with its grids cleared inside sung lines and the landings added; the lines are cached by content."""
    from . import _follow, config
    key = cache.root() / "songs" / f"{m.file_id[:32]}-voice-{_follow.FORMAT}.json"
    if key.exists():
        d = json.loads(key.read_text(encoding="utf-8"))
        spans, conf = [tuple(s) for s in d["lines"]], d["confidence"]
    else:
        spans, conf = _follow.lines(m.path)
        key.parent.mkdir(parents=True, exist_ok=True)
        config.write_text_atomic(key, json.dumps({"lines": [list(s) for s in spans], "confidence": conf}))
    m.beats = [b for b in m.beats if not _follow.inside(b, spans)]
    m.bars = _follow.follow(m.bars, spans) if m.bars else []
    m.phrases = _follow.follow(m.phrases, spans)
    m.lines, m.voice_confidence = list(spans), conf
    return m


def _analyze(path, *, bpm_range: tuple[float, float] = (70, 180)) -> SongMap:
    src = Path(path).expanduser().resolve()
    fid = sha256(src)
    cdir = cache.root() / "songs"
    cdir.mkdir(parents=True, exist_ok=True)
    key = cdir / f"{fid[:32]}-{int(bpm_range[0])}-{int(bpm_range[1])}.json"
    if key.exists():
        d = json.loads(key.read_text(encoding="utf-8"))
        if d.get("format") == FORMAT:
            return SongMap(src, fid, d["duration_s"], d["bpm"], d["beats"], d["bars"], d["phrases"], d["drops"],
                           pd.DataFrame(d["curve"]), cached=True, tempi=d.get("tempi", []))

    y = audio.read(src, sr=ASR, channels=1)[:, 0]
    dur = len(y) / ASR
    S = _stft_mag(y)
    oe = _onset_env(S)
    bpm, period = _tempo(oe, *bpm_range)
    steady = _pulse(oe, period) >= PULSE_MIN
    # with no steady tempo overall the song-wide estimate is unreliable, so windows fold to the usual 115
    wins = _windows(oe, *bpm_range, near=bpm if steady else 115.0)
    strong = [w for w in wins if w[2] >= PULSE_MIN_LOCAL]
    local = float(np.median([w[2] for w in wins])) if wins else 0.0
    tempi: list = []
    if not steady and local < PULSE_MIN_LOCAL:
        bpm, period = 0.0, 0.0                       # silence, hiss, speech: nothing to cut on
    else:
        tempi = [[round(t, 1), round(b, 1)] for t, b, _ in strong]
        if not steady:                               # tempo wanders: track at the typical local one
            bpm = float(np.median([b for _, b, _ in strong]))
            period = 60 * FPS / bpm
    # a tempo that changes (by section, a laya speeding up) is followed: each frame's beat period from the windows
    # around it, so the tracker bends with the music instead of holding the median (0.1.4)
    local_period = _local_period(strong, len(oe)) if bpm > 0 and len(strong) >= 2 else None
    bf = _beats(oe, local_period if local_period is not None else period,
                tight=60 if local_period is not None else 100)
    beats: list = _refine(y, bf / FPS).round(3).tolist() if len(bf) else []

    bars: list = []
    if len(bf) >= 8:  # bar phase: the offset (0-3) whose every-fourth beat carries the most onset energy
        strength = oe[np.clip(bf, 0, len(oe) - 1)]
        phase = int(np.argmax([strength[k::4].sum() for k in range(4)]))
        bars = beats[phase::4]

    phrases: list = []
    drops: list = []
    if len(bf) >= 24:
        F = _features(S)
        Fb = np.array([F[a:b].mean(0) if b > a else F[a] for a, b in zip(bf[:-1], bf[1:])])
        nov = _novelty(Fb, half=8)
        idx = _peaks(nov, min_gap=8, thresh=nov.mean() + 0.5 * nov.std())
        phrases = [beats[i] for i in idx]
        if bars:  # snap to a bar start when one is within a beat
            spb = 60 / bpm
            phrases = [min(bars, key=lambda b: abs(b - t)) if min(abs(b - t) for b in bars) <= spb else t for t in phrases]
        rms = np.sqrt(_smooth(y ** 2, HOP)[::HOP][:len(oe)] + 1e-12)
        db_b = np.array([20 * np.log10(rms[a:b].mean() + 1e-9) if b > a else -90 for a, b in zip(bf[:-1], bf[1:])])
        rise = np.array([db_b[i:i + 4].mean() - db_b[i - 4:i].mean() if 4 <= i <= len(db_b) - 4 else 0.0
                         for i in range(len(db_b))])
        # a drop is the beat with the biggest rise inside each run of beats rising more than 6 dB
        i = 0
        while i < len(rise):
            if rise[i] > 6:
                j = i
                while j + 1 < len(rise) and rise[j + 1] > 6:
                    j += 1
                k = i + int(np.argmax(rise[i:j + 1]))
                if not drops or beats[k] - drops[-1] >= 8 * 60 / bpm:
                    drops.append(beats[k])
                i = j + 1
            else:
                i += 1
    if not beats and dur >= 20:
        phrases = _harmony_changes(S, oe)
    step = int(0.5 * ASR)
    t = np.arange(0, len(y), step)
    db = [20 * np.log10(np.sqrt(np.mean(y[i:i + step] ** 2)) + 1e-9) for i in t]
    # how busy the music is: mean onset strength in each half second (hits, strums, syllables), for pacing
    of = (t / HOP).astype(int)
    busy = [float(oe[a:a + step // HOP].mean()) if a < len(oe) else 0.0 for a in of]
    curve = pd.DataFrame({"t_s": (t / ASR).round(2), "db": np.round(db, 1), "busy": np.round(busy, 3)})
    m = SongMap(src, fid, round(dur, 3), round(float(bpm), 2), beats, bars, sorted(set(phrases)), drops, curve,
                tempi=tempi)
    from . import config
    config.write_text_atomic(key, json.dumps({"format": FORMAT, **{k: v for k, v in m._fields().items()
                                                                  if k not in ("path", "cached")},
                                              "curve": curve.to_dict(orient="records")}))
    return m


# ---------------------------------------------------------------- mixing

def env(n: int, fade_in: int = 0, fade_out: int = 0) -> np.ndarray:
    """A gain envelope of n samples, shaped (n, 1), with equal-power (sine) fades."""
    e = np.ones(n, np.float32)
    if fade_in > 0:
        k = min(fade_in, n)
        e[:k] *= np.sin(np.linspace(0, np.pi / 2, k)).astype(np.float32)
    if fade_out > 0:
        k = min(fade_out, n)
        e[n - k:] *= np.cos(np.linspace(0, np.pi / 2, k)).astype(np.float32)
    return e[:, None]


CODEC_NAMES = {c: k.name for c, k in _codec.SOUND.items()}   # from the one codec table (0.1.4)


class Mix:
    """A bus of fixed length in a channel layout: the theme's (`channels`, stereo unless changed) or the one given.
    Place clips on it; render at a target loudness.

    A clip in another layout is moved into the mix's by `niveuler.layouts`: stereo stays in the front pair, mono
    goes to the centre speaker when there is one, surround folds down to stereo with the ITU gains. Every
    placement is recorded in `events` (what, where, how loud, source, licence) so a mix can be written into a
    manifest and rebuilt.

    Clips go on tracks (0.1.3), as in a desk or a DAW: `place(..., track="dialogue")`, and `track(...)` sets a
    track's volume, mute, solo, volume automation and the bus it feeds. Buses ("dialogue", "music", "effects", or any
    name) come out as stems with the finished mix, so a film can be delivered as a mix and its parts.

        >>> mix.place(door, 4.0, track="effects", pan="rear left")             # a sound placed in the room
        >>> mix.place(car, 2.0, track="effects", pan=([0, 3], [-90, 90]))        # one that drives past
        >>> mix.track("music", gain_db=-3, automation=([10, 12], [0, -12]))     # a dip under a line
        >>> mix.track("effects", mute=True); mix.track("dialogue", solo=True)
    """

    def __init__(self, duration_s: float, sr: int = audio.SR, *, layout: str | None = None):
        from . import layouts
        from .theme import get
        self.layout = layouts.get(layout if layout is not None else get().channels)
        n = int(round(duration_s * sr))
        audio.check_size(n, self.layout.n, f"a {duration_s:.0f} s mix")
        self.sr, self.duration_s, self.n = sr, duration_s, n
        self._buffers: dict[str, np.ndarray] = {}       # one per track, made when a clip first lands on it
        self._version: dict[str, int] = {}               # bumped on every placement, so effects rerun only on change
        self._fx_cache: dict = {}
        self.tracks: dict[str, Track] = {}
        self.bus_fx: dict[str, tuple] = {}               # effects on a bus, after its tracks are summed (0.1.3)
        self.events: list[dict] = []
        self.ambience: tuple | None = None               # (level_db, room, tracks): reverb in the rear speakers

    def room(self, level_db: float = -18.0, *, room: str = "hall", tracks=("music", "effects")) -> bool:
        """A room in the rear speakers (0.1.3): the reverb of `tracks`, summed to mono, sent only to the surround
        speakers (each its own decorrelated tail), `level_db` under the tracks, and delivered as its own "room"
        stem. False, and nothing added, when the layout has no rear speakers (mono, stereo)."""
        from . import dsp
        if room not in dsp.ROOMS:
            raise ValueError(f"no room called {room!r}; rooms are {', '.join(dsp.ROOMS)}")
        if not any(sp[0] in "BS" for sp in self.layout.speakers):
            self.ambience = None
            return False
        self.ambience = (float(level_db), room, tuple(tracks))
        return True

    def _room_stem(self, playing: dict[str, np.ndarray]) -> np.ndarray | None:
        from . import dsp
        level_db, room, tracks = self.ambience        # type: ignore[misc]
        src = [playing[t] for t in tracks if t in playing]
        if not src:
            return None
        rear = [i for i, sp in enumerate(self.layout.speakers) if sp[0] in "BS"]
        key = ("room", self.ambience, tuple((t, self._version.get(t, 0), self.tracks[t]) for t in tracks
                                             if t in playing))
        if key not in self._fx_cache:
            mono = np.asarray(0.5 * sum(x.sum(1) for x in src), np.float32)[:, None]   # a stereo pair's average
            ir = dsp._room_ir({**dsp.ROOMS[room], "predelay": max(dsp.ROOMS[room]["predelay"], 20)}, len(rear),
                              self.sr, seed=11)
            if ir.shape[1] > 1:     # half shared: wide, yet never opposite, so it can't cancel in the fold-down
                shared = ir.mean(1, keepdims=True)
                shared *= np.sqrt((ir ** 2).sum() / ir.shape[1] / max(float((shared ** 2).sum()), 1e-12))
                ir = (0.7 * shared + 0.714 * ir).astype(np.float32)
            wet = dsp._convolve(np.repeat(mono, len(rear), 1), ir) * np.float32(10 ** (level_db / 20))
            out = np.zeros((self.n, self.layout.n), np.float32)
            out[:, rear] = wet[:self.n]
            self._fx_cache = {k: v for k, v in self._fx_cache.items() if k[0] != "room"}
            self._fx_cache[key] = out
        return self._fx_cache[key]

    def track(self, name: str = "main", *, gain_db: float | None = None, mute: bool | None = None,
              solo: bool | None = None, bus: str | None = None,
              automation: tuple[list[float], list[float]] | None = None, effects=None) -> Track:
        """A track's settings, made or changed: volume (dB), mute, solo (when any track is soloed only soloed tracks
        play), the bus it feeds (its own name unless set), volume automation (times in seconds from the start of
        the mix, gains in dB, joined linearly and held at the ends), and `effects` (`nl.dsp` effects or setting
        names, run in order before the volume, as a desk's inserts are; `[]` removes them). Unset arguments keep
        what the track had."""
        from . import dsp
        t = self.tracks.get(name) or Track(name)
        changes: dict[str, object] = {k: v for k, v in dict(gain_db=gain_db, mute=mute, solo=solo, bus=bus,
                                                             automation=automation).items() if v is not None}
        if effects is not None:
            changes["effects"] = tuple(dsp.chain(effects))
        if automation is not None:
            from . import _keys
            if not (isinstance(automation, (list, tuple)) and len(automation) == 2):
                raise ValueError("automation is (times, gains in dB): the same number of each, times in order")
            ts, dbs = automation
            try:
                ts = _keys.times("automation", list(ts), list(dbs), 1e6, max_keys=10000, noun="gains in dB")
            except ValueError as e:
                raise ValueError(f"automation is (times, gains in dB): the same number of each, times in order ({e})") from None
            changes["automation"] = (tuple(ts), tuple(float(v) for v in dbs))   # hashable
        t = replace(t, **changes)                       # type: ignore[arg-type]
        self.tracks[name] = t
        return t

    def removed(self, track: str):
        """What `track`'s effects take away (0.1.4): its sound before them minus after, to listen to (a
        `dsp.Removed`, written with `.plan(path)`), with how much went and where."""
        from . import dsp
        if track not in self.tracks:
            raise ValueError(f"no track called {track!r}; tracks are {', '.join(self.tracks) or 'none yet'}")
        x = self._buffers.get(track)
        if x is None:
            x = np.zeros((self.n, self.layout.n), np.float32)
        fx = list(self.tracks[track].effects)
        if not fx:
            return dsp.Removed(np.zeros_like(x), self.sr, 0.0, [], f"{track} (no effects)")
        return dsp.removed(x, fx, self.sr, what=f"the {track} track's effects")

    def bus_effects(self, name: str, effects) -> tuple:
        """Effects on bus `name` (a reverb shared by every effects track, a compressor on the dialogue), run after
        its tracks are summed and before it joins the mix. `[]` removes them."""
        from . import dsp
        self.bus_fx[name] = tuple(dsp.chain(effects))
        return self.bus_fx[name]

    def _with_fx(self, key, x: np.ndarray, fx: tuple) -> np.ndarray:
        if not fx:
            return x
        if key not in self._fx_cache:
            from . import dsp
            self._fx_cache = {k: v for k, v in self._fx_cache.items() if k[0] != key[0]}   # one result per track/bus
            self._fx_cache[key] = dsp.apply(x, list(fx), self.sr)
        return self._fx_cache[key]

    def _track_audio(self, name: str) -> np.ndarray:
        t, x = self.tracks[name], self._buffers.get(name)
        if x is None:
            return np.zeros((self.n, self.layout.n), np.float32)
        x = self._with_fx(("track:" + name, self._version.get(name, 0), t.effects), x, t.effects)
        g = np.float32(10 ** (t.gain_db / 20))
        if t.automation is not None:
            ts, dbs = t.automation
            tt = np.arange(self.n, dtype=np.float32) / self.sr
            return x * (g * 10 ** (np.interp(tt, ts, dbs) / 20)).astype(np.float32)[:, None]
        return x * g

    def _playing(self) -> list[str]:
        solo = [n for n, t in self.tracks.items() if t.solo]
        return [n for n, t in self.tracks.items() if not t.mute and (not solo or n in solo)]

    def stems(self) -> dict[str, np.ndarray]:
        """Each bus as it plays in the mix (track volumes, automation, mute and solo applied), before the mix's
        loudness gain and limiter. The stems add up to `bus`."""
        out: dict[str, np.ndarray] = {}
        feeds: dict[str, list] = {}
        for name in self._playing():
            b = self.tracks[name].bus or name
            x = self._track_audio(name)
            out[b] = out[b] + x if b in out else x
            feeds.setdefault(b, []).append((name, self._version.get(name, 0), self.tracks[name]))
        for b, fx in self.bus_fx.items():
            if b in out and fx:
                out[b] = self._with_fx(("bus:" + b, tuple(feeds[b]), fx), out[b], fx)
        if self.ambience is not None:
            tracks = {n: self._track_audio(n) for n in self.ambience[2] if n in self._playing()}
            r = self._room_stem(tracks)
            if r is not None:
                out["room"] = r
        return out

    @property
    def bus(self) -> np.ndarray:
        """Everything that plays, summed: the mix before its loudness gain and limiter."""
        x = np.zeros((self.n, self.layout.n), np.float32)
        for st in self.stems().values():
            x += st
        return x

    def place(self, x, at_s: float, *, gain_db: float = 0.0, fade_in: float = 0.0, fade_out: float = 0.0,
              curve: tuple[list[float], list[float]] | None = None, label: str = "", source: str | None = None,
              licence: str | None = None, track: str = "main",
              pan: float | str | tuple[list[float], list] | None = None) -> dict:
        """Add a clip at `at_s` seconds on `track`. `curve` = (times in seconds from the clip's start, gains in dB),
        joined linearly, for rises and dips. A clip starting before 0 or running past the end is trimmed.

        `pan` places the clip in the room instead of keeping its own channels: an angle in degrees (0 ahead, -90
        left, 180 behind) or a name ("left", "rear right", "behind"), or keyframes (times from the clip's start,
        angles) for a sound that moves; angles are joined linearly as written, so (0, 270) turns right round the
        back while (0, -90) turns left. The clip is summed to mono first, then panned with equal power."""
        from . import layouts
        if pan is not None and not isinstance(pan, str) and np.ndim(pan) == 0:
            pan = float(pan)  # type: ignore[arg-type]  # a numpy number is an angle, not keyframes
        if pan is None:
            x = layouts.convert(x, self.layout)
        else:
            x = self._pan(layouts.convert(x, "mono"), pan)
        if track not in self.tracks:
            self.track(track)
        a = int(round(at_s * self.sr))
        lo, hi = max(0, -a), min(len(x), self.n - a)
        if hi <= lo:
            raise ValueError(f"'{label or 'clip'}' at {at_s:.2f} s does not overlap the {self.duration_s:.1f} s mix")
        g = env(len(x), int(fade_in * self.sr), int(fade_out * self.sr)) * np.float32(10 ** (gain_db / 20))
        if curve is not None:
            ts, dbs = curve
            t = np.arange(len(x), dtype=np.float32) / self.sr
            g = g * (10 ** (np.interp(t, ts, dbs) / 20)).astype(np.float32)[:, None]
        assert g.shape == (len(x), 1), g.shape  # a wrong shape here once broadcast a mix to 31 GB
        if track not in self._buffers:
            self._buffers[track] = np.zeros((self.n, self.layout.n), np.float32)
        self._version[track] = self._version.get(track, 0) + 1
        self._buffers[track][a + lo:a + hi] += x[lo:hi] * g[lo:hi]
        ev = {"label": label, "source": source, "at_s": round(at_s, 4), "track": track,
              "pan": pan if pan is None or isinstance(pan, (int, float, str)) else [list(pan[0]), list(pan[1])],
              "layout": self.layout.name, "length_s": round(len(x) / self.sr, 4),
              "gain_db": gain_db, "fade_in_s": fade_in, "fade_out_s": fade_out, "curve": bool(curve), "licence": licence}
        self.events.append(ev)
        return ev

    def _pan(self, mono: np.ndarray, pan) -> np.ndarray:
        from . import layouts
        from .timeline import _check_pan
        _check_pan(pan)                                  # the same limits as the timeline's (simplify review)
        if isinstance(pan, (int, float, str)):
            return mono * layouts.pan_gains(self.layout, [layouts.place(self.layout, pan)])
        n = len(mono)
        out = np.empty((n, self.layout.n), np.float32)
        ts, angs = pan
        angs = [layouts.place(self.layout, v) for v in angs]
        step = self.sr                                   # a second at a time, so a long moving sound stays small
        for i in range(0, n, step):
            t = np.arange(i, min(n, i + step), dtype=np.float64) / self.sr
            out[i:i + len(t)] = mono[i:i + len(t)] * layouts.pan_gains(self.layout, np.interp(t, ts, angs))
        return out

    def _masking(self, stems: dict[str, np.ndarray]) -> list[str]:
        """Sound effects the music buries or that jump out of it (0.1.3): each effect's loudest 50 ms (its hit,
        wherever it falls in the sound, so a riser is judged at its peak, not its quiet start) against the music's
        level over the half second around it. More than 6 dB under is hard to hear; more than 20 dB over startles."""
        if "effects" not in stems or "music" not in stems:
            return []
        fx, mu = stems["effects"].sum(1), stems["music"].sum(1)
        w, out = max(1, int(0.05 * self.sr)), []
        for ev in self.events:
            if ev["track"] != "effects":
                continue
            a = max(0, int(ev["at_s"] * self.sr))
            b = min(self.n, a + int(min(ev["length_s"], 30.0) * self.sr))
            if b - a < w:
                continue
            k = (b - a) // w
            levels = (fx[a:a + k * w].reshape(k, w) ** 2).mean(1)
            hit = a + int(np.argmax(levels)) * w
            e = 10 * np.log10(float(levels.max()) + 1e-12)
            lo, hi = max(0, hit - self.sr // 4), min(self.n, hit + w + self.sr // 4)
            m = 10 * np.log10(float((mu[lo:hi] ** 2).mean()) + 1e-12)
            if m < -60:
                continue
            name, at = ev["label"] or "sound effect", hit / self.sr
            if e - m < -6:
                out.append(f"the sound {name} at {at:.2f} s is {m - e:.0f} dB under the music there and will be hard "
                           f"to hear: raise its gain_db or dip the music (tl.volume)")
            elif e - m > 20:
                out.append(f"the sound {name} at {at:.2f} s is {e - m:.0f} dB over the music there and may startle: "
                           f"lower its gain_db")
        return out

    def render(self, target_lufs: float | None | str = "theme", ceiling_db: float | None = None,
               deliver: str | None = "theme", codec: str | None = None, ceiling_why: str = "") -> MixResult:
        """The finished mix. Gain is set so the EBU R128 integrated loudness hits the target (the theme's
        loudness, -14 LUFS unless changed; None leaves the level alone). Peaks above `ceiling_db` are
        caught by a transparent limiter, at most theme.max_limit_db deep; beyond that the whole mix is
        held lower and the note says by how much, because squashing a mix flat is worse than a quieter one.

        `deliver` is the widest layout the destination plays (the theme's max_channels unless given; None for the
        mix's own), and `codec` the one it will be encoded with (AC-3 carries at most 5.1). A wider mix is folded
        down first, with the ITU gains, and its loudness and peaks are then set on what is delivered, so a 5.1
        mix sent to Instagram lands at -14 LUFS in stereo (0.1.3). A note says so. `ceiling_why` explains the
        ceiling in the limiter's note (" (-1 dB, less 1 dB because AAC can push peaks up that much)").

        Notes carry kinds (0.1.4): "mix.held", "mix.limited", "mix.fold_down", "mix.quiet", "mix.delivered",
        "mix.silent"."""
        from . import layouts
        from .notes import Note, without
        from .theme import get, pick
        if target_lufs == "theme":
            target_lufs = get().loudness
        if deliver == "theme":
            deliver = get().max_channels
        ceiling_db = pick(ceiling_db, "ceiling_db")
        stems = self.stems()
        notes, gain = self._masking(stems), 0.0
        out = layouts.delivered(self.layout, deliver, codec)
        if out.name != self.layout.name:
            stems = {b: layouts.convert(st, out, self.layout) for b, st in stems.items()}
            by_destination = deliver is not None and layouts.get(deliver).name == out.name
            why = (f"the destination plays {out.name} at most" if by_destination else
                   f"{CODEC_NAMES.get(codec or '', codec)} carries at most {out.name}")
            how = ("ITU-R BS.775: centre and surrounds -3 dB, LFE left out" if out.n <= 2 else
                   "each speaker into its nearest; 7.1's side and back surrounds share 5.1's surrounds")
            notes.append(Note(f"mixed in {self.layout.name}, delivered in {out.name}: {why}, so the mix was folded "
                              f"down ({how}) before its loudness was set", "mix.delivered", mixed=self.layout.name,
                              delivered=out.name))
        x = np.zeros((self.n, out.n), np.float32)
        for st in stems.values():
            x += st
        if target_lufs is not None:
            L = audio.loudness(x, self.sr)
            if L["integrated_lufs"] is None:
                notes.append(Note("the mix is silent; no loudness gain applied", "mix.silent"))
            else:
                gain = target_lufs - L["integrated_lufs"]
        raw_pk = 20 * np.log10(max(float(true_peaks(x).max()), 1e-9))
        kept = None
        if target_lufs is not None and gain > 0 and L["integrated_lufs"] is not None:
            # dynamics kept (0.1.4): a wide-ranging film or a live hall is raised only as far as its own peaks allow,
            # never limited to reach a platform's level, unless the theme says dynamics="platform"
            dyn = get().dynamics
            lra = L.get("range_lu") or 0.0
            live = "audience" in self._buffers and "audience" in self._playing()
            wide = lra >= 15 and self.duration_s >= 20      # a range measured on a few seconds is mostly fades
            if dyn == "keep" or (dyn == "auto" and (wide or live)):
                room = ceiling_db - raw_pk       # may be below 0: lowered to fit, never limited
                if room < gain - 0.5:
                    why = ('dynamics="keep"' if dyn == "keep" else
                           f"its loudness range is {lra:.0f} LU" if wide else "it is a live hall")
                    kept = (why, gain, gain - room, lra)
                    gain = room
        pk = raw_pk + gain
        if pk > ceiling_db:
            most = get().max_limit_db
            over = pk - ceiling_db
            if over > most:  # more than the limiter may take: lower everything by the rest
                gain -= over - most
                notes.append(Note(f"held {over - most:.1f} dB under the target: the peaks would need more than "
                                  f"{most:.0f} dB of limiting", "mix.held", held_db=round(over - most, 2)))
            x *= np.float32(10 ** (gain / 20))
            x, depth = limit(x, ceiling_db, self.sr)
            if depth > 0.05:
                notes.append(Note(f"limited peaks by up to {depth:.1f} dB to stay under {ceiling_db:.0f} dBFS"
                                  f"{ceiling_why}", "mix.limited", depth_db=round(depth, 2), ceiling_db=ceiling_db))
        else:
            x *= np.float32(10 ** (gain / 20))
        if out.n > 2 and get().protect_fold_down:   # what a phone or TV playing stereo hears stays under the ceiling too
            g = limiter_gain(layouts.convert(x, "stereo", out), ceiling_db, self.sr)
            if g is not None:
                x *= g[:, None]
                depth = float(-20 * np.log10(max(float(g.min()), 1e-9)))
                if depth > 0.05:
                    notes.append(Note(f"held the stereo fold-down under {ceiling_db:.0f} dBFS too: every channel "
                                      f"limited by up to {depth:.1f} dB where the folded speakers add up "
                                      f"(protect_fold_down)", "mix.fold_down", depth_db=round(depth, 2)))
        L = audio.loudness(x, self.sr)
        got = L["integrated_lufs"]
        # measured after the limiter, which takes loudness away with the peaks (review finding 11)
        goal = None if target_lufs is None else float(target_lufs)
        if kept is not None and got is not None and goal is not None:
            why, wanted, attacks_db, lra = kept
            notes.append(Note(f"kept the dynamics ({why}): {got:.1f} LUFS, not {goal:.0f}. Reaching {goal:.0f} LUFS "
                              f"would have raised the soft passages {wanted:.1f} dB and limited the attacks by "
                              f'{attacks_db:.1f} dB; set dynamics="platform" in the theme to push it',
                              "mix.dynamics", lufs=round(got, 2), target=goal, attacks_db=round(attacks_db, 2),
                              range_lu=round(lra, 1)))
        elif goal is not None and got is not None and got < goal - 0.5:
            notes = without(notes, "mix.held")                  # the fold-down's note stays
            notes.append(Note(f"{got:.1f} LUFS, {goal - got:.1f} dB below the target of {goal:.0f} LUFS: "
                              f"the peaks allow no more (QA 3.1 expects within 1 dB, or this note)", "mix.quiet",
                              lufs=round(got, 2), target=goal))
        # the stems keep the mix's gain but are scaled only when read or written (0.1.4): no second copy of every
        # stem is held; the limiter acts on the sum alone
        return MixResult(x, self.sr, L, gain, notes, pd.DataFrame(self.events), layout=out.name, stems=stems,
                         stem_gain_db=gain)


def _max_filter(r: np.ndarray, width: int) -> np.ndarray:
    """Running maximum over a centred window, in O(n log width) with shifted copies."""
    out = r.copy()
    span = 1
    while span < width:
        step = min(span, width - span)
        shifted = np.empty_like(out)
        shifted[:-step], shifted[-step:] = out[step:], out[-1]
        np.maximum(out, shifted, out=out)
        span += step
    half = width // 2  # centre the window
    return np.concatenate([np.full(half, out[0]), out[:len(out) - half]]) if half else out


def true_peaks(x: np.ndarray, taps: int = 16) -> np.ndarray:
    """Per-sample peak including the waveform between samples (4x oversampled with a Hann-windowed sinc),
    the way EBU R128 true peak sees it; a mix that clears this will not clip after lossy encoding."""
    x2 = x if x.ndim == 2 else x[:, None]
    n = len(x2)
    k = np.arange(-taps + 1, taps + 1)
    peak = np.abs(x2).max(1)
    xp = np.pad(x2, ((taps - 1, taps), (0, 0)))
    for ph in (0.25, 0.5, 0.75):
        h = (np.sinc(k - ph) * np.hanning(2 * taps + 2)[1:-1]).astype(np.float32)
        y = np.zeros_like(x2)
        for i, hk in enumerate(h):
            y += hk * xp[i:i + n]
        np.maximum(peak, np.abs(y).max(1), out=peak)
    return peak


def limiter_gain(x: np.ndarray, ceiling_db: float, sr: int = audio.SR, window_s: float = 0.02) -> np.ndarray | None:
    """The limiter's gain for each sample (1 where nothing is over `ceiling_db`), or None when no peak is over.
    `limit` applies it; the fold-down guard applies the gain worked out on the stereo fold to every channel."""
    c = np.float32(10 ** (ceiling_db / 20))
    peak = true_peaks(x)
    need = np.maximum(0, 1 - c / np.maximum(peak, 1e-9)).astype(np.float32)   # gain reduction each sample needs
    if need.max() <= 0:
        return None
    L = max(1, int(window_s * sr))
    r = _max_filter(need, 2 * L)
    k = np.ones(L, np.float32) / L
    r = np.convolve(r, k, mode="same")   # a centred average of a 2L max always covers the need
    return (1 - np.minimum(r, 1)).astype(np.float32)


def limit(x: np.ndarray, ceiling_db: float, sr: int = audio.SR, window_s: float = 0.02) -> tuple[np.ndarray, float]:
    """A transparent true-peak limiter: the gain is lowered smoothly around each peak (20 ms look-ahead and
    release), never more than the peak needs, judging peaks between samples too. Returns the audio and
    the deepest reduction in dB."""
    c = np.float32(10 ** (ceiling_db / 20))
    g = limiter_gain(x, ceiling_db, sr, window_s)
    if g is None:
        return x, 0.0
    y = x * (g[:, None] if x.ndim == 2 else g)
    np.clip(y, -c, c, out=y)  # guard against rounding at the very edge
    return y, float(-20 * np.log10(max(g.min(), 1e-9)))


def _safe(name: str) -> str:
    return re.sub(r"[^\w.-]+", "_", name).strip("._") or "stem"


@dataclass(frozen=True)
class Track:
    """One track's settings in a Mix (0.1.3)."""

    name: str
    gain_db: float = 0.0
    mute: bool = False
    solo: bool = False
    bus: str | None = None                                  # None: the track is its own bus
    automation: tuple[list[float], list[float]] | None = None
    effects: tuple = ()                                     # nl.dsp effects, run before the volume


class MixResult(Result):
    """A rendered mix: the audio, its measured loudness, the gain applied, notes, and every placement."""

    kind = "mix"

    def __init__(self, audio_: np.ndarray, sr: int, loudness: dict, gain_db: float, notes: list[str],
                 events: pd.DataFrame, layout: str = "stereo", stems: dict[str, np.ndarray] | None = None,
                 stem_gain_db: float = 0.0):
        self.audio, self.sr, self.loudness, self.gain_db, self.notes, self.events = audio_, sr, loudness, gain_db, notes, events
        self.layout = layout
        self._stems, self._stem_k = stems or {}, np.float32(10 ** (stem_gain_db / 20))

    @property
    def stems(self) -> dict[str, np.ndarray]:
        """Each bus as the mix heard it, at the mix's loudness gain (scaled on reading: only the unscaled stems are
        kept)."""
        return {b: st * self._stem_k for b, st in self._stems.items()} if self._stem_k != 1 else dict(self._stems)

    def write_plan(self, path, *, bits: int = 24, overwrite: bool = False, codec: str | None = None):
        """A plan to write the mix in its layout, the format chosen by the name (audio.write_plan): .wav, .aif,
        .flac, .m4a (AAC, or codec="alac"), .aac, .mp3, .opus, .ac3 or .eac3. A lossy file's peaks are measured
        after encoding and held under the theme's ceiling; a format that carries fewer channels (MP3: stereo)
        gets the ITU fold-down, with a note."""
        from pathlib import Path

        from . import layouts
        from .theme import get
        x, notes = self.audio, []
        most = audio.FORMAT_MAX.get(Path(path).suffix.lower())
        if most is not None and layouts.get(self.layout).n > layouts.get(most).n:
            x = layouts.convert(x, most, self.layout)
            notes.append(f"{audio.OUT_FORMATS[Path(path).suffix.lower()]} carries at most {most}, so the "
                         f"{self.layout} mix was folded down (ITU-R BS.775)")
        lossy = Path(path).suffix.lower() in audio.LOSSY
        plan = audio.write_plan(x, path, sr=self.sr, bits=bits, overwrite=overwrite, codec=codec,
                                ceiling_db=get().ceiling_db if lossy else None)
        plan.notes[:0] = notes
        return plan

    def stems_plan(self, folder, *, bits: int = 24, suffix: str = ".wav", overwrite: bool = False, mne: bool = False):
        """A plan to write each bus as its own file (`dialogue.wav`, `music.wav`, ...) in `folder`, at the mix's
        loudness gain. The limiter worked on the whole mix, so the stems are unlimited: summed, they are the mix
        before its limiter, and a stem can peak above the ceiling. 32-bit float keeps every peak; the default
        24 bits clips anything over 0 dBFS. `mne=True` adds `mne.wav`, music and effects: every bus but dialogue,
        summed, for a version in another language (0.1.5)."""
        from pathlib import Path

        from .plan import Plan
        if not self._stems:
            raise ValueError("this mix has no stems: place clips on tracks first")
        folder = Path(folder).expanduser()
        plans = [audio.write_plan(st * self._stem_k, folder / f"{_safe(b)}{suffix}", sr=self.sr, bits=bits,
                                  overwrite=overwrite) for b, st in self._stems.items()]
        if mne:
            rest = [st for b, st in self._stems.items() if b != "dialogue"]
            if rest:
                plans.append(audio.write_plan(np.sum(rest, axis=0) * self._stem_k, folder / f"mne{suffix}", sr=self.sr,
                                              bits=bits, overwrite=overwrite))
        return Plan(f"write {len(plans)} stems", overwrite=overwrite, steps=[s for p in plans for s in p.steps])

    def _fields(self) -> dict:
        return {"duration_s": len(self.audio) / self.sr, "sr": self.sr, "layout": self.layout, "loudness": self.loudness,
                "gain_db": self.gain_db, "peak_db": audio.peak_db(self.audio), "notes": self.notes, "events": self.events}

    def __str__(self) -> str:
        L = self.loudness
        lufs = f"{L['integrated_lufs']:.1f} LUFS" if L["integrated_lufs"] is not None else "silent"
        lines = [f"mix: {len(self.audio) / self.sr:.1f} s, {self.layout}, {lufs}, peak {audio.peak_db(self.audio):.1f} dBFS, "
                 f"{len(self.events)} placements, gain {self.gain_db:+.1f} dB"]
        lines += [f"  note: {n}" for n in self.notes]
        unl = self.events[self.events.licence.isna() & self.events.source.notna()] if len(self.events) else []
        if len(unl):
            lines.append(f"  {len(unl)} placed sound(s) have no licence recorded")
        return "\n".join(lines)

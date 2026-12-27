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
from pathlib import Path

import numpy as np
import pandas as pd

from . import audio, cache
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
FORMAT = 9  # 9: harmony cuts look 0.6 s either side for the attack. 8: harmony changes as phrases when there is no beat (classical, ambient; 0.1.2). 7: pulse judged in windows, tempo changes kept. 6: no beats without a pulse. 5: curve has "busy" (onset density) for pacing. Bump whenever the analysis changes, so old cached maps are recomputed (D21)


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


def _beats(oe: np.ndarray, period: float, tight: float = 100) -> np.ndarray:
    """Ellis (2007) dynamic-programming beat tracker. Returns beat frames."""
    n = len(oe)
    if period <= 0 or n < 2 * period:
        return np.array([], int)
    score = oe.astype(np.float64).copy()
    back = np.full(n, -1)
    for i in range(n):
        lo, hi = max(0, int(i - 2 * period)), int(i - period / 2)
        if hi <= lo:
            continue
        prev = np.arange(lo, hi)
        pen = -tight * np.log((i - prev) / period) ** 2
        j = int(np.argmax(score[prev] + pen))
        score[i] = oe[i] + score[prev[j]] + pen[j]
        back[i] = prev[j]
    tail = int(2 * period)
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
    r = int(reach * 1000)
    typical = np.median(np.abs(d)) + 1e-9
    for k, t in enumerate(times):
        c = int(t * 1000)
        a, b = max(0, c - r), min(n, c + r + 1)
        if b - a < 3:
            continue
        j = a + int(np.argmax(d[a:b]))
        if d[j] > 8 * typical:  # a clear hit, not noise
            out[k] = j / 1000.0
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
        grid = {"beat": self.beats, "bar": self.bars, "phrase": self.phrases, "drop": self.drops}[what]
        return [t for t in grid if a <= t < b]

    def _fields(self) -> dict:
        return {"path": self.path, "file_id": self.file_id, "duration_s": self.duration_s, "bpm": self.bpm,
                "beats": self.beats, "bars": self.bars, "phrases": self.phrases, "drops": self.drops,
                "curve": self.curve, "cached": self.cached, "tempi": self.tempi}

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
            changes = f"\n  tempo changes between {lo:.0f} and {hi:.0f} BPM: beats follow {self.bpm:.0f}, so check cuts by eye"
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


def analyze(path, *, bpm_range: tuple[float, float] = (70, 180)) -> SongMap:
    """Map a song for editing. Cached by the file's content, so the second call is instant."""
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
    bf = _beats(oe, period)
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


class Mix:
    """A bus of fixed length in a channel layout: the theme's (`channels`, stereo unless changed) or the one given.
    Place clips on it; render at a target loudness.

    A clip in another layout is moved into the mix's by `niveuler.layouts`: stereo stays in the front pair, mono
    goes to the centre speaker when there is one, surround folds down to stereo with the ITU gains. Every
    placement is recorded in `events` (what, where, how loud, source, licence) so a mix can be written into a
    manifest and rebuilt.
    """

    def __init__(self, duration_s: float, sr: int = audio.SR, *, layout: str | None = None):
        from . import layouts
        from .theme import get
        self.layout = layouts.get(layout if layout is not None else get().channels)
        n = int(round(duration_s * sr))
        audio.check_size(n, self.layout.n, f"a {duration_s:.0f} s mix")
        self.sr, self.duration_s = sr, duration_s
        self.bus = np.zeros((n, self.layout.n), np.float32)
        self.events: list[dict] = []

    def place(self, x, at_s: float, *, gain_db: float = 0.0, fade_in: float = 0.0, fade_out: float = 0.0,
              curve: tuple[list[float], list[float]] | None = None, label: str = "", source: str | None = None,
              licence: str | None = None) -> dict:
        """Add a clip at `at_s` seconds. `curve` = (times in seconds from the clip's start, gains in dB),
        joined linearly, for rises and dips. A clip starting before 0 or running past the end is trimmed."""
        from . import layouts
        x = layouts.convert(x, self.layout)
        a = int(round(at_s * self.sr))
        lo, hi = max(0, -a), min(len(x), len(self.bus) - a)
        if hi <= lo:
            raise ValueError(f"'{label or 'clip'}' at {at_s:.2f} s does not overlap the {self.duration_s:.1f} s mix")
        g = env(len(x), int(fade_in * self.sr), int(fade_out * self.sr)) * np.float32(10 ** (gain_db / 20))
        if curve is not None:
            ts, dbs = curve
            t = np.arange(len(x), dtype=np.float32) / self.sr
            g = g * (10 ** (np.interp(t, ts, dbs) / 20)).astype(np.float32)[:, None]
        assert g.shape == (len(x), 1), g.shape  # a wrong shape here once broadcast a mix to 31 GB
        self.bus[a + lo:a + hi] += x[lo:hi] * g[lo:hi]
        ev = {"label": label, "source": source, "at_s": round(at_s, 4), "layout": self.layout.name, "length_s": round(len(x) / self.sr, 4),
              "gain_db": gain_db, "fade_in_s": fade_in, "fade_out_s": fade_out, "curve": bool(curve), "licence": licence}
        self.events.append(ev)
        return ev

    def render(self, target_lufs: float | None | str = "theme", ceiling_db: float | None = None) -> MixResult:
        """The finished mix. Gain is set so the EBU R128 integrated loudness hits the target (the theme's
        loudness, -14 LUFS unless changed; None leaves the level alone). Peaks above `ceiling_db` are
        caught by a transparent limiter, at most theme.max_limit_db deep; beyond that the whole mix is
        held lower and the note says by how much, because squashing a mix flat is worse than a quieter one."""
        from .theme import get, pick
        if target_lufs == "theme":
            target_lufs = get().loudness
        ceiling_db = pick(ceiling_db, "ceiling_db")
        x = self.bus.copy()
        notes, gain = [], 0.0
        if target_lufs is not None:
            L = audio.loudness(x, self.sr)
            if L["integrated_lufs"] is None:
                notes.append("the mix is silent; no loudness gain applied")
            else:
                gain = target_lufs - L["integrated_lufs"]
        pk = 20 * np.log10(max(float(true_peaks(x).max()), 1e-9)) + gain
        if pk > ceiling_db:
            most = get().max_limit_db
            over = pk - ceiling_db
            if over > most:  # more than the limiter may take: lower everything by the rest
                gain -= over - most
                notes.append(f"held {over - most:.1f} dB under the target: the peaks would need more than "
                             f"{most:.0f} dB of limiting")
            x *= np.float32(10 ** (gain / 20))
            x, depth = limit(x, ceiling_db, self.sr)
            if depth > 0.05:
                notes.append(f"limited peaks by up to {depth:.1f} dB to stay under {ceiling_db:.0f} dBFS")
        else:
            x *= np.float32(10 ** (gain / 20))
        L = audio.loudness(x, self.sr)
        got = L["integrated_lufs"]
        # measured after the limiter, which takes loudness away with the peaks (review finding 11)
        goal = None if target_lufs is None else float(target_lufs)
        if goal is not None and got is not None and got < goal - 0.5:
            notes = [n for n in notes if not n.startswith("held ")]
            notes.append(f"{got:.1f} LUFS, {goal - got:.1f} dB below the target of {goal:.0f} LUFS: "
                         f"the peaks allow no more (QA 3.1 expects within 1 dB, or this note)")
        return MixResult(x, self.sr, L, gain, notes, pd.DataFrame(self.events), layout=self.layout.name)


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


def limit(x: np.ndarray, ceiling_db: float, sr: int = audio.SR, window_s: float = 0.02) -> tuple[np.ndarray, float]:
    """A transparent true-peak limiter: the gain is lowered smoothly around each peak (20 ms look-ahead and
    release), never more than the peak needs, judging peaks between samples too. Returns the audio and
    the deepest reduction in dB."""
    c = np.float32(10 ** (ceiling_db / 20))
    peak = true_peaks(x)
    need = np.maximum(0, 1 - c / np.maximum(peak, 1e-9)).astype(np.float32)   # gain reduction each sample needs
    if need.max() <= 0:
        return x, 0.0
    L = max(1, int(window_s * sr))
    r = _max_filter(need, 2 * L)
    k = np.ones(L, np.float32) / L
    r = np.convolve(r, k, mode="same")   # a centred average of a 2L max always covers the need
    g = (1 - np.minimum(r, 1)).astype(np.float32)
    y = x * (g[:, None] if x.ndim == 2 else g)
    np.clip(y, -c, c, out=y)  # guard against rounding at the very edge
    return y, float(-20 * np.log10(max(g.min(), 1e-9)))


class MixResult(Result):
    """A rendered mix: the audio, its measured loudness, the gain applied, notes, and every placement."""

    kind = "mix"

    def __init__(self, audio_: np.ndarray, sr: int, loudness: dict, gain_db: float, notes: list[str],
                 events: pd.DataFrame, layout: str = "stereo"):
        self.audio, self.sr, self.loudness, self.gain_db, self.notes, self.events = audio_, sr, loudness, gain_db, notes, events
        self.layout = layout

    def write_plan(self, path, *, bits: int = 24, overwrite: bool = False):
        return audio.write_plan(self.audio, path, sr=self.sr, bits=bits, overwrite=overwrite)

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

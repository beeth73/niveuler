# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Sync by waveform and multicam (issue #7, minimum viable in 0.1.5).

Two recordings of one moment share their sound. Each is read as a loudness envelope (RMS at ENV_RATE a second, so a
long take costs little), and the offset is where the envelopes' normalised cross-correlation peaks. A peak that does
not stand well clear of the rest is not a match, and is reported as unmatched rather than guessed.

Multicam: angles synced to the first, cut over one continuous sound (the first angle's, or a separate recording)
that is never edited. Not yet: choosing angles by what is in them; keeping accompanists in frame by detection (for
now the angles are shown whole, fit="contain", so nobody is cropped out)."""
from __future__ import annotations

from pathlib import Path

import numpy as np

ENV_RATE = 100           # envelope samples a second: offsets to 10 ms
READ_SR = 8000
MAX_SYNC_S = 3 * 3600.0  # longest recording read for syncing
MIN_CONFIDENCE = 0.35    # how far the best peak must stand above the rest (0 none, 1 alone)


def _envelope(path, seconds: float | None = None) -> np.ndarray:
    from . import audio
    x = audio.read(path, sr=READ_SR, channels=1, dur=min(seconds or MAX_SYNC_S, MAX_SYNC_S))[:, 0]
    step = READ_SR // ENV_RATE
    x = x[: len(x) // step * step].reshape(-1, step)
    e = np.log1p(50 * np.sqrt((x ** 2).mean(1)))        # loudness, so a quiet camera mic still lines up
    return (e - e.mean()) / (e.std() + 1e-9)


def offset(a, b) -> tuple[float, float]:
    """Seconds to add to a time in `b` to get the same moment in `a` (b starts that late in a), and a confidence
    from 0 to 1. Either may be a path or an envelope."""
    ea = _envelope(a) if not isinstance(a, np.ndarray) else a
    eb = _envelope(b) if not isinstance(b, np.ndarray) else b
    if len(ea) < ENV_RATE or len(eb) < ENV_RATE:
        return 0.0, 0.0
    n = 1 << int(np.ceil(np.log2(len(ea) + len(eb))))
    c = np.fft.irfft(np.fft.rfft(ea, n) * np.conj(np.fft.rfft(eb, n)), n)
    lags = np.concatenate([np.arange(0, len(ea)), np.arange(-len(eb) + 1, 0)])
    c = np.concatenate([c[: len(ea)], c[n - len(eb) + 1:]])
    overlap = np.minimum(len(ea), lags + len(eb)) - np.maximum(0, lags)
    ok = overlap >= min(len(ea), len(eb)) * 0.25        # at least a quarter of the shorter one overlapping
    score = np.where(ok, c / np.maximum(overlap, 1), -np.inf)
    i = int(np.argmax(score))
    best = float(score[i])
    away = np.abs(lags - lags[i]) > ENV_RATE              # the rest: more than a second from the peak
    rest = score[ok & away]
    second = float(rest.max()) if rest.size else 0.0
    conf = float(np.clip((best - max(second, 0.0)) / max(best, 1e-9), 0, 1)) if best > 0 else 0.0
    return round(lags[i] / ENV_RATE, 3), round(conf, 3)


def sync(video_folder, audio_folder):
    """Each video in `video_folder` matched to the recording in `audio_folder` it shares sound with, by waveform:
    a table of video, audio, offset_s (where the video starts in the recording) and confidence, and the videos and
    recordings left unmatched in `.attrs["unmatched"]`. Nothing is written or changed."""
    import pandas as pd

    from .catalog import scan
    vids, auds = scan(video_folder), scan(audio_folder)
    vroot, aroot = Path(vids.attrs["root"]), Path(auds.attrs["root"])
    videos = [vroot / p for p in vids[vids.kind == "video"].path]
    audios = [aroot / p for p in auds[auds.kind.isin(["audio", "video"])].path]
    envs = {a: _envelope(a) for a in audios}
    rows, used = [], set()
    for v in videos:
        try:
            ev = _envelope(v)
        except Exception:
            continue                                      # no sound: unmatched
        best = max(((a, *offset(envs[a], ev)) for a in audios), key=lambda r: r[2], default=None)
        if best and best[2] >= MIN_CONFIDENCE:
            rows.append((v.name, best[0].name, best[1], best[2]))
            used.add(best[0])
    df = pd.DataFrame(rows, columns=["video", "audio", "offset_s", "confidence"])
    df.attrs["unmatched"] = {"videos": sorted(v.name for v in videos if v.name not in set(df.video)),
                             "audio": sorted(a.name for a in audios if a not in used)}
    return df


def multicam(angles, *, sound=None, every: float = 4.0, size=(1920, 1080), fps: float = 25.0):
    """A cut over one continuous sound from several angles of the same moment: each angle synced to the first by
    its sound, then the picture changes angle every `every` seconds, in turn, while the sound (the first angle's,
    or `sound`, a separate recording) runs unedited underneath. Angles are shown whole, never cropped."""
    from .effects import _video_info
    from .timeline import Timeline
    paths = [Path(a).expanduser() for a in angles]
    if len(paths) < 2:
        raise ValueError("multicam needs two angles or more")
    ref = Path(sound).expanduser() if sound else paths[0]
    eref = _envelope(ref)
    starts = []
    for p in paths:
        off, conf = (0.0, 1.0) if p == ref else offset(eref, _envelope(p))
        if conf < MIN_CONFIDENCE:
            raise ValueError(f"{p.name} could not be synced to {ref.name} by sound (confidence {conf:.2f}); "
                             f"is it the same moment?")
        starts.append(off)                                # this angle's 0 is at `off` in the reference
    ends = [s + _video_info(p)["dur"] for s, p in zip(starts, paths)]
    t0, t1 = max(starts), min(ends)                       # the span every angle covers
    if t1 - t0 < every:
        raise ValueError(f"the angles overlap for only {max(0.0, t1 - t0):.1f} s")
    tl = Timeline(size=size, fps=fps)
    t, k = t0, 0
    while t < t1 - 0.5:
        n = min(every, t1 - t)
        p = paths[k % len(paths)]
        tl.add(str(p), start=round(t - starts[k % len(paths)], 3), seconds=round(n, 3), sound=False)
        t += n
        k += 1
    tl.song(str(ref), start=round(t0, 3))
    tl._note(f"multicam: {len(paths)} angles synced to {ref.name} by sound (offsets "
             f"{', '.join(f'{s:+.2f} s' for s in starts)}); render with theme fit=\"contain\" to keep every "
             f"angle whole, nobody cropped out")
    return tl


def answer(voice, instrument, *, sound=None, shortest: float = 1.5, size=(1920, 1080), fps: float = 25.0):
    """Jugalbandi, call and answer (#16, 0.1.5): two angles of one performance, synced by sound, and the picture on
    whoever is sounding: each angle's own sound is read, smoothed over half a second, and the louder one shown, with
    no shot shorter than `shortest` seconds (a quick reply stays with the one who called). The sound underneath
    (`sound`, or the voice angle's) runs unedited. Not yet: more than two performers, or judging by the picture."""
    from .effects import _video_info
    from .timeline import Timeline
    a, b = Path(voice).expanduser(), Path(instrument).expanduser()
    ref = Path(sound).expanduser() if sound else a
    eref = _envelope(ref)
    starts = []
    for p in (a, b):
        off, conf = (0.0, 1.0) if p == ref else offset(eref, _envelope(p))
        if conf < MIN_CONFIDENCE:
            raise ValueError(f"{p.name} could not be synced to {ref.name} by sound (confidence {conf:.2f}); "
                             f"is it the same performance?")
        starts.append(off)
    t0 = max(starts)
    t1 = min(s + _video_info(p)["dur"] for s, p in zip(starts, (a, b)))
    if t1 - t0 < 2 * shortest:
        raise ValueError(f"the two angles overlap for only {max(0.0, t1 - t0):.1f} s")
    env = []
    k = ENV_RATE // 2
    for s, p in zip(starts, (a, b)):                     # each angle's own loudness, on the reference's clock
        from . import audio
        x = audio.read(p, sr=READ_SR, channels=1, start=t0 - s, dur=t1 - t0)[:, 0]
        step = READ_SR // ENV_RATE
        x = x[: len(x) // step * step].reshape(-1, step)
        e = np.convolve(np.sqrt((x ** 2).mean(1)), np.ones(k) / k, mode="same")
        env.append(e)
    n = min(len(e) for e in env)
    who = (env[1][:n] > env[0][:n] * 1.12).astype(int)  # the instrument only when clearly louder
    runs, i = [], 0                                       # (angle, start, end) in envelope steps
    while i < n:
        j = i
        while j < n and who[j] == who[i]:
            j += 1
        runs.append([int(who[i]), i, j])
        i = j
    m = int(shortest * ENV_RATE)
    merged: list[list[int]] = []
    for r in runs:                                        # a run too short joins the shot before it
        if merged and (r[2] - r[1] < m or merged[-1][0] == r[0]):
            merged[-1][2] = r[2]
        else:
            merged.append(r)
    if len(merged) > 1 and merged[0][2] - merged[0][1] < m:
        merged[1][1] = merged[0][1]
        merged.pop(0)
    tl = Timeline(size=size, fps=fps)
    for side, i, j in merged:
        p, s = ((a, b)[side], starts[side])
        tl.add(str(p), start=round(t0 + i / ENV_RATE - s, 3), seconds=round((j - i) / ENV_RATE, 3), sound=False)
    tl.song(str(ref), start=round(t0, 3))
    tl._note(f"answer: {len(merged)} shots between {a.name} and {b.name}, each on whoever is sounding")
    return tl

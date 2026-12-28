# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The critic's checks for sound in more than two channels (0.1.3, decision D70).

A surround mix can be right in every speaker and still go wrong where most people hear it: folded down to stereo
on a phone or a TV, or in a subwoofer that plays only the bass. So, for quad, 5.1 and 7.1:

- every speaker's level and peak, and a speaker that never sounds (a "look": a music mix may leave the centre empty);
- a pair of speakers out of phase (left and right opposite), and sound that cancels in the stereo fold-down;
- the LFE: sound above 120 Hz, which a subwoofer's crossover takes away, and bass found only in the LFE, which
  the fold-down leaves out, so stereo listeners never hear it;
- the stereo fold-down's loudness and true peak, measured by FFmpeg at full rate as a phone would play it.

The film's sound is streamed from FFmpeg in one-second blocks at 12 kHz (enough for phase, levels and the LFE's
crossover), so a long film is never held in memory whole.
"""
from __future__ import annotations

import re
import subprocess

import numpy as np

from . import _ff, layouts

SR = 12000
SILENT_DB = -70.0          # a speaker quieter than this all film long counts as silent
ACTIVE_DB = -50.0          # a block counts as sound above this
PHASE_CORR = -0.5          # a pair this anti-correlated for PHASE_S seconds is out of phase
PHASE_S = 1.0
CANCEL_DB = -4.0           # the fold-down this much below its parts' summed power, for CANCEL_S, cancels
CANCEL_S = 2.0
LFE_HZ = 120.0             # the usual subwoofer crossover
LFE_HIGH_DB = -20.0        # LFE energy above the crossover, relative to all of it, that is worth a look
LFE_ONLY_DB = 6.0          # LFE bass this much louder than the mains' bass: stereo listeners lose most of it
PAIRS = (("FL", "FR"), ("BL", "BR"), ("SL", "SR"))


def _blocks(path: str, lay: layouts.Layout):
    w = _ff.popen(["ffmpeg", "-v", "error", "-nostdin", "-i", path, "-map", "0:a:0", "-af",
                   f"aformat=channel_layouts={lay.name},aresample={SR}", "-f", "f32le", "-"],
                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    p = w.p
    size = SR * lay.n * 4
    try:
        assert p.stdout is not None
        while True:
            buf = p.stdout.read(size)
            if not buf:
                break
            yield np.frombuffer(buf[: len(buf) // (4 * lay.n) * 4 * lay.n], np.float32).reshape(-1, lay.n)
    finally:
        if p.stdout is not None:
            p.stdout.close()
        p.wait()
        w.finish()                        # a file that stalls the decoder is stopped at the limit, not waited on


def _db(power: float) -> float:
    return 10 * np.log10(power) if power > 1e-14 else -140.0


def _spans(flags: list[bool], min_s: float) -> list[tuple[float, float]]:
    out, start = [], None
    for i, f in enumerate(flags + [False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            if i - start >= min_s:
                out.append((float(start), float(i)))
            start = None
    return out


def _fold_loudness(path: str, lay: layouts.Layout) -> dict:
    """The stereo fold-down's loudness and true peak, at the file's own rate, by FFmpeg."""
    m = layouts.matrix(lay, "stereo")
    def side(k: int) -> str:
        return "+".join(f"{m[i, k]:.6f}*c{i}" for i in range(lay.n) if m[i, k] > 0)
    af = f"aformat=channel_layouts={lay.name},pan=stereo|c0={side(0)}|c1={side(1)},ebur128=peak=true"
    r = _ff.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0", "-af", af, "-f", "null", "-"],
                capture_output=True, text=True)
    s = r.stderr[r.stderr.rfind("Summary:"):] if "Summary:" in r.stderr else ""

    def grab(label: str):
        g = re.search(rf"{label}:\s+(-?\d+(?:\.\d+)?)", s)
        v = float(g.group(1)) if g else None
        return None if v is None or v <= -70 else v
    return {"stereo_lufs": grab("I"), "stereo_true_peak_db": grab("Peak")}


def check(path: str, channels: int, ceiling_db: float):
    """(issue rows as (start, end, kind, detail), a per-speaker table, the fold-down's loudness), or None for a
    file with one or two channels or a channel count no layout has."""
    import pandas as pd
    lay = layouts.BY_CHANNELS.get(channels)
    if lay is None or lay.n <= 2:
        return None
    n = lay.n
    lfe = lay.index("LFE")
    fold = layouts.matrix(lay, "stereo").astype(np.float32)
    energy = np.zeros(n)
    peak = np.zeros(n)
    active = np.zeros(n, dtype=int)
    pair_idx = [(lay.index(a), lay.index(b), f"{a}/{b}") for a, b in PAIRS
                if lay.index(a) is not None and lay.index(b) is not None]
    anti: dict[str, list[bool]] = {name: [] for *_, name in pair_idx}
    cancel: list[bool] = []
    lfe_high = lfe_all = mains_bass = lfe_bass = 0.0
    seconds = samples = 0
    nyq = np.fft.rfftfreq(SR, 1 / SR)
    low = nyq < LFE_HZ
    for x in _blocks(path, lay):
        seconds += 1
        samples += len(x)
        e = (x.astype(np.float64) ** 2).mean(0)
        energy += e * len(x)
        peak = np.maximum(peak, np.abs(x).max(0))
        active += np.array([_db(v) > ACTIVE_DB for v in e])
        for i, j, name in pair_idx:
            both = _db(e[i]) > ACTIVE_DB and _db(e[j]) > ACTIVE_DB
            c = float(np.corrcoef(x[:, i], x[:, j])[0, 1]) if both else 0.0
            anti[name].append(both and c < PHASE_CORR)
        st = x @ fold
        parts = (e[:, None] * fold ** 2).sum(0)                    # what the fold would hold with no cancelling
        got = (st.astype(np.float64) ** 2).mean(0)
        loud = parts.sum() > 10 ** (ACTIVE_DB / 10)
        cancel.append(bool(loud and _db(got.sum()) - _db(parts.sum()) < CANCEL_DB))
        if len(x) == SR:
            spec = np.abs(np.fft.rfft(x, axis=0)) ** 2
            if lfe is not None:
                lfe_all += spec[:, lfe].sum()
                lfe_high += spec[~low, lfe].sum()
                lfe_bass += spec[low, lfe].sum()
                mains = [k for k in range(n) if k != lfe]
                mains_bass += spec[low][:, mains].sum()
    if seconds == 0:
        return None
    rms_db = [_db(v / max(1, samples)) for v in energy]
    rows: list[tuple] = []
    loud_any = max(rms_db) > SILENT_DB
    table = pd.DataFrame({"speaker": lay.speakers, "rms_db": np.round(rms_db, 1),
                          "peak_db": np.round([20 * np.log10(p) if p > 1e-7 else -140.0 for p in peak], 1),
                          "seconds_with_sound": active})
    if loud_any:
        silent = [lay.speakers[k] for k in range(n) if rms_db[k] < SILENT_DB and k != lfe]   # an empty LFE is normal
        if silent:
            rear = {"BL", "BR", "SL", "SR"}
            what = ("the mix plays from the front only" if rear & set(lay.speakers) <= set(silent)
                    else "those speakers stay quiet")
            rows.append((0.0, None, "silent channel",
                         f"{', '.join(silent)} never sound{'s' if len(silent) == 1 else ''} in this {lay.name} mix: "
                         f"{what} (fine if meant)"))
    for name, flags in anti.items():
        for a, b in _spans(flags, PHASE_S):
            rows.append((a, b, "phase", f"{name} are out of phase (left and right opposite): they cancel in the "
                                        f"stereo fold-down and sound hollow between the speakers"))
    for a, b in _spans(cancel, CANCEL_S):
        rows.append((a, b, "fold-down", f"the stereo fold-down loses over {-CANCEL_DB:.0f} dB here: channels "
                                        f"cancel when folded (a phone or TV playing stereo hears it quieter or hollow)"))
    if lfe is not None and lfe_all > 0:
        high = _db(lfe_high / lfe_all)
        if high > LFE_HIGH_DB:
            rows.append((0.0, None, "lfe", f"{10 ** (high / 10):.0%} of the LFE is above {LFE_HZ:.0f} Hz, which a "
                                           f"subwoofer's crossover takes away; keep the LFE to the deep bass"))
        if lfe_bass > 0 and _db(lfe_bass) - _db(mains_bass) > LFE_ONLY_DB:
            rows.append((0.0, None, "lfe", "most of the bass is in the LFE alone, which a stereo fold-down leaves "
                                           "out: on phones and TVs playing stereo it is gone; put the bass in the "
                                           "main channels too"))
    extra = _fold_loudness(path, lay)
    tp = extra.get("stereo_true_peak_db")
    if tp is not None and tp > 0.0:
        rows.append((0.0, None, "fold-down clip", f"the stereo fold-down peaks at {tp:.1f} dBTP, over full scale: a "
                                                  f"phone or TV folding this to stereo clips unless it lowers it"))
    elif tp is not None and tp > ceiling_db:
        rows.append((0.0, None, "fold-down peak", f"the stereo fold-down peaks at {tp:.1f} dBTP, over the "
                                                  f"{ceiling_db:.0f} dB limit (under full scale, so it does not clip)"))
    return rows, table, {**extra, "layout": lay.name}

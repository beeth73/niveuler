# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Titles with restraint (part of issue #10, minimum viable in 0.1.5): where a title should go, proposed with a reason
and placed only when asked. On a held note (the song's onsets thin), off the film's peak (not in its loudest
tenth), in the frame's empty part (the third of the picture with the least detail). Not yet: following an empty
part that moves, or a face."""
from __future__ import annotations

from pathlib import Path

import numpy as np

STEP_S = 0.5
PLACES = ("top", "center", "lower-third")


def _frame(s, t_in: float, w: int = 192, h: int = 108) -> np.ndarray:
    from PIL import Image
    if s.still:
        with Image.open(s.source) as im:
            return np.asarray(im.convert("L").resize((w, h)), np.float32)
    from .effects import _frame_at
    f = _frame_at(Path(s.source), s.start + t_in * s.speed, w, h)
    return f.mean(-1).astype(np.float32) if f.ndim == 3 else f.astype(np.float32)


def emptiest(gray: np.ndarray) -> tuple[str, list[float]]:
    """Which third of a picture (top, center, lower-third) holds the least detail, by edge strength."""
    gy, gx = np.abs(np.diff(gray, axis=0))[:, :-1], np.abs(np.diff(gray, axis=1))[:-1]
    e = gy + gx
    n = e.shape[0] // 3
    busy = [float(e[k * n:(k + 1) * n].mean()) for k in range(3)]
    return PLACES[int(np.argmin(busy))], busy


def spot(tl, seconds: float = 3.0) -> dict:
    """Where a title of `seconds` should go: {"at", "position", "why"}. Nothing is placed."""
    if tl.duration < seconds:
        raise ValueError(f"the film is {tl.duration:.1f} s, shorter than the title's {seconds:g} s: shorten the title, or add shots")
    starts = np.arange(0.5, max(0.5, tl.duration - seconds) + 1e-9, STEP_S)
    why = []
    if tl.music is not None:
        from . import sound
        c = sound.analyze(tl.music.source).curve
        t = c.t_s.to_numpy() - tl.music.start
        loud = float(np.percentile(c.db, 90))
        score = []
        for a in starts:
            m = (t >= a) & (t < a + seconds)
            if not m.any():
                score.append(np.inf)
                continue
            peak = float(c.db[m].max()) >= loud
            score.append(float(c.busy[m].mean()) + (10.0 if peak else 0.0))
        at = float(starts[int(np.argmin(score))])
        why.append("the song holds there (few new notes)" + ("" if min(score) < 10 else
                   "; every stretch touches the loudest tenth, so this is the least loud"))
        if min(score) < 10:
            why.append("away from the film's loudest tenth")
    else:
        lengths = [s.seconds for s in tl.shots]
        i = int(np.argmax(lengths))
        at = float(sum(lengths[:i]) + min(0.5, lengths[i] / 4))
        why.append("no song: on the longest shot, which gives a title room")
    mid = at + seconds / 2
    ends = np.cumsum([s.seconds for s in tl.shots])
    i = min(int(np.searchsorted(ends, mid, side="right")), len(tl.shots) - 1)
    t0 = float(ends[i - 1]) if i else 0.0
    where, busy = emptiest(_frame(tl.shots[i], at + seconds / 2 - t0))
    why.append(f"the {where.replace('-', ' ')} of shot {i + 1} is its emptiest part")
    return {"at": round(at, 2), "position": where, "shot": i + 1, "why": "; ".join(why)}

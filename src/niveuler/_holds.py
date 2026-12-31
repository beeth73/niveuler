# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""How long a shot holds (issue #11, minimum viable in 0.1.5): declared holds (ma), holding a clip until it is spent,
page turns before a reveal, the cut's rhythm against the song, and a drawn intensity curve.

Each is a small, explainable rule on shot lengths. A hold is written on the shot (`Shot.hold`, the reason), so it is
saved with the timeline and the critic leaves a frozen picture inside it alone. Not yet: the intensity curve moving
music level, silences and colour as well as shot lengths, and `rhythm` per act."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from . import notes as notes_mod

SPENT_RATE = 10          # samples a second when measuring movement and sound
SPENT_LOOK_S = 30.0      # look this far into a clip for where it is spent
SPENT_QUIET = 0.2        # below this share of the shot's peak, movement or sound counts as died down
SPENT_FOR_S = 0.8        # ... for this long
MIN_SHOT_S = 0.5         # reveal and intensity never cut a shot shorter


def _shot(tl, n: int):
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= len(tl.shots):
        raise ValueError(f"there is no shot {n!r}: shots are numbered 1 to {len(tl.shots)}")
    return tl.shots[n - 1]


def _cap(tl, s, want: float) -> float:
    """`want` seconds, or as long as a clip can run from its start."""
    return want if s.still else min(want, s.seconds + tl._room(s))


def hold(tl, shot: int, *, koma: int | None = None, seconds: float | None = None, until: str | None = None,
         why: str | None = None):
    given = [x for x in (koma, seconds, until) if x is not None]
    if len(given) != 1:
        raise ValueError("give one of koma= (frames), seconds= or until=\"spent\"")
    s = _shot(tl, shot)
    if koma is not None:
        if isinstance(koma, bool) or not isinstance(koma, int) or koma < 1:
            raise ValueError(f"koma is a number of frames, 1 or more, not {koma!r}")
        want, said = koma / tl.fps, f"a hold of {koma} koma"
    elif seconds is not None:
        if not 0 < float(seconds) <= 3600:
            raise ValueError(f"seconds must be more than 0 and at most 3600, not {seconds!r}")
        want, said = float(seconds), f"a hold of {float(seconds):g} s"
    else:
        if until != "spent":
            raise ValueError(f"until is \"spent\", not {until!r}: pass until=\"spent\" or leave it out")
        if s.still:
            raise ValueError(f"shot {shot} is a still: nothing in it dies down; give koma= or seconds=")
        want, said = spent(s), "held until its movement and sound are spent"
    got = round(_cap(tl, s, want), 3)
    if got < want - 1e-3:
        tl._note(notes_mod.Note(f"shot {shot} can hold {got:.2f} s, not {want:.2f} s: the clip ends",
                                "hold.short", shot=shot, want=round(want, 3), got=got))
    s.seconds = got
    s.hold = (why or said)[:500]
    return tl


def _series(src: Path, start: float, length: float) -> tuple[np.ndarray, np.ndarray]:
    """Movement (mean frame difference) and loudness (RMS), SPENT_RATE times a second, from `start` for `length`."""
    from . import _ff
    w, h = 32, 18
    v = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(src),
                 "-an", "-vf", f"fps={SPENT_RATE},scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                capture_output=True).stdout
    frames = np.frombuffer(v, np.uint8)[: len(v) // (w * h) * w * h].reshape(-1, w * h).astype(np.float32)
    move = np.abs(np.diff(frames, axis=0)).mean(1) if len(frames) > 1 else np.zeros(1, np.float32)
    rate = 8000
    a = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(src),
                 "-vn", "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"], capture_output=True).stdout
    x = np.frombuffer(a, np.float32)
    step = rate // SPENT_RATE
    x = x[: len(x) // step * step].reshape(-1, step) if len(x) >= step else np.zeros((1, step), np.float32)
    return move, np.sqrt((x ** 2).mean(1))


def spent(s) -> float:
    """Seconds from the shot's start to where both its movement and its sound have died down (below SPENT_QUIET of
    their peak for SPENT_FOR_S), or the whole span looked at if they never do."""
    from .effects import _video_info
    src = Path(s.source)
    length = min(SPENT_LOOK_S, max(0.1, _video_info(src)["dur"] - s.start))
    move, loud = _series(src, s.start, length)
    n = min(len(move), len(loud))
    if n < 2:
        return length
    move, loud = move[:n], loud[:n]
    quiet = (move <= SPENT_QUIET * max(move.max(), 1e-6)) & (loud <= SPENT_QUIET * max(loud.max(), 1e-9))
    run = int(SPENT_FOR_S * SPENT_RATE)
    for i in range(max(1, SPENT_RATE // 2), n - run + 1):        # at least half a second of the shot first
        if quiet[i:i + run].all():
            return round(i / SPENT_RATE + SPENT_FOR_S / 2, 3)     # cut a beat into the stillness, not at its edge
    return round(length, 3)


def breathe(tl):
    """Every clip held until it is spent (stills keep their length)."""
    for i, s in enumerate(tl.shots, 1):
        if not s.still and not s.hold:
            hold(tl, i, until="spent")
    return tl


def reveal(tl, shot: int, *, before: int = 2, quicken: float = 0.6, why: str | None = None):
    """The `before` shots ahead of the reveal play at `quicken` of their length (never under MIN_SHOT_S); the time
    saved goes to the reveal, so the film keeps its length (a clip holds only as long as it runs)."""
    if not 0 < quicken < 1:
        raise ValueError(f"quicken is between 0 and 1, not {quicken!r}: try 0.3")
    s = _shot(tl, shot)
    saved = 0.0
    for p in tl.shots[max(0, shot - 1 - before): shot - 1]:
        if p.hold:
            continue                                   # a declared hold is a choice: not quickened
        new = max(MIN_SHOT_S, round(p.seconds * quicken, 3))
        saved += p.seconds - new
        p.seconds = new
    want = s.seconds + saved
    got = round(_cap(tl, s, want), 3)
    if got < want - 1e-3:
        tl._note(notes_mod.Note(f"the reveal (shot {shot}) can hold {got:.2f} s, not {want:.2f} s: the clip ends; "
                                f"the film is {want - got:.2f} s shorter", "hold.short", shot=shot))
    s.seconds = got
    s.hold = (why or "a reveal: the shots before it quicken")[:500]
    return tl


def rhythm(tl):
    """Each shot's start and length beside the song's energy there (0 quiet to 1 loudest), as a table."""
    import pandas as pd
    if tl.music is None:
        raise ValueError("rhythm needs a song: call song() first")
    from . import sound
    m = sound.analyze(tl.music.source)
    tc, db = m.curve.t_s.to_numpy(), m.curve.db.to_numpy()
    ok = np.isfinite(db)
    lo, hi = (float(np.percentile(db[ok], 5)), float(db[ok].max())) if ok.any() else (0.0, 1.0)
    rows, t = [], 0.0
    for i, s in enumerate(tl.shots, 1):
        e = float(np.interp(tl.music.start + t + s.seconds / 2, tc, np.where(ok, db, lo)))
        rows.append((i, round(t, 3), s.seconds, round(float(np.clip((e - lo) / max(hi - lo, 1e-6), 0, 1)), 3),
                     bool(s.hold)))
        t += s.seconds
    return pd.DataFrame(rows, columns=["shot", "start_s", "seconds", "energy", "held"])


def intensity(tl, curve, *, calm: float = 1.6, tense: float = 0.5):
    """Follow a drawn intensity curve, [times in seconds, values 0 to 1]: each shot's length is scaled from `calm`
    times (at 0) to `tense` times (at 1) its length now, read at its middle. Declared holds are left alone. Where a
    clip is too short to hold as the curve asks, a note says so."""
    try:
        ts, vs = (np.asarray(c, float) for c in curve)
    except (TypeError, ValueError):
        raise ValueError("the curve is [times, values]: two lists of the same length, such as [[0, 30], [0.2, 0.9]]") from None
    if ts.ndim != 1 or ts.shape != vs.shape or len(ts) < 2 or np.any(np.diff(ts) <= 0) \
            or np.any((vs < 0) | (vs > 1)) or not np.isfinite(ts).all():
        raise ValueError("the curve is [times, values]: times rising, values from 0 to 1, at least two points")
    t, short = 0.0, []
    for i, s in enumerate(tl.shots, 1):
        mid = t + s.seconds / 2
        t += s.seconds
        if s.hold:
            continue
        k = calm + (tense - calm) * float(np.interp(mid, ts, vs))
        want = max(MIN_SHOT_S, s.seconds * k)
        got = round(_cap(tl, s, want), 3)
        if got < want - 1e-3:
            short.append(i)
        s.seconds = got
    if short:
        tl._note(notes_mod.Note(f"the footage cannot reach the curve at shot(s) {', '.join(map(str, short))}: those "
                                f"clips end before the hold it asks for", "hold.unreachable", shots=short))
    return tl

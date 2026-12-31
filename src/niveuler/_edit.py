# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Changing a cut once it is made (0.1.4): the edit verbs behind Timeline.remove, move, swap, trim, split, replace
and insert, and Timeline.diff.

Every verb builds the new list of shots together with where each new shot came from: the old shot and the offset
into it. Everything that hangs on the cut follows through that record. A title pinned to a shot follows the shot.
Anything placed at a time in the film (sound effects, narration, captions, volume keyframes, titles not pinned)
follows the stretch of picture it sat on. A dissolve stays with a cut between the same two shots. What sat on
removed picture is dropped, and a note says so; nothing moves silently (the outside review of 0.1.4: a cut that
cannot be changed is only ever a first draft).
"""
from __future__ import annotations

import difflib
from dataclasses import replace as _replace
from fractions import Fraction
from pathlib import Path
from typing import Any

import pandas as pd

from .notes import Note
from .result import Result

EPS = 1e-6


def shot_number(tl, n, what: str = "shot") -> int:
    """A 1-based shot number, checked; returns the 0-based index."""
    if isinstance(n, bool) or not isinstance(n, int):
        raise ValueError(f"{what} is a shot number (1 for the first), not {n!r}")
    if not 1 <= n <= len(tl.shots):
        raise ValueError(f"there is no shot {n}: the cut has {len(tl.shots)} shot(s)")
    return n - 1


def _starts(shots) -> list[float]:
    out, t = [], 0.0
    for s in shots:
        out.append(t)
        t += s.seconds
    return out


def commit(tl, new_shots: list, origins: list, words: str, kind: str, **data) -> None:
    """Replace tl.shots with `new_shots`, carrying everything that hangs on the cut. `origins[j]` is (old index,
    offset) for a shot that came from old shot `index` starting `offset` seconds into it (negative when the new
    shot starts earlier), or None for a new shot."""
    old, old_starts = tl.shots, _starts(tl.shots)
    new_starts = _starts(new_shots)
    dropped: list[str] = []

    def remap(t: float) -> float | None:
        """Where old film time `t` is now, or None when its picture was removed."""
        if not old:
            return None
        k = next((i for i in range(len(old)) if old_starts[i] - EPS <= t < old_starts[i] + old[i].seconds - EPS),
                 len(old) - 1 if t <= old_starts[-1] + old[-1].seconds + EPS else None)
        if k is None:
            return None
        o = t - old_starts[k]
        for j, org in enumerate(origins):
            if org is None or org[0] != k:
                continue
            lo = org[1]
            if max(lo, 0.0) - EPS <= o <= min(lo + new_shots[j].seconds, old[k].seconds) + EPS:
                return new_starts[j] + (o - lo)
        return None

    first_from: dict[int, int] = {}                     # old index -> first new index made from it
    for j, org in enumerate(origins):
        if org is not None:
            first_from.setdefault(org[0], j)

    titles = []
    for t in tl.titles:
        if t.shot is not None:
            jt = first_from.get(t.shot - 1)
            if jt is None:
                dropped.append(f"the title \"{t.words[:40]}\" sat on shot {t.shot}, which was removed")
                continue
            titles.append(_replace(t, shot=jt + 1))
        else:
            at = remap(t.at)
            if at is None:
                dropped.append(f"the title \"{t.words[:40]}\" at {t.at:.2f} s sat on removed picture")
                continue
            titles.append(_replace(t, at=at))

    cues = []
    for c in tl.cues:
        at = remap(c.at)
        if at is None:
            dropped.append(f"the sound {Path(c.source).name} at {c.at:.2f} s sat on removed picture")
            continue
        cues.append(_replace(c, at=at))

    layers = []
    for x in tl.layers:                                 # a layer stays on the picture it began on
        at = remap(x.at)
        if at is None:
            dropped.append(f"the layer {Path(x.source).name} at {x.at:.2f} s began on removed picture")
            continue
        layers.append(_replace(x, at=at))

    songs = []
    for s in tl.songs:                                  # further songs come in on the picture they came in on
        at = remap(s.at)
        if at is None or at <= 0:
            dropped.append(f"the song {Path(s.source).name} came in at {s.at:.2f} s, on removed picture")
            continue
        songs.append(_replace(s, at=at))

    voices, captions = [], []
    for v in tl.voices:
        at = remap(v.at)
        if at is None:
            dropped.append(f"the narration {Path(v.source).name} starting at {v.at:.2f} s began on removed picture")
            continue
        voices.append(_replace(v, at=at))
    for a, b, words in tl.captions:
        na, nb = remap(a), remap(b)
        if na is None:
            continue                                    # its narration line was dropped with its picture
        captions.append((na, nb if nb is not None and nb > na else na + (b - a), words))

    levels = {}
    for track, (ts, gs) in tl.levels.items():
        kept = [(remap(t), g) for t, g in zip(ts, gs)]
        kept = sorted((t, g) for t, g in kept if t is not None)
        if len(kept) < len(ts):
            dropped.append(f"{len(ts) - len(kept)} volume keyframe(s) on {track} sat on removed picture")
        if kept:
            levels[track] = [[t for t, _ in kept], [g for _, g in kept]]

    dissolves = {}
    for cut, secs in tl.dissolves.items():              # cut i is between old shots i and i + 1 (1-based)
        pair = (cut - 1, cut)
        jd = next((j for j in range(len(new_shots) - 1) if origins[j] is not None and origins[j + 1] is not None
                   and (origins[j][0], origins[j + 1][0]) == pair), None)
        if jd is None:
            dropped.append(f"the {secs:.1f} s dissolve between shots {cut} and {cut + 1}: those shots no longer meet")
            continue
        dissolves[jd + 1] = secs

    moved_cuts = [round(t, 6) for t in tl.cuts()] != [round(t, 6) for t in _starts(new_shots)[1:]]
    tl.shots, tl.titles, tl.cues, tl.voices, tl.captions = new_shots, titles, cues, voices, captions
    tl.levels, tl.dissolves, tl.mixed = levels, dissolves, None
    tl.songs = sorted(songs, key=lambda s: s.at)
    tl.layers = layers
    tl.edits.append(Note(words, kind, **data))
    del tl.edits[:-1000]
    for d in dropped:
        tl._note(Note(f"{words}: {d}; dropped", "edit.dropped"))
    if moved_cuts and tl.snapped:
        tl._note(Note(f"{words}: the cuts are no longer on the song's {tl.snapped}s; call tl.snap() again to "
                      f"put them back", "edit.unsnapped", was=tl.snapped))
        tl.snapped = None


def name(s) -> str:
    return Path(s.source).name


# ---------------------------------------------------------------- the verbs

def remove(tl, shots) -> None:
    idx = sorted({shot_number(tl, n) for n in shots})
    if len(idx) == len(tl.shots):
        raise ValueError("that would remove every shot; a cut needs at least one")
    gone = set(idx)
    new = [s for i, s in enumerate(tl.shots) if i not in gone]
    origins = [(i, 0.0) for i in range(len(tl.shots)) if i not in gone]
    which = ", ".join(f"{i + 1} ({name(tl.shots[i])})" for i in idx)
    commit(tl, new, origins, f"removed shot{'s' if len(idx) > 1 else ''} {which}", "edit.remove",
           shots=[i + 1 for i in idx], ids=[tl.shots[i].id for i in idx])


def move(tl, shot, to) -> None:
    i, j = shot_number(tl, shot), shot_number(tl, to, "to")
    order = list(range(len(tl.shots)))
    order.insert(j, order.pop(i))
    commit(tl, [tl.shots[k] for k in order], [(k, 0.0) for k in order],
           f"moved shot {shot} ({name(tl.shots[i])}) to {to}", "edit.move", shot=shot, to=to, id=tl.shots[i].id)


def swap(tl, a, b) -> None:
    i, j = shot_number(tl, a), shot_number(tl, b)
    order = list(range(len(tl.shots)))
    order[i], order[j] = order[j], order[i]
    commit(tl, [tl.shots[k] for k in order], [(k, 0.0) for k in order],
           f"swapped shots {a} ({name(tl.shots[i])}) and {b} ({name(tl.shots[j])})", "edit.swap", shots=[a, b])


def trim(tl, shot, *, head: float = 0.0, tail: float = 0.0, seconds: float | None = None) -> None:
    from . import _probe
    from .timeline import MAX_SECONDS, _num
    i = shot_number(tl, shot)
    s = tl.shots[i]
    head = _num("head", head, -MAX_SECONDS, MAX_SECONDS)
    tail = _num("tail", tail, -MAX_SECONDS, MAX_SECONDS)
    length = s.seconds - head - tail
    if seconds is not None:
        if tail:
            raise ValueError("give tail or seconds, not both: seconds sets the length, tail trims the end")
        length = _num("seconds", seconds, 0.0, MAX_SECONDS, lo_open=True)
    start = s.start if s.still else s.start + head
    if start < -EPS:
        raise ValueError(f"shot {shot} starts {s.start:.2f} s into {name(s)}: its head can grow by at most that much")
    if length <= 0.04:
        raise ValueError(f"that leaves shot {shot} {length:.2f} s long; a shot needs at least a frame or two")
    if length > MAX_SECONDS:
        raise ValueError(f"a shot is at most {MAX_SECONDS:.0f} s")
    if not s.still:
        dur = _probe.av_fields(Path(s.source)).get("dur_s") if Path(s.source).is_file() else None
        if dur and start + length > float(dur) + 0.02:
            raise ValueError(f"{name(s)} is {float(dur):.2f} s long: shot {shot} can run to its end at most "
                             f"({float(dur) - start:.2f} s from {start:.2f} s)")
    new = list(tl.shots)
    new[i] = _replace(s, start=max(0.0, start), seconds=length)
    origins = [(k, 0.0) for k in range(len(tl.shots))]
    origins[i] = (i, head if not s.still else (head if head > 0 else head))
    how = []
    if head:
        how.append(f"{abs(head):.2f} s {'off' if head > 0 else 'onto'} its head")
    if seconds is not None:
        how.append(f"to {length:.2f} s")
    elif tail:
        how.append(f"{abs(tail):.2f} s {'off' if tail > 0 else 'onto'} its tail")
    commit(tl, new, origins, f"trimmed shot {shot} ({name(s)}) {' and '.join(how) or 'by nothing'}", "edit.trim",
           shot=shot, head=head, tail=tail, seconds=round(length, 6), id=s.id)


def split(tl, shot, at: float) -> None:
    from .timeline import MAX_SECONDS, _num
    i = shot_number(tl, shot)
    s = tl.shots[i]
    at = _num("at", at, 0.0, MAX_SECONDS, lo_open=True)
    if not 0.04 < at < s.seconds - 0.04:
        raise ValueError(f"split at a time inside shot {shot}: between 0.04 and {s.seconds - 0.04:.2f} s into it")
    first = _replace(s, seconds=at, tail=0.0)
    second = _replace(s, start=s.start if s.still else s.start + at, seconds=s.seconds - at, lead=0.0,
                      id=_child_id(tl, s.id))
    new = tl.shots[:i] + [first, second] + tl.shots[i + 1:]
    origins = [(k, 0.0) for k in range(i)] + [(i, 0.0), (i, at)] + [(k, 0.0) for k in range(i + 1, len(tl.shots))]
    commit(tl, new, origins, f"split shot {shot} ({name(s)}) at {at:.2f} s", "edit.split", shot=shot, at=at,
           id=s.id, new_id=second.id)


def _child_id(tl, parent: str) -> str:
    ids = {s.id for s in tl.shots}
    n = 2
    while f"{parent}.{n}" in ids:
        n += 1
    return f"{parent}.{n}"


def _made(tl, source, **add) -> Any:
    """A shot as Timeline.add would make it (every check included), not yet in the cut."""
    before = list(tl.shots)
    try:
        tl.add(source, **add)
        return next(s for s in tl.shots if all(s is not b for b in before))
    finally:
        tl.shots[:] = before


def before_the_end(tl) -> int:
    """Where a shot added at "the end" goes: before the ending's black and the disclosure card, which stay last
    (a shot added after tl.end() or tl.disclose() came after them; found in review)."""
    j = len(tl.shots)
    while j and tl.shots[j - 1].id in ("ending", "disclosure"):
        j -= 1
    return j


def replace(tl, shot, source, *, start: float = 0.0, seconds: float | None = None, **add) -> None:
    i = shot_number(tl, shot)
    old = tl.shots[i]
    made = _made(tl, source, start=start, seconds=old.seconds if seconds is None else seconds, **add)
    made = _replace(made, id=old.id)
    new = list(tl.shots)
    new[i] = made
    commit(tl, new, [(k, 0.0) for k in range(len(tl.shots))],
           f"replaced shot {shot} ({name(old)}) with {name(made)}", "edit.replace", shot=shot, id=old.id)
    if made.seconds < (old.seconds if seconds is None else seconds) - 1e-3:
        tl._note(Note(f"shot {shot}: {name(made)} has only {made.seconds:.2f} s from {made.start:.2f} s, so the "
                      f"shot is shorter than asked", "edit.short"))


def insert(tl, source, *, before: int | None = None, **add) -> None:
    j = before_the_end(tl) if before is None else shot_number(tl, before, "before")
    put(tl, _made(tl, source, **add), j)


def put(tl, made, j: int) -> None:
    """Put a made shot in the cut as shot j + 1; the shots after it move along."""
    new = tl.shots[:j] + [made] + tl.shots[j:]
    origins = [(k, 0.0) for k in range(j)] + [None] + [(k, 0.0) for k in range(j, len(tl.shots))]
    commit(tl, new, origins, f"inserted {name(made)} as shot {j + 1}", "edit.insert", shot=j + 1, id=made.id)


def cut_words(tl, transcript, keep, *, protect_pauses: bool, max_pause: float, long_pause: float,
              sound: bool) -> None:
    from .timeline import _num
    words = getattr(transcript, "segments", None)
    if words is None or not getattr(transcript, "words", False):
        raise ValueError("cut_words needs a word transcript: nl.speech.transcribe(clip, words=True)")
    words = words.reset_index(drop=True)
    n = len(words)
    if not isinstance(keep, (list, tuple)) or not keep or len(keep) > 500:
        raise ValueError("keep lists runs of words as (first, last) word numbers, 1 to 500 of them")
    runs: list[tuple[int, int]] = []
    for r in keep:
        if not (isinstance(r, (list, tuple)) and len(r) == 2 and all(isinstance(x, int) and not isinstance(x, bool)
                                                                       for x in r)):
            raise ValueError(f"each kept run is (first, last) word numbers, not {r!r}")
        a, b = r
        if not 0 <= a <= b < n:
            raise ValueError(f"the run {r!r} is outside the transcript's words (0 to {n - 1})")
        if runs and a <= runs[-1][1]:
            raise ValueError("the kept runs must be in order and must not overlap")
        runs.append((a, b))
    max_pause = _num("max_pause", max_pause, 0.0, 5.0)
    long_pause = _num("long_pause", long_pause, 0.0, 30.0)
    start, end = words.start_s.astype(float), words.end_s.astype(float)
    pad = 0.05
    shots = []
    for a, b in runs:
        if protect_pauses:
            before = start[a] - (end[a - 1] if a > 0 else 0.0)
            after = (start[b + 1] if b + 1 < n else end[b] + max_pause) - end[b]
            lo = start[a] - min(max_pause, max(pad, before / 2))
            hi = end[b] + min(max_pause, max(pad, after / 2))
        else:
            lo, hi = start[a] - pad, end[b] + pad
        shots.append((max(0.0, lo), hi))
    first = len(tl.shots)
    for lo, hi in shots:
        tl.add(transcript.path, start=lo, seconds=hi - lo, sound=sound, voice=sound)
    said = []
    gaps = transcript.pauses(long_pause)
    for (_, b), (a2, _) in zip(runs, runs[1:]):
        gone = gaps[(gaps.after >= b) & (gaps.after < a2)]
        said += [f"{g.seconds:.1f} s after \"{g.word[:30]}\"" for g in gone.itertuples()]
    kept = sum(b - a + 1 for a, b in runs)
    tl.edits.append(Note(f"cut {Path(transcript.path).name} by its words: {kept} of {n} words kept in {len(runs)} "
                         f"shot(s) from shot {first + 1}", "edit.cut_words", runs=[list(r) for r in runs],
                         shots=[first + 1, len(tl.shots)]))
    if said:
        tl._note(Note(f"cut_words removed {len(said)} pause(s) longer than {long_pause:g} s: {'; '.join(said[:10])}"
                      f"{' and more' if len(said) > 10 else ''}; keep a run across one to give the speech its "
                      f"breath back", "edit.pause_removed", count=len(said)))


# ---------------------------------------------------------------- diff

class Diff(Result):
    """What changed between two cuts, shot by shot: a table for code and agents, and lines an editor can paste
    into an email. Shots are matched by their ids, so a moved shot reads as moved, not as removed and added."""

    kind = "diff"

    def __init__(self, before, after):
        rows: list[dict] = []
        a_ids, b_ids = [s.id for s in before.shots], [s.id for s in after.shots]
        a_at = {s.id: i for i, s in enumerate(before.shots)}
        b_at = {s.id: i for i, s in enumerate(after.shots)}
        common_a = [x for x in a_ids if x in b_at]
        common_b = [x for x in b_ids if x in a_at]
        stayed: set[str] = set()
        for blk in difflib.SequenceMatcher(None, common_a, common_b, autojunk=False).get_matching_blocks():
            stayed.update(common_a[blk.a:blk.a + blk.size])

        def row(change, sb, sa, src, detail):
            rows.append({"change": change, "shot_before": sb, "shot_after": sa, "source": src, "detail": detail})

        for x in a_ids:
            if x not in b_at:
                s = before.shots[a_at[x]]
                row("removed", a_at[x] + 1, None, name(s), f"{s.seconds:.2f} s")
        for x in b_ids:
            s = after.shots[b_at[x]]
            if x not in a_at:
                parent = x.rsplit(".", 1)[0] if "." in x else None
                if parent in a_at:
                    row("split", a_at[parent] + 1, b_at[x] + 1, name(s), f"the part from {s.start:.2f} s, "
                        f"{s.seconds:.2f} s long")
                else:
                    row("added", None, b_at[x] + 1, name(s), f"{s.seconds:.2f} s")
                continue
            o = before.shots[a_at[x]]
            if x not in stayed:
                row("moved", a_at[x] + 1, b_at[x] + 1, name(s), f"from position {a_at[x] + 1} to {b_at[x] + 1}")
            if o.source != s.source:
                row("replaced", a_at[x] + 1, b_at[x] + 1, name(s), f"was {name(o)}")
            elif abs(o.start - s.start) > 1e-3 or abs(o.seconds - s.seconds) > 1e-3:
                bits = []
                if abs(o.start - s.start) > 1e-3:
                    d = s.start - o.start
                    bits.append(f"{abs(d):.2f} s {'off' if d > 0 else 'onto'} its head")
                d = s.seconds - o.seconds
                bits.append(f"{o.seconds:.2f} s -> {s.seconds:.2f} s ({d:+.2f} s)")
                row("trimmed", a_at[x] + 1, b_at[x] + 1, name(s), ", ".join(bits))
        tb = [t.words for t in before.titles]
        ta = [t.words for t in after.titles]
        for w in [w for w in tb if w not in ta]:
            row("title removed", None, None, "", w[:60])
        for w in [w for w in ta if w not in tb]:
            row("title added", None, None, "", w[:60])
        sb, sa = before.music, after.music
        if (sb and sb.source) != (sa and sa.source) or (sb and sa and abs(sb.start - sa.start) > 1e-3):
            row("song", None, None, Path(sa.source).name if sa else "", "changed" if sa else "removed")
        self.table = pd.DataFrame(rows, columns=["change", "shot_before", "shot_after", "source", "detail"])
        self.shots = (len(before.shots), len(after.shots))
        self.seconds = (before.duration, after.duration)

    @property
    def changed(self) -> bool:
        return not self.table.empty

    def __str__(self) -> str:
        (na, nb), (da, db) = self.shots, self.seconds
        head = f"{na} shots, {da:.2f} s -> {nb} shots, {db:.2f} s ({db - da:+.2f} s)"
        if not self.changed:
            return head + "\n  no changes"
        lines = [head]
        for r in self.table.itertuples():
            where = (f"shot {r.shot_before}" if r.shot_after is None or pd.isna(r.shot_after) else
                     f"shot {int(r.shot_after)}" if r.shot_before is None or pd.isna(r.shot_before) else
                     f"shot {int(r.shot_before)} -> {int(r.shot_after)}")
            what = f" ({r.source})" if r.source else ""
            lines.append(f"  {r.change}: {where if 'title' not in r.change and r.change != 'song' else ''}"
                         f"{what}{': ' if r.detail else ''}{r.detail}".replace(":  (", ": ("))
        return "\n".join(lines)

    def _fields(self) -> dict:
        return {"shots": list(self.shots), "seconds": [round(x, 6) for x in self.seconds],
                "changes": self.table.to_dict(orient="records")}


KOMA = __import__("re").compile(r"(-)?(\d+)\+(\d+)")


def _koma(koma, sheet: int) -> Fraction:
    """Seconds+koma ("1+12": a second and twelve koma) or a koma count, as exact seconds at the sheet's rate."""
    if isinstance(koma, bool):
        raise ValueError("koma is a count of koma, or seconds+koma such as \"1+12\"")
    if isinstance(koma, int):
        return Fraction(koma, sheet)
    m = KOMA.fullmatch(str(koma).strip()) if isinstance(koma, str) else None
    if not m:
        raise ValueError(f"koma is a count of koma, or seconds+koma such as \"1+12\", not {koma!r}")
    sec, k = int(m.group(2)), int(m.group(3))
    if k >= sheet:
        raise ValueError(f"{koma}: a second holds {sheet} koma at this sheet's rate, so the koma run 0 to {sheet - 1}")
    return Fraction(sec * sheet + k, sheet) * (-1 if m.group(1) else 1)


def cut_frames(tl) -> list[int]:
    """Each cut as a whole frame of the film at its exact rate (cut 1 first)."""
    from . import timecode
    fps = timecode.rate(tl.fps).fps
    out, t = [], Fraction(0)
    for s in tl.shots[:-1]:
        t += Fraction(s.seconds).limit_denominator(10 ** 6)
        out.append(round(t * fps))
    return out


def nudge(tl, cut: int, *, frames: int | None = None, koma=None, sheet: int = 24) -> None:
    """Move cut `cut` by whole frames (or by seconds+koma at a sheet's rate), as a roll: the shot before it grows
    by what the shot after it gives up, so nothing else moves and the film keeps its length. The left shot's new
    length is a whole number of frames of the film's rate; the right one takes exactly what is left of the two."""
    from . import timecode
    n = len(tl.shots)
    if isinstance(cut, bool) or not isinstance(cut, int) or not 1 <= cut < n:
        raise ValueError(f"there is no cut {cut!r}: cuts are 1 to {n - 1}" if n > 1 else "a cut needs two shots: add another with tl.add()")
    if (frames is None) == (koma is None):
        raise ValueError("give frames= or koma=, one of them")
    if isinstance(sheet, bool) or not isinstance(sheet, int) or not 1 <= sheet <= 120:
        raise ValueError("sheet is the timesheet's koma a second, 24 for most animation: pass sheet=24 or your own rate")
    fps = timecode.rate(tl.fps).fps
    said = ""
    if koma is not None:
        exact = _koma(koma, sheet) * fps
        frames = round(exact)
        said = f"{koma} koma at {sheet} a second"
        if exact != frames:
            tl._note(Note(f"{said} is {float(exact):.2f} frames at {float(fps):g} fps; the cut moves {frames}, the "
                          f"nearest whole frame", "edit.koma_rounded", koma=str(koma), frames=frames))
    if isinstance(frames, bool) or not isinstance(frames, int):
        raise ValueError(f"frames is a whole number, not {frames!r}")
    if frames == 0:
        return
    cuts = cut_frames(tl)
    a = cuts[cut - 2] if cut >= 2 else 0
    c = cuts[cut - 1] + frames
    b = cuts[cut] if cut < n - 1 else round(Fraction(tl.duration).limit_denominator(10 ** 6) * fps)
    if c - a < 2 or b - c < 2:
        raise ValueError(f"moving cut {cut} by {frames} frames leaves shot {cut if c - a < 2 else cut + 1} under two "
                         f"frames")
    left, right = tl.shots[cut - 1], tl.shots[cut]
    # the cut lands on frame c of the film: the left shot starts where the shots before it really end, which after a
    # snap is seldom a whole frame (taking it as frame a left the cut between frames; found in review)
    start = sum((Fraction(s.seconds).limit_denominator(10 ** 6) for s in tl.shots[:cut - 1]), Fraction(0))
    new_left = float(Fraction(c) / fps - start)
    # what is left of the two real lengths, not of rounded frames, or the film changes length (audit, 0.1.4)
    new_right = left.seconds + right.seconds - new_left
    give = new_left - left.seconds                     # what the right-hand shot gives up off its head
    if not right.still and right.start + give < -EPS:
        raise ValueError(f"shot {cut + 1} starts {right.start:.2f} s into {name(right)}: the cut can move at most "
                         f"{int(right.start * fps)} frames earlier")
    if not left.still and give > tl._room(left) + EPS:
        raise ValueError(f"{name(left)} has {tl._room(left):.2f} s after shot {cut}: the cut can move at most "
                         f"{int(tl._room(left) * fps)} frames later")
    new = list(tl.shots)
    new[cut - 1] = _replace(left, seconds=new_left)
    new[cut] = _replace(right, seconds=new_right, start=right.start if right.still else max(0.0, right.start + give))
    origins: list = [(k, 0.0) for k in range(n)]
    origins[cut] = (cut, 0.0 if right.still else give)
    if cut in tl.dissolves:                            # a dissolve stays centred on the cut, inside both shots
        tl.dissolves[cut] = round(min(tl.dissolves[cut], 0.4 * new_left, 0.4 * new_right), 3)
    commit(tl, new, origins, f"nudged cut {cut} by {frames:+d} frame(s){f' ({said})' if said else ''}",
           "edit.nudge", cut=cut, frames=frames, koma=None if koma is None else str(koma))

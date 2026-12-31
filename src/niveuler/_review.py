# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""An editor's notes on a cut, before and after rendering (Timeline.review, repeats and check; split from
timeline.py in 0.1.4)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from .theme import get


def repeats(tl, threshold: float = 0.035) -> list[tuple[int, int]]:
    from . import _decode, _layers
    from .effects import _frame_at
    shots = _layers.as_seen(tl)                  # a picture in a layer over the shot is what is seen (0.1.5)
    prints: list = []
    for s in shots:
        try:
            if s.still:
                with Image.open(_decode.as_png(s.source)) as _im:
                    img = _im.convert("L").resize((128, 72), Image.Resampling.BOX)
                prints.append([np.asarray(img, np.float32) / 255.0])
            else:
                # 128x72 (64x36 before 0.1.3): at the smaller size a few lines of terminal text averaged away,
                # and a terminal read as the same picture as an empty card of its colour. A clip is printed at
                # three moments, and a copy must match at all of them: two terminals with little typed yet look
                # alike at one moment, never at all three (the explainer, 0.1.3)
                prints.append([_frame_at(Path(s.source), s.start + s.seconds * f, 128, 72).mean(2)
                               for f in (0.3, 0.5, 0.7)])
        except Exception:
            prints.append(None)

    def edges(a):
        return np.abs(np.diff(a, axis=0))[:, :-1] + np.abs(np.diff(a, axis=1))[:-1, :]

    def same(pa, pb) -> bool:
        ea, eb = edges(pa), edges(pb)
        # the edges must match for their amount too: two dark terminals with a few different lines differ
        # little in absolute terms, but their text is in different places (0.1.3)
        return float(np.abs(pa - pb).mean()) < threshold and \
            float(np.abs(ea - eb).mean()) < min(threshold / 3, 0.5 * float(ea.mean() + eb.mean()) + 1e-4)

    out = []
    for j in range(len(shots)):
        for i in range(j):
            a, b = shots[i], shots[j]
            if a.source == b.source:
                hit = a.still or (a.start < b.start + b.seconds and b.start < a.start + a.seconds)
            else:
                pa, pb = prints[i], prints[j]
                hit = pa is not None and pb is not None and all(
                    same(pa[min(k, len(pa) - 1)], pb[min(k, len(pb) - 1)]) for k in range(max(len(pa), len(pb))))
            if hit:
                out.append((i + 1, j + 1))
                break
    return out


def _held(tl, iss):
    """Issues the person accepted (tl.accept("review.flash", why)) leave the list, kept apart with why (0.1.4).
    Both reviews use it: the timeline's before rendering and the film's after (the first had ignored it)."""
    from . import notes as notes_mod
    held, keep = [], []
    starts = [0.0] + tl.cuts()
    holds = [(starts[i], starts[i] + s.seconds, s.hold) for i, s in enumerate(tl.shots) if s.hold]
    for row in iss.itertuples(index=False):
        kind = notes_mod.review_kind(row.kind)
        why = next((a["why"] for a in tl.accepted if notes_mod.accepts(a, notes_mod.Note(row.detail, kind))), None)
        if why is None and str(row.kind) in ("freeze", "frozen"):     # a declared hold is ma, not a fault (0.1.5)
            why = next((h for a, b, h in holds if a - 0.25 <= row.start_s and row.end_s <= b + 0.25), None)
        keep.append(why is None)
        if why is not None:
            held.append({"kind": kind, "words": row.detail, "at_s": float(row.start_s), "why": why})
    return iss.loc[[i for i, ok in zip(iss.index, keep) if ok]], held   # rows, never columns, even when empty


def review(tl):
    import pandas as pd

    from . import _decode
    from .critique import COLS, Review, Rules
    from .effects import _video_info
    rules, rows = Rules(), []
    W, H = tl.size
    starts = [0.0] + tl.cuts()
    from . import _performance
    wanted = {(min(x, y), max(x, y)) for x, y, _ in _performance.renditions(tl)}   # repeats meant (0.1.5)
    from . import _layers
    seen = _layers.as_seen(tl)
    for i, s in enumerate(tl.shots):
        a, b = starts[i], starts[i] + s.seconds
        if s.seconds < rules.min_shot_s:
            rows.append((a, b, "problem", "flash", f"shot {i + 1} is {s.seconds:.2f} s; under {rules.min_shot_s} s reads as a flash"))
        v, prev = seen[i], seen[i - 1] if i else None            # judged as seen: a layer over a shot counts (0.1.5)
        if prev is not None and prev.source == v.source and (i, i + 1) not in wanted \
                and not (s.freeze or tl.shots[i - 1].freeze):     # a frame held by tl.freeze is meant
            gap = v.start - (prev.start + prev.seconds)
            if v.still or abs(gap) < 3.0:
                rows.append((a, a, "look", "jump cut", f"shots {i} and {i + 1} are the same "
                             f"{'still' if v.still else f'clip {gap:+.1f} s apart'}; a jump cut unless meant"))
        try:
            if s.still:
                with Image.open(_decode.as_png(s.source)) as _im:
                    w, h = _im.size
            else:
                info = _video_info(Path(s.source))
                w, h = info["w"], info["h"]
            k = max(W / w, H / h) if get().fit in ("cover", "smart") else min(W / w, H / h)
            fill = min(1.0, w * k * h * k / (W * H))
            if get().fit == "contain" and fill < 0.6:
                rows.append((a, b, "look", "small", f"shot {i + 1} fills {fill:.0%} of the frame "
                             f"({w}x{h} in {W}x{H}), the rest black; theme fit='blur' fills it with a soft copy "
                             f"of the picture, fit='cover' crops it"))
        except Exception:
            pass
    for i, j in tl.repeats():
        if (min(i, j), max(i, j)) in wanted:
            continue
        rows.append((starts[j - 1], starts[j - 1], "look", "repeat", f"shot {j} shows the same picture as shot {i}"))
    for ti in tl._fitted_titles()[0]:
        crossed = [c for c in tl.cuts() if ti.at + 0.15 < c < ti.at + ti.seconds - 0.15]
        if crossed:
            rows.append((ti.at, ti.at + ti.seconds, "look", "title over a cut",
                         f"a title runs across the cut at {crossed[0]:.2f} s; title(..., shot=n) keeps it on one shot"))
    shown = tl._fitted_titles()[0]
    for k, ti in enumerate(shown):            # two titles in the same place at once: one is printed over the other
        here = ti.options.get("position") or get().title_position
        for tj in shown[k + 1:]:
            both = min(ti.at + ti.seconds, tj.at + tj.seconds) - max(ti.at, tj.at)
            if both > 0.1 and (tj.options.get("position") or get().title_position) == here:
                rows.append((max(ti.at, tj.at), max(ti.at, tj.at) + both, "problem", "titles collide",
                             f"the titles at {ti.at:.2f} s and {tj.at:.2f} s are both in the {here} for {both:.1f} s, "
                             f"one printed over the other: give one another position= or move it"))
    from . import _layers  # a title printed across a layer's lettering (a 3D title, a logo)
    for n in _layers.placement_notes(tl, (W, H)):
        if getattr(n, "kind", "") == "layer.under_title":
            rows.append((n.data["at"], n.data["until"], "problem", "title over lettering", str(n)))
    from . import _soundlead  # one song under everything at one level (0.1.5, #13)
    wall = _soundlead.wall_of_music(tl)
    if wall:
        rows.append((wall[0], wall[1], "look", "wall of music", wall[2]))
    ends = tl._song_runs_out()
    if ends:
        rows.append((ends[0], tl.duration, "problem", "song ends", ends[1]))
    cuts = tl.cuts()
    if tl.music is not None and len(cuts) >= 6:      # picture and music always agreeing (0.1.5, #12)
        try:
            beats, _ = tl._heard("beat")
        except Exception:
            beats = np.zeros(0)
        if len(beats) > 4:
            near = np.min(np.abs(np.asarray(cuts)[:, None] - beats[None, :]), axis=1) <= 0.06
            if near.mean() >= 0.9:
                rows.append((0.0, tl.duration, "look", "illustration",
                             f"{int(near.sum())} of {len(cuts)} cuts land on a beat: picture and music always agree, "
                             f"which reads as illustration; tl.snap(\"against\") cuts between beats, or let some "
                             f"cuts fall off the beat"))
    if tl.vow is not None:                  # the maker's own rules, bound to the cut (0.1.5, #9)
        for v in tl.vow.check(tl, tl.vow_reasons).rows:
            if not v["kept"]:
                why = f" (because {v['reason']})" if v["reason"] else "; give a reason with tl.vow_reasons, or keep it"
                rows.append((0.0, tl.duration, "look" if v["reason"] else "problem", "vow broken",
                             f"the vow \"{v['rule']}\" is broken: {v['found']}{why}"))
    issues = pd.DataFrame(rows, columns=COLS).sort_values("start_s", kind="stable").reset_index(drop=True)
    issues, held = _held(tl, issues)
    r = Review("(timeline, not rendered)", round(tl.duration, 3), [round(c, 3) for c in tl.cuts()], {},
               issues.reset_index(drop=True))
    r.accepted = held
    return r


def check(tl, path):
    from . import critique
    cuts = tl.cuts()
    told = {cuts[i - 1]: d for i, d in tl.dissolves.items() if 1 <= i <= len(cuts)}   # never guessed (0.1.4)
    r = critique.review(path, dissolves=told)
    cuts = tl.cuts()
    edges = [(0.0, 0.1)] + [(c, 0.1 + tl.dissolves.get(i, 0.0) / 2) for i, c in enumerate(cuts, 1)] + \
            [(tl.duration, 0.1)]
    from . import _layers
    edges += [(t, 0.1) for t in _layers.edges(tl.layers, tl.duration)]   # a layer coming or going is chosen (0.1.4)

    def real(t):   # one of niveuler's own cuts (or the start or end), allowing for that cut's dissolve
        return any(abs(t - e) <= tol for e, tol in edges)

    def inside_one_shot(a, b):
        return not (real(a) and real(b))   # a true flash runs from one real cut to the next
    iss = r.issues.copy()
    for k, row in iss.iterrows():
        if row.kind == "flash" and inside_one_shot(row.start_s, row.end_s):
            iss.at[k, "severity"], iss.at[k, "kind"] = "look", "motion"
            iss.at[k, "detail"] = "fast movement inside a shot (read as cuts by the scene detector); check it plays well"
    found = _layers.measure(tl, path)                  # a blend that clips or crushes, measured on the film (0.1.4)
    if found:
        import pandas as pd
        extra = pd.DataFrame(found, columns=["start_s", "end_s", "kind", "detail"])
        extra.insert(2, "severity", "look")
        iss = pd.concat([iss, extra[iss.columns]], ignore_index=True).sort_values("start_s", kind="stable")
    from . import _opening
    try:                                                # nothing happens in the first 3 s (0.1.5)
        empty = _opening.opening_note(path, [ti.at for ti in tl.titles])
    except (OSError, RuntimeError):                     # an extra note: never what makes the review fail
        empty = None
    if empty:
        import pandas as pd
        row = pd.DataFrame([empty], columns=["start_s", "end_s", "severity", "kind", "detail"])
        iss = pd.concat([iss, row[iss.columns]], ignore_index=True).sort_values("start_s", kind="stable")
    iss, r.accepted = _held(tl, iss)
    from . import notes as notes_mod
    if notes_mod.of(tl.notes, "mix.dynamics"):          # loudness under the target was kept on purpose (0.1.4)
        lo = iss.kind == "loudness"
        iss.loc[lo, "severity"] = "look"
        iss.loc[lo, "detail"] = iss.loc[lo, "detail"] + " (dynamics kept on purpose: see the mix's note)"
    r.issues = iss.reset_index(drop=True)
    r.cuts = [round(c, 3) for c in tl.cuts()]   # the cuts niveuler made, not the detector's guesses
    return r

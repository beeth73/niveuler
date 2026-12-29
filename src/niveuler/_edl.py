# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""A cut as a CMX3600 edit decision list (Timeline.to_edl, 0.1.4): the plain text every editing system, online
suite and archive reads, decades on.

Each shot is an event: the reel it came from, its source in and out in the clip's own timecode, and where it
sits in the programme, which starts at 01:00:00:00 as broadcast masters do. Out points are the first frame not
used, as CMX counts them. A dissolve is written CMX's way: the outgoing shot held for no frames (C), then the
incoming one dissolving in over the given frames (D). Stills, which have no timecode, count from 00:00:00:00.

Sound (0.1.4): the song is an event on A, each further song after it on A, dissolving in over its crossfade and
the song before ending there, as the render plays them; the shots' own sound, where the render plays it, events on A2 cut
apart from the picture where the cut has J and L cuts: a split edit, the sound cut a few frames before the
picture (J) or after it (L). One A2 track cannot overlap two sounds as the render does, so where they would, the
sound cuts from one to the other at the split and a note says so. Titles, sound effects and narration are
locators (`* LOC:` comment lines, Avid's form, which most systems read) at their times, so an editor finds the
place without them being in the cut. A niveuler cut has no speed changes, so there are no M2 lines.

Handles: `handles=12` widens each shot's source in and out by up to 12 frames, as far as the clip has them,
leaving the record times alone. Source and record then differ in length, so such a list is for pulling media
(an online's consolidation, a VFX pull), never for conforming the cut itself: the header says so, and so does a
note. Write the conform list without handles.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import _probe, timecode
from .notes import Note

START = "01:00:00:00"


def _clean(words: str) -> str:
    """Text for an EDL line: printable ASCII only, so no name (a file's, a title's) can break a line and so write an
    event of its own (audit, 0.1.4: a file name with CR LF in it did)."""
    return re.sub(r"[^ -~]", "", str(words))


def _reel(s, tags: dict) -> str:
    """The reel name, as CMX allows it: 8 characters of letters, digits and underscores (AX when unknown)."""
    raw = tags.get("reel") or ""
    name = re.sub(r"[^A-Za-z0-9_]", "", raw)[:8].upper()
    return name or "AX"


def _event(n: int, reel: str, chan: str, edit: str, frames: int | None, src_in: int, src_out: int, rec_in: int,
           rec_out: int, r) -> str:
    """One event line, in CMX3600's columns."""
    dur = f"{frames:03d}" if frames is not None else "   "
    return (f"{n:03d}  {reel:<8} {chan:<5} {edit:<4} {dur} {timecode.of(src_in, r)} {timecode.of(src_out, r)} "
            f"{timecode.of(rec_in, r)} {timecode.of(rec_out, r)}")


def lines(tl, name: str = "niveuler cut", handles: int = 0) -> tuple[list[str], list[Note]]:
    """The EDL's lines and the notes on what it could not hold."""
    from ._otio import frame_starts, handle_frames, markers, shot_sounds
    try:
        r = timecode.rate(tl.fps)
    except ValueError as e:
        raise ValueError(f"an EDL needs a timecode rate: {e}") from None
    F = float(r.fps)
    notes: list[Note] = []

    def left(words, what):
        notes.append(Note(words, "edl.left_out", what=what))

    out = [f"TITLE: {_clean(name)[:70] or 'niveuler cut'}",
           f"FCM: {'DROP FRAME' if r.drop else 'NON-DROP FRAME'}", ""]
    if handles:
        out[2:2] = [f"* HANDLES: {handles} FRAMES EACH SIDE IN SOURCE TIMES, NOT IN RECORD TIMES: FOR PULLING MEDIA, "
                    f"NOT FOR CONFORMING"]
    rec = timecode.frames(START, r)
    starts = frame_starts(tl, F)
    srcs = []
    unnamed = 0
    for i, s in enumerate(tl.shots):
        tags = {} if s.still else _probe.av_fields(s.source)
        zero = 0
        if not s.still and tags.get("timecode"):
            try:
                zero = timecode.frames(tags["timecode"], r)
            except ValueError:
                left(f"shot {i + 1}'s timecode {tags['timecode']} is not at {r.name}; counted from zero", "timecode")
        elif not s.still:
            unnamed += 1
        src_in = zero + (0 if s.still else round(s.start * F))
        srcs.append((_reel(s, tags), src_in))
    # where each locator goes: under the picture event it falls in
    locs: dict[int, list[str]] = {}
    for m in markers(tl, titles=True):
        a = round(m["at"] * F)
        i = max(0, next((k for k in range(len(tl.shots)) if starts[k + 1] > a), len(tl.shots) - 1))
        locs.setdefault(i, []).append(f"* LOC: {timecode.of(rec + a, r)} {m['color']:<7} "
                                      f"{_clean(m['name'])[:120]}")
    thin = []
    n = 0
    def fade_frames(i: int) -> int:                      # a dissolve on the cut before shot i, in frames
        d = tl.dissolves.get(i) if 0 < i < len(tl.shots) else None
        return max(1, round(d * F)) if d else 0

    for i, s in enumerate(tl.shots):
        reel, src_in = srcs[i]
        length = starts[i + 1] - starts[i]
        # a dissolve is centred on its cut, as the render and the OTIO export make it: it starts half its length
        # before the cut, so the shot before ends there (it started at the cut, half a dissolve late; review)
        h_in, h_out = fade_frames(i) // 2, fade_frames(i + 1) // 2
        rec_in, rec_out = rec + starts[i] - h_in, rec + starts[i + 1] - h_out
        head, tail = handle_frames(tl, s, F, length, handles)
        if handles and not s.still and (head < handles or tail < handles):
            thin.append(f"shot {i + 1} ({head} before, {tail} after)")
        n += 1
        if fade_frames(i):
            prev_reel, prev_in = srcs[i - 1]
            prev_out = prev_in + (starts[i] - starts[i - 1]) - h_in
            out.append(_event(n, prev_reel, "V", "C", None, prev_out, prev_out, rec_in, rec_in, r))
            out.append(_event(n, reel, "V", "D", fade_frames(i), src_in - h_in - head, src_in + length - h_out + tail,
                              rec_in, rec_out, r))
        else:
            out.append(_event(n, reel, "V", "C", None, src_in - head, src_in + length - h_out + tail, rec_in, rec_out, r))
        out.append(f"* FROM CLIP NAME: {_clean(Path(s.source).name)[:200]}")
        out += locs.get(i, [])
        out.append("")
    if tl.music is not None:   # each song until the next comes in, which dissolves in over its crossfade (audit)
        total = starts[-1]
        songs = [tl.music, *[so for so in tl.songs if round(so.at * F) < total]]   # the render's songs
        prev = None                                      # the song before: its reel's source out
        for j, so in enumerate(songs):
            n += 1
            nxt = songs[j + 1] if j + 1 < len(songs) else None
            a = 0 if j == 0 else round(so.at * F)
            b = min(total, round(nxt.at * F)) if nxt else total
            src = round(so.start * F)
            fade = round(so.fade * F) if j else 0
            if fade and prev is not None:
                out.append(_event(n, "AX", "A", "C", None, prev, prev, rec + a, rec + a, r))
                out.append(_event(n, "AX", "A", "D", fade, src, src + b - a, rec + a, rec + b, r))
            else:
                out.append(_event(n, "AX", "A", "C", None, src, src + b - a, rec + a, rec + b, r))
            out.append(f"* FROM CLIP NAME: {_clean(Path(so.source).name)[:200]}")
            out.append("")
            prev = src + b - a
    # the shots' own sound on A2, split from the picture where the cut has J and L cuts (0.1.4)
    heard, short = shot_sounds(tl, F)
    spans = [[i, a, b, src] for i, a, b, src in heard]
    split = []
    for x, y in zip(spans, spans[1:]):
        if x[2] > y[1]:                                  # the two sounds overlap in the render
            pic = starts[y[0]]
            if x[2] > pic and y[1] < pic:               # an L cut meets a J cut: split the overlap in the middle
                cut = (x[2] + y[1]) // 2
            elif x[2] > pic:                             # an L cut: the next shot's sound comes in late
                cut = x[2]
            else:                                        # a J cut: this shot's sound goes out early
                cut = y[1]
            y[3] += cut - y[1]
            x[2], y[1] = cut, cut
            split.append(f"shots {x[0] + 1} and {y[0] + 1} at {timecode.of(rec + cut, r)}")
    for i, a, b, src in spans:
        if b <= a:
            continue
        reel, pic_in = srcs[i]
        n += 1
        zero = pic_in - round(tl.shots[i].start * F)
        out.append(_event(n, reel, "A2", "C", None, zero + src, zero + src + b - a, rec + a, rec + b, r))
        out.append(f"* FROM CLIP NAME: {_clean(Path(tl.shots[i].source).name)[:200]}")
        out.append("")
    if split:
        notes.append(Note(f"the EDL has one track for the shots' own sound (A2), so where two sounds overlap in the "
                          f"render it cuts from one to the other instead (a split edit): {'; '.join(split[:8])}"
                          f"{' and more' if len(split) > 8 else ''}", "edl.split", count=len(split)))
    if short:
        notes.append(Note(f"shot(s) {', '.join(map(str, short))}: the J or L cut is shorter in the EDL than asked, "
                          f"as in the render: the clip or the cut has no more", "edl.jl_short", shots=short))
    if heard and (tl.music is not None or any(tl.shots[i].lead or tl.shots[i].tail for i, *_ in heard)):
        left("the shots' own sound is on A2 at full level, without the render's level under the song or its "
             "quarter-second fades on J and L cuts; an EDL carries no levels", "sound levels")
    if handles:
        notes.append(Note(f"source times carry {handles} frames of handles each side but record times do not, so this "
                          f"EDL is for pulling media; conform the cut from one written without handles",
                          "edl.handles", frames=handles))
    if thin:
        notes.append(Note(f"{len(thin)} shot(s) have fewer than the {handles} frames of handles asked, as their clips "
                          f"run out: {'; '.join(thin[:8])}{' and more' if len(thin) > 8 else ''}",
                          "edl.handles_short", count=len(thin)))
    if unnamed:
        left(f"{unnamed} clip(s) carry no timecode: their source times count from 00:00:00:00, which an online conform "
             f"matches by file name (the FROM CLIP NAME lines)", "timecode")
    if tl.titles:
        left(f"{len(tl.titles)} title(s) are not in the EDL, which holds cuts only; they are locators at their times, "
             f"and to_otio carries them whole", "titles")
    if tl.layers:
        left(f"{len(tl.layers)} picture layer(s) are not in the EDL, which has one picture track", "layers")
    if tl.songs:
        left(f"{len(tl.songs)} further song(s) are on A, each dissolving in over its crossfade, but at their own "
             f"levels: the render brings each to the first song's loudness, and an EDL carries no levels", "song levels")
    if tl.cues or tl.voices:
        left("sound effects and narration are not in the EDL, only locators where they come in; render the cut's "
             "stems (tl.stems_plan)", "sound effects and narration")
    return out, notes


def write(tl, path, *, name: str = "niveuler cut", overwrite: bool = False, handles: int = 0) -> Path:
    from . import config
    from ._otio import check_handles
    from .plan import check_write

    def ours(p: Path) -> bool:
        try:
            return p.read_text(encoding="utf-8", errors="replace")[:7] == "TITLE: "
        except OSError:
            return False

    handles = check_handles(handles)
    p = check_write(path, overwrite=overwrite, ours=ours)
    text, notes = lines(tl, name, handles)
    config.write_text_atomic(p, "\r\n".join(text) + "\r\n")
    for note in notes:
        tl.notes.append(note)
    return p

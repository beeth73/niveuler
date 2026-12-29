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
"""
from __future__ import annotations

import re
from pathlib import Path

from . import _probe, timecode
from .notes import Note

START = "01:00:00:00"


def _reel(s, tags: dict) -> str:
    """The reel name, as CMX allows it: 8 characters of letters, digits and underscores (AX when unknown)."""
    raw = tags.get("reel") or ""
    name = re.sub(r"[^A-Za-z0-9_]", "", raw)[:8].upper()
    return name or "AX"


def lines(tl, name: str = "niveuler cut") -> tuple[list[str], list[str]]:
    """The EDL's lines and the notes on what it could not hold."""
    try:
        r = timecode.rate(tl.fps)
    except ValueError as e:
        raise ValueError(f"an EDL needs a timecode rate: {e}") from None
    notes: list[str] = []
    out = [f"TITLE: {re.sub(r'[^ -~]', '', name)[:70] or 'niveuler cut'}",
           f"FCM: {'DROP FRAME' if r.drop else 'NON-DROP FRAME'}", ""]
    rec = timecode.frames(START, r)
    starts: list[int] = []
    t = 0.0
    for s in tl.shots:                                   # each cut on a whole frame, as the render puts it
        starts.append(round(t * float(r.fps)))
        t += s.seconds
    starts.append(round(t * float(r.fps)))
    srcs = []
    unnamed = 0
    for i, s in enumerate(tl.shots):
        tags = {} if s.still else _probe.av_fields(s.source)
        zero = 0
        if not s.still and tags.get("timecode"):
            try:
                zero = timecode.frames(tags["timecode"], r)
            except ValueError:
                notes.append(f"shot {i + 1}'s timecode {tags['timecode']} is not at {r.name}; counted from zero")
        elif not s.still:
            unnamed += 1
        src_in = zero + (0 if s.still else round(s.start * float(r.fps)))
        srcs.append((_reel(s, tags), src_in))
    n = 0
    for i, s in enumerate(tl.shots):
        reel, src_in = srcs[i]
        length = starts[i + 1] - starts[i]
        rec_in, rec_out = rec + starts[i], rec + starts[i + 1]
        n += 1
        fade = tl.dissolves.get(i)                       # a dissolve on the cut before this shot
        if fade and i > 0:
            prev_reel, prev_in = srcs[i - 1]
            prev_out = prev_in + (starts[i] - starts[i - 1])
            frames = max(1, round(fade * float(r.fps)))
            out.append(f"{n:03d}  {prev_reel:<8} V     C        {timecode.of(prev_out, r)} {timecode.of(prev_out, r)} "
                       f"{timecode.of(rec_in, r)} {timecode.of(rec_in, r)}")
            out.append(f"{n:03d}  {reel:<8} V     D    {frames:03d} {timecode.of(src_in, r)} "
                       f"{timecode.of(src_in + length, r)} {timecode.of(rec_in, r)} {timecode.of(rec_out, r)}")
        else:
            out.append(f"{n:03d}  {reel:<8} V     C        {timecode.of(src_in, r)} {timecode.of(src_in + length, r)} "
                       f"{timecode.of(rec_in, r)} {timecode.of(rec_out, r)}")
        out.append(f"* FROM CLIP NAME: {Path(s.source).name[:200]}")
        out.append("")
    if tl.music is not None:
        n += 1
        song_in = round(tl.music.start * float(r.fps))
        total = starts[-1]
        out.append(f"{n:03d}  AX       A     C        {timecode.of(song_in, r)} {timecode.of(song_in + total, r)} "
                   f"{timecode.of(rec, r)} {timecode.of(rec + total, r)}")
        out.append(f"* FROM CLIP NAME: {Path(tl.music.source).name[:200]}")
        out.append("")
    if unnamed:
        notes.append(f"{unnamed} clip(s) carry no timecode: their source times count from 00:00:00:00, which an "
                     f"online conform matches by file name (the FROM CLIP NAME lines)")
    if tl.titles:
        notes.append(f"{len(tl.titles)} title(s) are not in the EDL, which holds cuts only; use to_otio for titles")
    if tl.layers:
        notes.append(f"{len(tl.layers)} picture layer(s) are not in the EDL, which has one picture track")
    if tl.songs:
        notes.append(f"{len(tl.songs)} further song(s) are not in the EDL, which carries the first song only")
    if tl.cues or tl.voices:
        notes.append("sound effects and narration are not in the EDL; render the cut's stems (tl.stems_plan)")
    return out, notes


def write(tl, path, *, name: str = "niveuler cut", overwrite: bool = False) -> Path:
    from . import config
    from .plan import check_write

    def ours(p: Path) -> bool:
        try:
            return p.read_text(encoding="utf-8", errors="replace")[:7] == "TITLE: "
        except OSError:
            return False

    p = check_write(path, overwrite=overwrite, ours=ours)
    text, notes = lines(tl, name)
    config.write_text_atomic(p, "\r\n".join(text) + "\r\n")
    for words in notes:
        tl.notes.append(Note(words, "edl.left_out"))
    return p

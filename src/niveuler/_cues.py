# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Anchored cues and the prompt book (issue #14, minimum viable in 0.1.5).

A cue is anchored to something in the film, not to a time: a shot's start or end, a bar or beat of the song, a word
in the captions, or (last resort) a time. Its time is worked out when asked, so a cue on "shot 4" moves when the
edit moves shot 4. `cue_sheet()` prints the prompt book: each cue numbered, with its standby a second before, as a
stage manager calls a show; `cue_sheet(kind="music")` the music cue sheet (each song: in, out, length, licence).
Chapters are cues of kind "chapter", written into an .mp4, .mov or .mkv as chapter markers when it renders."""
from __future__ import annotations

import re
from pathlib import Path

STANDBY_S = 1.0
KINDS = ("cue", "chapter")
ANCHOR = re.compile(r"^(shot (\d+)(?: (start|end))?|bar (\d+)|beat (\d+)|word (.{1,80})|t ([0-9]+(?:\.[0-9]+)?))$")


def check_anchor(on: str) -> str:
    on = str(on).strip()
    if not ANCHOR.match(on):
        raise ValueError(f"a cue's anchor is 'shot N', 'shot N end', 'bar N', 'beat N', 'word W' or 't SECONDS', "
                         f"not {on!r}")
    return on


def when(tl, on: str) -> float | None:
    """The time in the cut an anchor points to now, or None when it points at nothing (a shot or word gone)."""
    m = ANCHOR.match(on)
    if not m:
        return None
    if m.group(2):
        n = int(m.group(2))
        if not 1 <= n <= len(tl.shots):
            return None
        start = sum(s.seconds for s in tl.shots[: n - 1])
        return start + (tl.shots[n - 1].seconds if m.group(3) == "end" else 0.0)
    if m.group(4) or m.group(5):
        if tl.music is None:
            return None
        from . import sound
        song = sound.analyze(tl.music.source)
        grid, k = (song.bars, int(m.group(4))) if m.group(4) else (song.beats, int(m.group(5)))
        if not 1 <= k <= len(grid):
            return None
        t = float(grid[k - 1]) - tl.music.start
        return t if 0 <= t <= tl.duration else None
    if m.group(6):
        w = m.group(6).lower()
        for c in tl.captions:
            if re.search(rf"\b{re.escape(w)}\b", str(c[2]).lower()):
                return float(c[0])
        return None
    return float(m.group(7))


def sheet(tl, kind: str = "show"):
    """The prompt book (kind="show") or the music cue sheet (kind="music"), as a table."""
    import pandas as pd
    if kind == "music":
        rows = []
        for i, s in enumerate([tl.music, *tl.songs] if tl.music else []):
            begin = 0.0 if i == 0 else s.at
            nxt = tl.songs[i] if i < len(tl.songs) else None
            end = min(tl.duration, nxt.at + nxt.fade) if nxt else tl.duration
            rows.append({"cue": f"M{i + 1}", "title": Path(s.source).stem, "in_s": round(begin, 2),
                         "out_s": round(end, 2), "seconds": round(end - begin, 2), "from_s": round(s.start, 2),
                         "licence": getattr(s, "licence", None) or "not given"})
        return pd.DataFrame(rows, columns=["cue", "title", "in_s", "out_s", "seconds", "from_s", "licence"])
    rows = []
    for c in tl.calls:
        t = when(tl, c["on"])
        rows.append({"name": c["name"], "kind": c["kind"], "on": c["on"],
                     "at_s": None if t is None else round(max(0.0, t + c["frames"] / tl.fps), 3), "frames": c["frames"]})
    rows.sort(key=lambda r: (r["at_s"] is None, r["at_s"] or 0.0))
    for i, r in enumerate(rows, 1):
        r["number"] = i
        r["standby_s"] = None if r["at_s"] is None else round(max(0.0, r["at_s"] - STANDBY_S), 3)
        r["note"] = "" if r["at_s"] is not None else "its anchor is gone from the cut"
    return pd.DataFrame(rows, columns=["number", "name", "kind", "on", "frames", "standby_s", "at_s", "note"])


CHAPTER_SUFFIXES = (".mp4", ".m4v", ".mov", ".mkv")


def chapters(tl) -> list[tuple[float, str]]:
    """The chapter cues where they fall now, (time, name), sorted; a chapter whose anchor is gone is left out."""
    out = []
    for c in tl.calls:
        if c["kind"] == "chapter":
            t = when(tl, c["on"])
            if t is not None and 0 <= t < tl.duration:
                out.append((round(t + c["frames"] / tl.fps, 3), str(c["name"])))
    return sorted(out)


def _meta_escape(s: str) -> str:
    return "".join("\\" + ch if ch in "=;#\\\n" else ch for ch in s)


def write_chapters(part, marks: list[tuple[float, str]], duration: float) -> None:
    """Chapter markers into a finished film (0.1.5), by a stream copy: picture and sound untouched, so the film is
    still encoded once. A chapter at 0 is added when the first starts later, so players number them as written."""
    from pathlib import Path

    from . import _ff, config
    part = Path(part)
    if not marks:
        return
    if marks[0][0] > 0.05:
        marks = [(0.0, "Opening"), *marks]
    lines = [";FFMETADATA1"]
    for k, (t, name) in enumerate(marks):
        end = marks[k + 1][0] if k + 1 < len(marks) else duration
        lines += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={int(round(t * 1000))}", f"END={int(round(end * 1000))}",
                  f"title={_meta_escape(name)}"]
    meta = config.new_temp(part.parent, "chapters-", ".txt")
    fixed = config.new_temp(part.parent, "chaptered-", part.suffix)
    try:
        meta.write_text("\n".join(lines) + "\n", encoding="utf-8")
        r = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(part), "-f", "ffmetadata", "-i", str(meta),
                     "-map", "0", "-map_chapters", "1", "-c", "copy",
                     *(["-movflags", "+faststart"] if part.suffix.lower() != ".mkv" else []), str(fixed)],
                    capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(_ff.explain("FFmpeg could not write the chapters", r.stderr, tail=300))
        fixed.replace(part)
    finally:
        meta.unlink(missing_ok=True)
        fixed.unlink(missing_ok=True)

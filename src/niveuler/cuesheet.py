# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The music cue sheet (0.1.5, #14): each song of a cut, when it comes in and goes out, and who to credit.

    >>> sheet = nl.cuesheet.music(tl, {"thumri.wav": {"title": "Thumri", "by": "A. Singer", "licence": "CC BY 4.0"}})
    >>> sheet.save("cues.csv")

It reads the timeline only. The titles and names are the ones you give; music inside a clip's own sound, and sound
effects, are not listed.
"""
from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd

from .plan import check_write
from .result import Result

if TYPE_CHECKING:
    from .timeline import Timeline

COLUMNS = ["number", "title", "by", "licence", "in_s", "out_s", "seconds", "source_from_s", "file"]
CREDIT = ("title", "by", "licence")


def _clock(s: float) -> str:
    minutes, seconds = divmod(round(s), 60)
    return f"{minutes}:{seconds:02d}"


class MusicCues(Result):
    """One row per song: number, title, by, licence, in_s and out_s (seconds into the cut), seconds, source_from_s
    (where in the file it starts) and file. A crossfade counts for both songs."""

    kind = "music_cues"

    def __init__(self, rows: list[dict[str, Any]]):
        self.rows = rows

    def table(self) -> pd.DataFrame:
        """One row per song."""
        return pd.DataFrame(self.rows, columns=COLUMNS)

    def save(self, path: str | os.PathLike[str], *, overwrite: bool = False) -> Path:
        """Write the sheet as CSV. Never inside a folder of originals; another file only with overwrite=True."""
        from ._pipeline import _write_csv
        out = check_write(path, overwrite=overwrite)
        _write_csv(out, COLUMNS, [[r[c] for c in COLUMNS] for r in self.rows])
        return out

    def _fields(self) -> dict[str, Any]:
        return {"rows": [dict(r) for r in self.rows]}

    def __str__(self) -> str:
        rows = [f"  {r['number']}. {_clock(r['in_s'])}-{_clock(r['out_s'])}  {r['title']}"
                + (f", {r['by']}" if r["by"] else "") + (f" [{r['licence']}]" if r["licence"] else "")
                for r in self.rows]
        return "\n".join([f"music: {len(rows)} cue{'' if len(rows) == 1 else 's'}", *rows])


def music(tl: Timeline, credits: Mapping[str, Mapping[str, str]] | None = None) -> MusicCues:
    """The cut's music cue sheet. Each song is taken to play until the next one has faded in, or the cut ends; a
    file shorter than that is not noticed here.

    - `credits`: for a file's name or full path, a dict of "title", "by" and "licence". A song without a title is
      listed by its file's name. A name that matches no song is refused."""
    songs = ([tl.music] if tl.music is not None else []) + sorted(tl.songs, key=lambda s: s.at)
    given = dict(credits or {})
    known = {k for s in songs for k in (s.source, Path(s.source).name)}
    unknown = sorted(set(given) - known)
    if unknown:
        raise ValueError(f"no song in the cut is called {', '.join(unknown)}")
    for name, entry in given.items():
        if set(entry) - set(CREDIT):
            raise ValueError(f"{name}: a credit has title, by and licence, not {sorted(set(entry) - set(CREDIT))}")
    total = tl.duration
    songs = [s for s in songs if s.at < total]
    rows: list[dict[str, Any]] = []
    for i, s in enumerate(songs):
        end = min(total, songs[i + 1].at + songs[i + 1].fade) if i + 1 < len(songs) else total
        entry = given.get(s.source) or given.get(Path(s.source).name) or {}
        rows.append({"number": i + 1, "title": entry.get("title") or Path(s.source).stem, "by": entry.get("by", ""),
                     "licence": entry.get("licence", ""), "in_s": round(s.at, 3), "out_s": round(end, 3),
                     "seconds": round(end - s.at, 3), "source_from_s": round(s.start, 3), "file": s.source})
    return MusicCues(rows)

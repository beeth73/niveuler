# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Captions (0.1.5, #8 and #15): check a subtitle file against its film, stack two scripts in one file, and time
verses from taps. The words are always the ones you give; nothing here transcribes or translates.

    >>> print(nl.captions.check("talk.srt", "talk.mp4"))            # too fast? too long? past the end?
    >>> nl.captions.two_script("talk.mr.srt", "talk.en.srt", "both.srt")
    >>> cues = nl.captions.verses("ovi.txt", [12.0, 16.4, 21.1], end=27.0)
"""
from __future__ import annotations

import os
import unicodedata
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd

from . import _probe, text
from .notes import Note
from .result import Result

if TYPE_CHECKING:
    from .timeline import Timeline

EDGE = 0.04        # seconds: about a frame, the slack given to a cue that ends on a cut or with the film


def _cues(source: Any) -> pd.DataFrame:
    """start_s, end_s, text from an .srt or .vtt file, a transcript, or a table."""
    if isinstance(source, str | Path):
        return text.read_subtitles(source)
    table: pd.DataFrame = source.segments if hasattr(source, "segments") else source
    missing = [c for c in ("start_s", "end_s", "text") if c not in getattr(table, "columns", ())]
    if missing:
        raise ValueError(f"captions are an .srt or .vtt file, a transcript, or a table with start_s, end_s and "
                         f"text; this has no {', '.join(missing)}")
    return table


def _visible(line: str) -> int:
    """Characters as a reader counts them, near enough: marks written on a letter (matras, virama, accents) and
    joiners are not counted again."""
    return sum(1 for c in line if unicodedata.category(c)[0] != "M" and unicodedata.category(c) != "Cf")


class CaptionCheck(Result):
    """What `check` found: `notes` (empty when every cue passes), and the limits it held them to."""

    kind = "caption_check"

    def __init__(self, cues: int, notes: list[Note], limits: dict[str, Any]):
        self.cues, self.notes, self.limits = cues, notes, limits

    @property
    def ok(self) -> bool:
        """True when no cue drew a note."""
        return not self.notes

    def _fields(self) -> dict[str, Any]:
        return {"cues": self.cues, "ok": self.ok, "limits": self.limits, "notes": [n.to_dict() for n in self.notes]}

    def __str__(self) -> str:
        head = f"{self.cues} captions: " + ("no problems found" if self.ok else f"{len(self.notes)} to look at")
        more = [f"  ... {len(self.notes) - 20} more"] if len(self.notes) > 20 else []
        return "\n".join([head, *(f"  {n}" for n in self.notes[:20]), *more])


def check(subtitles: Any, film: str | os.PathLike[str] | Timeline | None = None, *,
          cuts: Iterable[float] | None = None, max_cps: float = 17.0, max_line: int = 42, max_lines: int = 2,
          min_s: float = 1.0) -> CaptionCheck:
    """Check captions against a film and against what a viewer can read.

    subtitles: an .srt or .vtt file, a transcript, or a table with start_s, end_s, text.
    film:      a rendered file, or the Timeline (then its cuts are known too); without it, nothing is checked
               against the film.
    cuts:      times of the film's cuts, when `film` is a file and you know them.

    The limits are common broadcast practice, not a standard niveuler certifies: 17 characters a second, 42 a
    line, 2 lines, on screen for a second at least."""
    table = _cues(subtitles)
    duration = None
    if film is not None and not isinstance(film, str | os.PathLike):
        duration, cuts = film.duration, film.cuts() if cuts is None else cuts
    elif film is not None:
        duration = _probe.av_fields(Path(film).expanduser()).get("dur_s")
        if not duration:
            raise ValueError(f"{Path(film).name} has no length that could be read")
    notes: list[Note] = []
    previous_end = None
    rows = sorted(((float(r.start_s), float(r.end_s), str(r.text)) for r in table.itertuples()), key=lambda r: r[:2])
    for i, (a, b, words) in enumerate(rows, 1):
        where = f"caption {i} at {a:.2f} s"

        def note(kind: str, what: str, cue: int = i, where: str = where, **data: Any) -> None:
            notes.append(Note(f"{where}: {what}", f"captions.{kind}", cue=cue, **data))

        if b <= a:
            note("timing", "ends before it starts")
            continue
        lines = [ln for ln in words.split("\n") if ln.strip()]
        if a < 0 or (duration is not None and b > duration + EDGE):
            note("outside", f"runs outside the film ({a:.2f} to {b:.2f} s)")
        if previous_end is not None and a < previous_end - 0.001:
            note("overlap", f"starts {previous_end - a:.2f} s before the one before it ends")
        previous_end = max(b, previous_end or b)
        if b - a < min_s - 0.001:
            note("short", f"on screen {b - a:.2f} s, under {min_s:g} s")
        cps = sum(map(_visible, lines)) / (b - a)
        if cps > max_cps:
            note("fast", f"{cps:.0f} characters a second, over {max_cps:g}", cps=round(cps, 1))
        longest = max(map(_visible, lines), default=0)
        if longest > max_line:
            note("long_line", f"a line of {longest} characters, over {max_line}")
        if len(lines) > max_lines:
            note("lines", f"{len(lines)} lines, over {max_lines}")
        across = [c for c in (cuts or ()) if a + EDGE < c < b - EDGE]
        if across:
            note("across_cut", f"stays up across the cut at {across[0]:.2f} s")
    return CaptionCheck(len(rows), notes, {"max_cps": max_cps, "max_line": max_line, "max_lines": max_lines,
                                           "min_s": min_s})


class TwoScript(Result):
    """What `two_script` wrote: the file, its cues, and a note for every cue left with one script only."""

    kind = "two_script"

    def __init__(self, path: str, cues: int, notes: list[Note]):
        self.path, self.cues, self.notes = path, cues, notes

    def _fields(self) -> dict[str, Any]:
        return {"path": self.path, "cues": self.cues, "notes": [n.to_dict() for n in self.notes]}

    def __str__(self) -> str:
        return "\n".join([f"{self.cues} captions in two scripts written to {Path(self.path).name}",
                          *(f"  {n}" for n in self.notes[:20])])


def two_script(first: Any, second: Any, path: str | os.PathLike[str], *, overwrite: bool = False) -> TwoScript:
    """Write two subtitle tracks of one film as one .srt or .vtt: each cue shows `first`'s line above `second`'s,
    say Marathi above English. A cue of `second` goes with the cue of `first` that is on screen at its middle, and
    takes that cue's times. Each script keeps to one line, so no word or conjunct is broken. A cue with no partner
    is kept alone, with a note. Never inside a folder of originals; an existing file only with overwrite=True."""
    top, under = _cues(first), _cues(second)

    def one_line(words: object) -> str:
        return " ".join(str(words).split())

    partners: dict[int, list[str]] = {}
    alone = []
    spans = [(float(r.start_s), float(r.end_s), one_line(r.text)) for r in top.itertuples()]
    for r in under.itertuples():
        middle = (float(r.start_s) + float(r.end_s)) / 2
        at = next((k for k, (a, b, _) in enumerate(spans) if a <= middle < b), None)
        if at is None:
            alone.append((float(r.start_s), float(r.end_s), one_line(r.text)))
        else:
            partners.setdefault(at, []).append(one_line(r.text))
    notes, rows = [], []
    for k, (a, b, words) in enumerate(spans):
        if k not in partners:
            notes.append(Note(f"at {a:.2f} s: only the first script has a line", "captions.alone", at=a))
        rows.append((a, b, "\n".join([words, " ".join(partners[k])] if k in partners else [words])))
    for a, b, words in alone:
        notes.append(Note(f"at {a:.2f} s: only the second script has a line", "captions.alone", at=a))
        rows.append((a, b, words))
    table = pd.DataFrame(sorted(rows), columns=["start_s", "end_s", "text"])
    # max_chars: the lines are already decided; a lone long line is left whole for check() to report
    out = text.write_subtitles(table, path, max_chars=10_000, overwrite=overwrite)
    return TwoScript(str(out), len(table), notes)


def verses(lines: str | os.PathLike[str] | Iterable[str], taps: Iterable[float], *, end: float | None = None, hold: float = 4.0) -> pd.DataFrame:
    """Time verses from taps: one tap when each line begins, and the line stays until the next one does.

    lines: the verse lines, or a text file with one line each (blank lines are skipped). Your text: a machine
           transcript of singing is never used as the words.
    taps:  seconds, rising, one for each line; one more tap than lines ends the last line.
    end:   when the last line ends, if no extra tap says so; otherwise it is held `hold` seconds.

    Returns a table for `nl.text.write_subtitles`, or `nl.text.burn_plan`."""
    if isinstance(lines, str | os.PathLike):
        lines = Path(lines).expanduser().read_text(encoding="utf-8-sig").splitlines()
    words = [str(ln).strip() for ln in lines if str(ln).strip()]
    times = [float(t) for t in taps]
    if not words:
        raise ValueError("there are no verse lines")
    if len(times) not in (len(words), len(words) + 1):
        raise ValueError(f"{len(words)} lines need {len(words)} taps (or one more, to end the last), not {len(times)}")
    if times[0] < 0 or any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError("taps are times in seconds, each later than the one before")
    if len(times) == len(words):
        last = times[-1] + hold if end is None else float(end)
        if last <= times[-1]:
            raise ValueError(f"the last line starts at {times[-1]:g} s, so it cannot end at {last:g} s")
        times.append(last)
    return pd.DataFrame({"start_s": times[:-1], "end_s": times[1:], "text": words})

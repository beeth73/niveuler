# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Performance (0.1.5, #16): takes side by side by transcript, what a cut did to each performance, and repeats that
were meant. Nothing here says which take is better: a person chooses.

It reads transcripts you already have (`nl.speech.transcribe`), so it knows what the machine heard, which can be
wrong, above all for singing.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from difflib import SequenceMatcher
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd

from .result import Result

if TYPE_CHECKING:
    from .timeline import Shot, Timeline

TAKES = ["line", "text", "take", "start_s", "end_s", "heard", "match"]
INTEGRITY = ["shot", "source", "line", "what", "detail"]
EDGE = 0.05          # seconds: a cut this close to a line's start or end is not inside it
NEW_LINE = 0.7       # a pause this long starts a new line in a word-by-word transcript
SHORTER = 0.1        # a pause must lose this much to be reported


def _table(transcript: Any) -> pd.DataFrame:
    t: pd.DataFrame = transcript.segments if hasattr(transcript, "segments") else transcript
    if any(c not in getattr(t, "columns", ()) for c in ("start_s", "end_s", "text")):
        raise ValueError("a transcript is what nl.speech.transcribe returns, or a table with start_s, end_s, text")
    return t.sort_values("start_s")


def _lines(transcript: Any) -> list[tuple[float, float, str]]:
    """The transcript's lines: its segments, or, word by word, the words between pauses and sentence ends."""
    rows = [(float(r.start_s), float(r.end_s), str(r.text).strip()) for r in _table(transcript).itertuples()]
    rows = [r for r in rows if r[2]]
    if not getattr(transcript, "words", False):
        return rows
    out: list[tuple[float, float, str]] = []
    for a, b, word in rows:
        if out and a - out[-1][1] < NEW_LINE and not re.search(r"[.!?\u0964\u0965]$", out[-1][2]):
            out[-1] = (out[-1][0], b, f"{out[-1][2]} {word}")
        else:
            out.append((a, b, word))
    return out


def _plain(word: str) -> str:
    """A word for comparing: its letters, marks and digits, without case or punctuation."""
    return "".join(c for c in word.casefold() if unicodedata.category(c)[0] in "LMN")


def _words(transcript: Any) -> list[tuple[str, str, float, float]]:
    """(plain, as heard, start, end) for every word. Inside a segment the times are shared out by the words'
    lengths, so they are close, not exact; a word-by-word transcript has its own."""
    out = []
    for r in _table(transcript).itertuples():
        said = str(r.text).split()
        total = sum(map(len, said))
        t, span = float(r.start_s), float(r.end_s) - float(r.start_s)
        for w in said:
            d = span * len(w) / total
            if _plain(w):
                out.append((_plain(w), w, t, t + d))
            t += d
    return out


class Takes(Result):
    """Each line beside what every take said for it: rows of line, text, take, start_s, end_s, heard and match (0 to
    1, how closely the words agree). Lines in order, takes in the order given; nothing is ranked."""

    kind = "takes"

    def __init__(self, rows: list[dict[str, Any]]):
        self.rows = rows

    def table(self) -> pd.DataFrame:
        """One row per line per take."""
        return pd.DataFrame(self.rows, columns=TAKES)

    def _fields(self) -> dict[str, Any]:
        return {"rows": [dict(r) for r in self.rows]}

    def __str__(self) -> str:
        out, line = [], None
        for r in self.rows:
            if r["line"] != line:
                line = r["line"]
                out.append(f"{line}. {r['text']}")
            found = (f"{r['start_s']:.1f}-{r['end_s']:.1f} s, {r['match']:.0%}: {r['heard']}"
                     if r["start_s"] is not None else "not found")
            out.append(f"    {r['take']}: {found}")
        return "\n".join(out)


def takes(transcripts: Mapping[str, Any] | Iterable[Any], script: str | Path | Iterable[str] | None = None) -> Takes:
    """Put takes side by side, line by line, for a person to choose.

    - `transcripts`: one per take, from `nl.speech.transcribe`, as a list or a dict of name to transcript.
    - `script`: the lines, as a list, a text, or a text file's Path; without it, the first take's lines are used.

    Each line is matched in order, so a take that restarts a line shows one of its attempts. There is no score for
    which take is best."""
    if isinstance(transcripts, dict):
        named = list(transcripts.items())
    else:
        named = [(Path(t.path).name if hasattr(t, "path") else f"take {i}", t) for i, t in enumerate(transcripts, 1)]
    if not named:
        raise ValueError("there are no takes")
    if script is None:
        lines = [r[2] for r in _lines(named[0][1])]
    else:
        if isinstance(script, Path):
            script = script.expanduser().read_text(encoding="utf-8-sig")
        given = script.splitlines() if isinstance(script, str) else script
        lines = [str(x).strip() for x in given if str(x).strip()]
    wanted = [(i, _plain(w)) for i, line in enumerate(lines) for w in line.split() if _plain(w)]
    if not wanted:
        raise ValueError("there are no lines to match")
    found: dict[tuple[int, str], dict[str, Any]] = {}
    for name, transcript in named:
        words = _words(transcript)
        matcher = SequenceMatcher(None, [w for _, w in wanted], [w[0] for w in words], autojunk=False)
        hits: dict[int, list[int]] = {}
        for a, b, n in matcher.get_matching_blocks():
            for k in range(n):
                hits.setdefault(wanted[a + k][0], []).append(b + k)
        for i in range(len(lines)):
            mine = [w for j, w in wanted if j == i]
            at = hits.get(i, [])
            if not mine or len(at) * 3 < len(mine):        # under a third of the words: not this line
                continue
            span = words[at[0]: at[-1] + 1]
            close = SequenceMatcher(None, mine, [w[0] for w in span], autojunk=False).ratio()
            found[i, name] = {"start_s": round(span[0][2], 3), "end_s": round(span[-1][3], 3),
                              "heard": " ".join(w[1] for w in span), "match": round(close, 3)}
    nothing = {"start_s": None, "end_s": None, "heard": "", "match": 0.0}
    return Takes([{"line": i + 1, "text": text, "take": name, **found.get((i, name), nothing)}
                  for i, text in enumerate(lines) for name, _ in named])


class Integrity(Result):
    """What the cut did to each performance: rows of shot, source, line and what happened. `unchecked` lists the
    voice shots with no transcript, which nothing is known about."""

    kind = "integrity"

    def __init__(self, rows: list[dict[str, Any]], unchecked: list[int]):
        self.rows, self.unchecked = rows, unchecked

    def table(self) -> pd.DataFrame:
        """One row per finding."""
        return pd.DataFrame(self.rows, columns=INTEGRITY)

    def _fields(self) -> dict[str, Any]:
        return {"rows": [dict(r) for r in self.rows], "unchecked": list(self.unchecked)}

    def __str__(self) -> str:
        head = f"performance: {len(self.rows)} to look at" if self.rows else "performance: nothing found"
        if self.unchecked:
            head += f" (no transcript for shot{'s' if len(self.unchecked) > 1 else ''} "
            head += ", ".join(map(str, self.unchecked)) + ")"
        return "\n".join([head, *(f"  shot {r['shot']}, {Path(r['source']).name}: {r['what']}: {r['detail']}"
                                  for r in self.rows)])


def _span(shot: Shot) -> tuple[float, float]:
    """The stretch of the source a shot plays."""
    return shot.start, shot.start + shot.seconds * getattr(shot, "speed", 1.0)


def integrity(tl: Timeline, transcripts: Mapping[str, Any] | Iterable[Any]) -> Integrity:
    """For each voice shot: lines cut inside, pauses shortened, lines left out, and takes joined in the middle of a
    line.

    - `transcripts`: what `nl.speech.transcribe` returned for the sources (a list), or a dict of source path to
      transcript.

    Held and reversed shots are not performances played, and are passed over."""
    listed: Iterable[Any] = () if isinstance(transcripts, Mapping) else transcripts
    pairs = transcripts.items() if isinstance(transcripts, Mapping) else [(t.path, t) for t in listed]
    heard = {str(Path(p).expanduser().resolve()): _lines(t) for p, t in pairs}
    rows: list[dict[str, Any]] = []
    unchecked: list[int] = []
    said = []                                    # per voice shot: (number, shot, lines, at in the film, mid in, mid out)
    at = 0.0
    for i, s in enumerate(tl.shots, 1):
        here, at = at, at + s.seconds
        if not s.voice or s.still or getattr(s, "freeze", False) or getattr(s, "reverse", False):
            continue
        lines = heard.get(str(Path(s.source).resolve()))
        if lines is None:
            unchecked.append(i)
            continue
        a, b = _span(s)
        # a neighbour that carries straight on in the same file is one stretch of performance, not a cut
        before = tl.shots[i - 2] if i > 1 else None
        after = tl.shots[i] if i < len(tl.shots) else None
        carried_in = before is not None and before.source == s.source and abs(_span(before)[1] - a) < EDGE
        carried_out = after is not None and after.source == s.source and abs(_span(after)[0] - b) < EDGE
        mid_in = None if carried_in else next((x for x in lines if x[0] + EDGE < a < x[1] - EDGE), None)
        mid_out = None if carried_out else next((x for x in lines if x[0] + EDGE < b < x[1] - EDGE), None)
        for line, when, t in ((mid_in, "starts", a), (mid_out, "ends", b)):
            if line:
                rows.append({"shot": i, "source": s.source, "line": line[2], "what": "cut inside a line",
                             "detail": f"the shot {when} at {t:.2f} s, inside a line from {line[0]:.2f} to "
                                       f"{line[1]:.2f} s"})
        said.append((i, s, lines, here, mid_in, mid_out))
    for (i, s, lines, here, _, out), (j, n, more, there, into, _) in zip(said, said[1:]):
        a, b = _span(s)
        c, d = _span(n)
        if (s.source != n.source or abs(c - b) >= EDGE) and out and into:
            rows.append({"shot": j, "source": n.source, "line": into[2], "what": "takes joined mid-line",
                         "detail": f"shot {i} leaves a line unfinished and shot {j} comes in partway through one"})
        if s.source != n.source or c < b - EDGE:
            continue
        first = [x for x in lines if x[1] > a and x[0] < b]
        second = [x for x in more if x[1] > c and x[0] < d]
        if not first or not second:
            continue
        end, start = min(first[-1][1], b), max(second[0][0], c)
        dropped = [x for x in lines if x[0] >= b - EDGE and x[1] <= c + EDGE]      # wholly in what was skipped
        if dropped:
            rows.append({"shot": j, "source": n.source, "line": dropped[0][2], "what": "lines left out",
                         "detail": f"{len(dropped)} between shot {i} and shot {j}"})
            continue
        was = start - end
        now = (there + (start - c) / getattr(n, "speed", 1.0)) - (here + (end - a) / getattr(s, "speed", 1.0))
        if was - now > SHORTER and not (out or into):     # a cut inside a line is already said, not a pause
            rows.append({"shot": j, "source": n.source, "line": second[0][2], "what": "pause shortened",
                         "detail": f"{was:.2f} s before this line as performed, {now:.2f} s in the cut"})
    return Integrity(sorted(rows, key=lambda r: r["shot"]), unchecked)


def renditions(tl: Timeline) -> list[tuple[int, int, str]]:
    """Voice shots that play the same stretch of a file again: taken as meant (once more), as (shot, shot, why),
    so a review can leave them be."""
    out = []
    for j, n in enumerate(tl.shots, 1):
        for i, s in enumerate(tl.shots[: j - 1], 1):
            if not (s.voice and n.voice and s.source == n.source) or getattr(s, "freeze", False) \
                    or getattr(n, "freeze", False):
                continue
            a, b = _span(s)
            c, d = _span(n)
            both = min(b, d) - max(a, c)
            if both > SHORTER:
                out.append((i, j, f"once more: {both:.1f} s of {Path(n.source).name} heard again"))
                break
    return out

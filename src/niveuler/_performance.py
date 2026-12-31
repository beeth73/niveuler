# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Performance (0.1.5, #16): takes side by side by transcript, what a cut did to each performance, and repeats that
were meant. Nothing here says which take is better: a person chooses.

It reads transcripts you already have (`nl.speech.transcribe`), so it knows what the machine heard, which can be
wrong, above all for singing. Two nights of one piece are lined up by their sound alone.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from difflib import SequenceMatcher
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt
import pandas as pd

from .notes import Note
from .result import Result

if TYPE_CHECKING:
    from .timeline import Shot, Timeline

TAKES = ["line", "text", "take", "start_s", "end_s", "heard", "match"]
INTEGRITY = ["shot", "source", "line", "what", "detail"]
EDGE = 0.05          # seconds: a cut this close to a line's start or end is not inside it
NEW_LINE = 0.7       # a pause this long starts a new line in a word-by-word transcript
SHORTER = 0.1        # a pause must lose this much to be reported
ALIGN_SR = 8000      # sound is read at this rate to line two nights up
WINDOW = 2048        # samples in one frame of it
HOP_S = 0.1          # seconds between frames, more for very long pieces
MAX_FRAMES = 4000    # a side of the table the two nights are lined up in
NOT_ALIKE = 0.25     # mean distance along the alignment above which the two may not be one piece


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


# ------------------------------------------------------------ two nights

def _sound(source: Any) -> npt.NDArray[Any]:
    """Mono sound at ALIGN_SR: a path, or an array already read at that rate."""
    if isinstance(source, np.ndarray):
        x = np.asarray(source, np.float32)
        x = x.mean(axis=1) if x.ndim == 2 else x
    else:
        from . import audio
        x = np.asarray(audio.read(source, sr=ALIGN_SR, channels=1))[:, 0]
    if x.ndim != 1 or len(x) < ALIGN_SR or not np.isfinite(x).all():
        raise ValueError("each night is at least a second of sound")
    return x


def _features(x: npt.NDArray[Any], hop: int) -> tuple[npt.NDArray[Any], npt.NDArray[Any]]:
    """(frames x 13 unit vectors, level in dB per frame): the share of each pitch class, and one value for quiet."""
    padded = np.pad(x, (WINDOW // 2, WINDOW // 2))
    at = np.arange(0, len(x), hop)
    window = np.hanning(WINDOW)
    freqs = np.fft.rfftfreq(WINDOW, 1 / ALIGN_SR)
    use = (freqs >= 60) & (freqs <= 2000)
    classes = np.round(12 * np.log2(freqs[use] / 440.0)).astype(int) % 12
    fold = np.zeros((int(use.sum()), 12))
    fold[np.arange(len(classes)), classes] = 1.0
    chroma = np.zeros((len(at), 12))
    level = np.zeros(len(at))
    for first in range(0, len(at), 512):                      # in blocks, so a long night stays small in memory
        part = at[first:first + 512]
        frames = np.stack([padded[a:a + WINDOW] for a in part])
        level[first:first + len(part)] = 10 * np.log10((frames ** 2).mean(axis=1) + 1e-10)
        chroma[first:first + len(part)] = (np.abs(np.fft.rfft(frames * window, axis=1))[:, use] ** 2) @ fold
    chroma /= np.maximum(np.linalg.norm(chroma, axis=1, keepdims=True), 1e-12)
    quiet = level < float(np.max(level)) - 40
    chroma[quiet] = 0.0
    out = np.column_stack([chroma, quiet.astype(float)])
    out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)
    return out, level


def _dtw(cost: npt.NDArray[Any]) -> list[tuple[int, int]]:
    """The cheapest path from (0, 0) to the far corner, stepping right, down or both."""
    n, m = cost.shape
    total = np.empty((n, m))
    total[0] = np.cumsum(cost[0])
    for i in range(1, n):
        above = total[i - 1]
        step = cost[i] + np.minimum(above, np.concatenate([above[:1], above[:-1]]))
        run = np.cumsum(cost[i])
        total[i] = run + np.minimum.accumulate(step - run)     # or from the left, any number of frames
    i, j = n - 1, m - 1
    path = [(i, j)]
    while i or j:
        if not i:
            j -= 1
        elif not j:
            i -= 1
        else:
            best = min((total[i - 1, j - 1], 0), (total[i - 1, j], 1), (total[i, j - 1], 2))[1]
            i, j = i - (best != 2), j - (best != 1)
        path.append((i, j))
    return path[::-1]


class Alignment(Result):
    """Where each moment of one night is in the other. `a_s` and `b_s` are matching times; `distance` is how unlike
    the two sound along the way (0 the same, 1 nothing shared)."""

    kind = "alignment"

    def __init__(self, a: str, b: str, a_s: list[float], b_s: list[float], distance: float,
                 levels: tuple[list[float], list[float]], hop_s: float):
        self.a, self.b, self.a_s, self.b_s = a, b, a_s, b_s
        self.distance, self.levels, self.hop_s = distance, levels, hop_s
        self.notes = [Note("these two may not be the same piece: check the times by ear", "performance.unalike",
                           distance=distance)] if distance > NOT_ALIKE else []

    def at(self, seconds: float) -> float:
        """The time in night B of a time in night A."""
        return float(np.interp(float(seconds), self.a_s, self.b_s))

    def _fields(self) -> dict[str, Any]:
        return {"a": self.a, "b": self.b, "a_s": self.a_s, "b_s": self.b_s, "distance": self.distance,
                "notes": [n.to_dict() for n in self.notes]}

    def __str__(self) -> str:
        head = (f"{Path(self.a).name} and {Path(self.b).name} lined up, distance {self.distance:.2f} "
                f"(0 the same, 1 nothing shared)")
        marks = [self.a_s[int(k)] for k in np.linspace(0, len(self.a_s) - 1, 6)]
        return "\n".join([head, *(f"  {t:8.1f} s is {self.at(t):8.1f} s" for t in marks),
                          *(f"  {n}" for n in self.notes)])


def align_nights(night_a: Any, night_b: Any) -> Alignment:
    """Line up two recordings of one piece by their sound, so a moment of one night can be found in the other.

    - `night_a`, `night_b`: sound or video files (or mono arrays at 8000 Hz). Each should start and end with the
      piece: applause or talk at one end of only one night pulls the alignment there.

    The pitches sounding every tenth of a second are compared, and the two are stretched over each other (dynamic
    time warping), so a slower night is followed. It works on pitched sound; drums alone or speech line up poorly.

        >>> nights = nl.align_nights("friday.wav", "saturday.wav")
        >>> nights.at(95.0)          # where Friday's 95th second is on Saturday"""
    x, y = _sound(night_a), _sound(night_b)
    hop_s = max(HOP_S, max(len(x), len(y)) / ALIGN_SR / (MAX_FRAMES - 1))
    hop = int(np.ceil(hop_s * ALIGN_SR))
    fa, la = _features(x, hop)
    fb, lb = _features(y, hop)
    cost = np.clip(1.0 - (fa @ fb.T).astype(np.float32), 0.0, 1.0)
    path = _dtw(cost)
    hop_s = hop / ALIGN_SR
    i = np.array([p[0] for p in path])
    j = np.array([p[1] for p in path], float)
    rows = np.arange(len(fa))
    matched = np.array([j[i == r].mean() for r in rows])       # one time in B for each frame of A
    named = [("night A" if isinstance(s, np.ndarray) else str(s)) for s in (night_a, night_b)]
    return Alignment(named[0], named[1], [round(float(v), 3) for v in rows * hop_s],
                     [round(float(v), 3) for v in matched * hop_s],
                     round(float(np.mean([cost[p] for p in path])), 3),
                     ([round(float(v), 2) for v in la], [round(float(v), 2) for v in lb]), round(hop_s, 4))


def _steadiness(levels: list[float], hop_s: float, start: float, end: float) -> float:
    """How much the level moves in a stretch, in dB (the spread of half-second levels, silences aside)."""
    part = np.asarray(levels[int(start / hop_s): max(int(start / hop_s) + 1, int(np.ceil(end / hop_s)))])
    if not part.size:
        return float("inf")
    size = max(1, round(0.5 / hop_s))
    blocks = [10 * np.log10(np.mean(10 ** (part[k:k + size] / 10))) for k in range(0, len(part), size)]
    heard = [b for b in blocks if b > max(levels) - 40]
    return round(float(np.std(heard)), 2) if heard else float("inf")


class Weave(Result):
    """For each section, the night whose level moves less. `rows`: section, a_start, a_end, b_start, b_end,
    steadiness_a, steadiness_b, pick ("a" or "b"), and source, start and seconds of the pick."""

    kind = "weave"

    def __init__(self, rows: list[dict[str, Any]]):
        self.rows = rows

    def table(self) -> pd.DataFrame:
        """One row per section."""
        return pd.DataFrame(self.rows)

    def _fields(self) -> dict[str, Any]:
        return {"rows": [dict(r) for r in self.rows]}

    def __str__(self) -> str:
        rows = [f"  {r['section']:2d}. night {r['pick']}: {r['start']:.1f} s for {r['seconds']:.1f} s "
                f"(level moves {r['steadiness_a']:.1f} dB in a, {r['steadiness_b']:.1f} dB in b)" for r in self.rows]
        return "\n".join(["weave, by steadiness of level only; listen before you keep it", *rows])


def weave(nights: Alignment, sections: Iterable[float]) -> Weave:
    """Pick, for each section, the night whose level holds steadier.

    - `nights`: from `align_nights`.
    - `sections`: the seconds of night A at which each later section starts.

    Steadiness is one measured thing, not quality: a section meant to swell is "unsteady", and only your ears know
    which night was better. Nothing is cut; each row has the source, start and seconds to add to a timeline.

        >>> for r in nl.weave(nights, [62.0, 140.0]).rows:
        ...     tl.add(r["source"], start=r["start"], seconds=r["seconds"], voice=True)"""
    end = nights.a_s[-1] + nights.hop_s
    edges = [0.0, *(float(s) for s in sections), end]
    if any(y <= x for x, y in zip(edges, edges[1:])):
        raise ValueError(f"sections rise, between 0 and {end:.1f} s: pass rising seconds of night A")
    rows = []
    for k, (a0, a1) in enumerate(zip(edges, edges[1:]), 1):
        b0 = nights.at(a0) if k > 1 else nights.b_s[0]
        b1 = nights.at(a1) if a1 < end else nights.b_s[-1] + nights.hop_s
        sa = _steadiness(nights.levels[0], nights.hop_s, a0, a1)
        sb = _steadiness(nights.levels[1], nights.hop_s, b0, b1)
        pick = "b" if sb < sa else "a"
        start, stop = (a0, a1) if pick == "a" else (b0, b1)
        rows.append({"section": k, "a_start": round(a0, 3), "a_end": round(a1, 3), "b_start": round(b0, 3),
                     "b_end": round(b1, 3), "steadiness_a": sa, "steadiness_b": sb, "pick": pick,
                     "source": nights.a if pick == "a" else nights.b, "start": round(start, 3),
                     "seconds": round(stop - start, 3)})
    return Weave(rows)


# ------------------------------------------------------------ self-tapes

class SelfTape(Result):
    """What a self-tape file shows. `checks`: check, ok (True, False, or None when it could not be checked) and
    detail. Nothing in the file is changed."""

    kind = "selftape"

    def __init__(self, path: str, checks: list[dict[str, Any]]):
        self.path, self.checks = path, checks

    @property
    def ok(self) -> bool:
        """True when no check failed. A check that could not be made does not fail; read the list."""
        return all(c["ok"] is not False for c in self.checks)

    def _fields(self) -> dict[str, Any]:
        return {"path": self.path, "ok": self.ok, "checks": [dict(c) for c in self.checks]}

    def __str__(self) -> str:
        marks = {True: "ok ", False: "no ", None: "?  "}
        return "\n".join([f"self-tape {Path(self.path).name}",
                          *(f"  {marks[c['ok']]} {c['check']}: {c['detail']}" for c in self.checks)])


def _judge_tape(width: int, height: int, seconds: float, sound: npt.NDArray[Any] | None, sr: int,
                faces: list[list[tuple[float, float, float, float]]] | None, why_no_faces: str,
                transcript: Any, name: str, max_seconds: float | None) -> list[dict[str, Any]]:
    """The checks, from what was read. `faces`: per sampled frame, boxes as shares of the frame (x, y, w, h)."""
    out: list[dict[str, Any]] = []

    def said(check: str, ok: bool | None, detail: str) -> None:
        out.append({"check": check, "ok": ok, "detail": detail})

    if max_seconds is None:
        said("length", None, f"{seconds:.1f} s; no limit given")
    else:
        said("length", seconds <= max_seconds + 0.05, f"{seconds:.1f} s of {max_seconds:g} s allowed")
    said("picture", min(width, height) >= 720, f"{width}x{height}, " + ("landscape" if width >= height else "upright"))
    if sound is None or not len(sound):
        said("sound level", False, "there is no sound")
    else:
        blocks = sound[: len(sound) // (sr // 2) * (sr // 2)].reshape(-1, sr // 2)
        db = 10 * np.log10((blocks ** 2).mean(axis=1) + 1e-12) if len(blocks) else np.array([-120.0])
        loud = float(np.percentile(db, 90))
        clipped = float((np.abs(sound) >= 0.999).mean())
        if clipped > 0.001:
            said("sound level", False, f"{clipped:.1%} of the samples are at full scale: it distorts")
        elif loud < -35:
            said("sound level", False, f"quiet: the loud half seconds are at {loud:.0f} dB below full scale")
        else:
            said("sound level", True, f"the loud half seconds are at {loud:.0f} dB")
    if transcript is None:
        said("slate", None, "give a transcript (nl.speech.transcribe) to see what is said at the head")
    else:
        head = " ".join(r[2] for r in _lines(transcript) if r[0] < 10.0)
        if name:
            said("slate", _plain(name) in _plain(head), f"the first 10 s say: {head[:200] or 'nothing'}")
        else:
            said("slate", None if head else False, f"the first 10 s say: {head[:200] or 'nothing'}")
    if faces is None:
        said("framing", None, why_no_faces)
    else:
        seen = [max(f, key=lambda b: b[2] * b[3]) for f in faces if f]
        if len(seen) * 2 < len(faces) or not seen:
            said("framing", False, f"a face is found in {len(seen)} of {len(faces)} sampled frames")
        else:
            x, y, w, h = (float(np.median([b[k] for b in seen])) for k in range(4))
            cx, cy = x + w / 2, y + h / 2
            wrong = [t for t, bad in (("the face is off to one side", not 0.3 <= cx <= 0.7),
                                      ("the face sits low in the frame", cy > 0.6),
                                      ("the head touches the top", y < 0.02),
                                      ("the face is small: come closer", h < 0.15),
                                      ("the face nearly fills the frame: step back", h > 0.7)) if bad]
            said("framing", not wrong, "; ".join(wrong) or "the face is near the middle, upper half, head and shoulders")
    return out


def _faces_in(path: Path, seconds: float, width: int, height: int,
              times: list[float] | None = None) -> list[list[tuple[float, float, float, float]]]:
    """The faces in the frames at `times` (else five spread over the film), as shares of the frame."""
    from . import scoring
    from .effects import _frame_at
    w = 640
    h = max(2, round(w * height / width / 2) * 2)
    detector = scoring._detector()  # type: ignore[no-untyped-call]
    detector.setInputSize((w, h))
    out = []
    for t in times if times is not None else [seconds * (k + 0.5) / 5 for k in range(5)]:
        frame = _frame_at(path, min(t, max(0.0, seconds - 0.05)), w, h)
        bgr = np.ascontiguousarray((frame[..., ::-1] * 255).round().astype(np.uint8))
        _, found = detector.detect(bgr)
        out.append([] if found is None else [(float(f[0]) / w, float(f[1]) / h, float(f[2]) / w, float(f[3]) / h)
                                             for f in found])
    return out


def selftape(path: str | Path, *, max_seconds: float | None = None, transcript: Any = None,
             name: str = "") -> SelfTape:
    """Check the basics of a self-tape before you send it: length, picture size, sound level, the slate and framing.
    It reports and changes nothing, and says nothing about the performance.

    - `max_seconds`: the length the call allows.
    - `transcript`: of this file (`nl.speech.transcribe`), to read the slate; `name` is looked for in its first 10 s.

    Framing needs the optional face detector (`nl.integrations.available()` says whether it can run).

        >>> nl.selftape("tape.mov", max_seconds=90)"""
    from . import scoring
    from .effects import _video_info
    p = Path(path).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"{p}: no such file: give the path of the recorded tape")
    if max_seconds is not None and not max_seconds > 0:
        raise ValueError("max_seconds is more than 0")
    info = _video_info(p)
    sound = None
    if info["acodec"]:
        from . import audio
        sound = np.asarray(audio.read(p, sr=ALIGN_SR, channels=1))[:, 0]
    usable, why = scoring.faces_status()
    faces = _faces_in(p, info["dur"], info["w"], info["h"]) if usable else None
    return SelfTape(str(p), _judge_tape(info["w"], info["h"], info["dur"], sound, ALIGN_SR, faces, why, transcript,
                                        name, max_seconds))

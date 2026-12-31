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
import shutil
import subprocess
import time
import unicodedata
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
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

    - `subtitles`: an .srt or .vtt file, a transcript, or a table with start_s, end_s, text.
    - `film`: a rendered file, or the Timeline (then its cuts are known too); without it, nothing is checked
      against the film.
    - `cuts`: times of the film's cuts, when `film` is a file and you know them.

    The limits are common broadcast practice, not a standard niveuler certifies: 17 characters a second, 42 a
    line, 2 lines, on screen for a second at least."""
    table = _cues(subtitles)
    duration = None
    if film is not None and not isinstance(film, str | os.PathLike):
        duration, cuts = film.duration, film.cuts() if cuts is None else cuts
    elif film is not None:
        duration = _probe.av_fields(Path(film).expanduser()).get("dur_s")
        if not duration:
            raise ValueError(f"{Path(film).name} has no length that could be read: pass the rendered film")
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

    - `lines`: the verse lines, or a text file with one line each (blank lines are skipped). Your text: a machine
      transcript of singing is never used as the words.
    - `taps`: seconds, rising, one for each line; one more tap than lines ends the last line.
    - `end`: when the last line ends, if no extra tap says so; otherwise it is held `hold` seconds.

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
            raise ValueError(f"the last line starts at {times[-1]:g} s, so it cannot end at {last:g} s: pass a later end=")
        times.append(last)
    return pd.DataFrame({"start_s": times[:-1], "end_s": times[1:], "text": words})


def tap(lines: str | os.PathLike[str] | Iterable[str], audio: str | os.PathLike[str] | None = None, *,
        clock: Callable[[], float] = time.monotonic, ask: Callable[[str], str] = input,
        say: Callable[[str], object] = print) -> list[float]:
    """Time verses by hand in a terminal: each line is shown, and you press Enter as it begins; one more Enter ends
    the last. Returns the seconds of each press from the start, for `verses`.

    - `lines`: as `verses` takes them.
    - `audio`: a sound file to play meanwhile, through ffplay (part of FFmpeg) when it is installed.

        >>> taps = nl.captions.tap("ovi.txt", "ovi.wav")
        >>> cues = nl.captions.verses("ovi.txt", taps)"""
    if isinstance(lines, str | os.PathLike):
        lines = Path(lines).expanduser().read_text(encoding="utf-8-sig").splitlines()
    words = [str(ln).strip() for ln in lines if str(ln).strip()]
    if not words:
        raise ValueError("there are no verse lines: give a list of lines or a text file with one on each line")
    player = None
    if audio is not None:
        path = Path(audio).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"{path}: no such sound file; check the path")
    taps: list[float] = []
    try:
        ask(f"{len(words)} lines. Press Enter as each begins, and once more when the last ends. Enter to start. ")
        if audio is not None:
            ffplay = shutil.which("ffplay")
            if ffplay:
                player = subprocess.Popen([ffplay, "-nodisp", "-autoexit", "-loglevel", "error", str(path)],
                                          stdin=subprocess.DEVNULL)
            else:
                say("ffplay was not found, so nothing plays: play the recording yourself, or install FFmpeg with ffplay")
        start = clock()
        for k, line in enumerate([*words, "(end of the last line)"], 1):
            ask(f"{k if k <= len(words) else '-'}: {line} ")
            at = round(clock() - start, 3)
            taps.append(max(at, taps[-1] + 0.001) if taps else at)     # two presses at once stay in order
    except (EOFError, KeyboardInterrupt):
        raise ValueError(f"tapping stopped after {len(taps)} of {len(words) + 1} presses, and nothing was kept: run "
                         f"tap again in a terminal where you can press Enter") from None
    finally:
        if player is not None:
            player.terminate()
    return taps


# ------------------------------------------------------------ SCC (CEA-608)

_SCC_RATE = 30000 / 1001
_COLUMNS, _ROWS = 32, 4
# the basic character set: ASCII from space to DEL, except where 608 puts another letter
_BASIC = {chr(c): c for c in range(0x20, 0x7F) if chr(c) not in "*\\^_`{|}~"}
_BASIC.update(zip("\u2019\u00e1\u00e9\u00ed\u00f3\u00fa\u00e7\u00f7\u00d1\u00f1\u2588",
                  (0x27, 0x2A, 0x5C, 0x5E, 0x5F, 0x60, 0x7B, 0x7C, 0x7D, 0x7E, 0x7F)))
# special characters, sent as a doubled two-byte code (0x39, the transparent space, is left out)
_SPECIAL = dict(zip("\u00ae\u00b0\u00bd\u00bf\u2122\u00a2\u00a3\u266a\u00e0", range(0x30, 0x39)))
_SPECIAL.update(zip("\u00e8\u00e2\u00ea\u00ee\u00f4\u00fb", range(0x3A, 0x40)))
_PAC = {12: (0x13, 0x40), 13: (0x13, 0x60), 14: (0x14, 0x40), 15: (0x14, 0x60)}     # row: preamble bytes


def _parity(byte: int) -> int:
    """The byte with its top bit set so that the number of ones is odd."""
    return byte if bin(byte).count("1") % 2 else byte | 0x80


def _word(a: int, b: int) -> str:
    return f"{_parity(a):02x}{_parity(b):02x}"


def _control(a: int, b: int) -> list[str]:
    """A control code, sent twice as 608 decoders expect."""
    return [_word(a, b)] * 2


def _scc_rows(words: str, number: int) -> list[str]:
    """The cue's lines, wrapped to 32 columns; characters 608 cannot show are refused."""
    bad = sorted({c for c in words if c != "\n" and c not in _BASIC and c not in _SPECIAL})
    if bad:
        raise ValueError(f"caption {number}: CEA-608 has no {', '.join(map(repr, bad[:8]))}; SCC carries English "
                         f"and a few accented letters only (write .srt or .vtt for other scripts)")
    rows: list[str] = []
    for line in words.split("\n"):
        row = ""
        for word in line.split():
            if len(word) > _COLUMNS:
                raise ValueError(f"caption {number}: a word of {len(word)} characters does not fit {_COLUMNS} columns: break the word or shorten it")
            if row and len(row) + 1 + len(word) > _COLUMNS:
                rows.append(row)
                row = word
            else:
                row = f"{row} {word}" if row else word
        if row:
            rows.append(row)
    if not rows:
        raise ValueError(f"caption {number} has no words: remove it or give it words")
    if len(rows) > _ROWS:
        raise ValueError(f"caption {number} needs {len(rows)} rows of {_COLUMNS} columns; at most {_ROWS} fit: "
                         f"split it")
    return rows


def _scc_load(rows: list[str]) -> list[list[str]]:
    """What is sent before a caption is shown, in units that must not be broken apart."""
    units = [_control(0x14, 0x2E), _control(0x14, 0x20)]        # erase the hidden memory; load into it (pop-on)
    for k, row in enumerate(rows):
        column = (_COLUMNS - len(row)) // 2
        first, second = _PAC[16 - len(rows) + k]
        units.append(_control(first, second + 0x10 + column // 4 * 2))
        if column % 4:
            units.append(_control(0x17, 0x20 + column % 4))       # tab to the exact column
        pair: list[int] = []
        for c in row:
            if c in _SPECIAL:
                if pair:
                    units.append([_word(pair[0], 0)])
                    pair = []
                units.append(_control(0x11, _SPECIAL[c]))
                continue
            pair.append(_BASIC[c])
            if len(pair) == 2:
                units.append([_word(*pair)])
                pair = []
        if pair:
            units.append([_word(pair[0], 0)])
    return units


class SccFile(Result):
    """What `scc` wrote: the file, its captions, and a note for every caption that could not be shown on time."""

    kind = "scc"

    def __init__(self, path: str, cues: int, notes: list[Note]):
        self.path, self.cues, self.notes = path, cues, notes

    def _fields(self) -> dict[str, Any]:
        return {"path": self.path, "cues": self.cues, "notes": [n.to_dict() for n in self.notes]}

    def __str__(self) -> str:
        return "\n".join([f"{self.cues} captions written to {Path(self.path).name} (CEA-608, 29.97 drop-frame)",
                          *(f"  {n}" for n in self.notes[:20])])


def scc(subtitles: Any, path: str | os.PathLike[str], *, overwrite: bool = False) -> SccFile:
    """Write captions as a Scenarist .scc file: CEA-608 channel 1, pop-on, timed in 29.97 drop-frame.

    - `subtitles`: an .srt or .vtt file, a transcript, or a table with start_s, end_s, text.

    Lines are wrapped to 32 columns, up to 4 rows at the foot of the picture, centred. CEA-608 sends two characters
    a frame, so a caption has to be sent before it shows: one that starts too soon appears late, with a note.
    Characters outside the 608 basic and special sets are refused. Never inside a folder of originals; an existing
    file only with overwrite=True. Not yet checked against a broadcast decoder.

        >>> nl.captions.scc("talk.en.srt", "talk.scc")"""
    from . import config, timecode
    from .plan import check_write
    table = _cues(subtitles)
    cues = sorted(((float(r.start_s), float(r.end_s), str(r.text)) for r in table.itertuples()), key=lambda r: r[:2])
    if not cues:
        raise ValueError("there are no captions")
    loads: list[list[list[str]]] = []
    shows: list[int] = []
    ends: list[int] = []
    notes: list[Note] = []
    free = 0                                          # the first frame after the previous caption was shown
    for i, (a, b, words) in enumerate(cues, 1):
        if a < 0 or b <= a:
            raise ValueError(f"caption {i} runs from {a:g} to {b:g} s")
        load = _scc_load(_scc_rows(words, i))
        need = sum(map(len, load))
        wanted = round(a * _SCC_RATE)
        show = max(wanted, free + need + 2 * len(ends))     # room left for the erase codes that may fall inside
        if show - wanted > 1:
            late = (show - wanted) / _SCC_RATE
            if show >= round(b * _SCC_RATE):
                raise ValueError(f"caption {i} at {a:.2f} s cannot be sent in time: it takes {need} frames; give the "
                                 f"captions before it more room")
            notes.append(Note(f"caption {i} appears {late:.2f} s late: it takes {need} frames to send",
                              "captions.scc_late", cue=i, late=round(late, 3)))
        loads.append(load)
        shows.append(show)
        ends.append(max(show + 2, round(b * _SCC_RATE)))
        free = show + 2
    slots: dict[int, str] = {}

    def put(at: int, unit: list[str]) -> None:
        for k, word in enumerate(unit):
            slots[at + k] = word

    for k, show in enumerate(shows):
        put(show, _control(0x14, 0x2F))                  # end of caption: the hidden memory is shown
        following = shows[k + 1] if k + 1 < len(shows) else None
        if following is None or ends[k] + 2 <= following:
            put(ends[k], _control(0x14, 0x2C))           # erase the screen; otherwise the next one replaces it
    for load, show in zip(loads, shows):
        at = show
        for unit in reversed(load):                      # backwards from the moment of showing, around erases
            at -= len(unit)
            while any(at + k in slots for k in range(len(unit))):
                at -= 1
            if at < 0:
                raise ValueError("a caption cannot be sent before the film starts: start the first caption later")
            put(at, unit)
    lines: list[tuple[int, list[str]]] = []
    previous = -2
    for frame in sorted(slots):
        if frame != previous + 1:
            lines.append((frame, []))
        lines[-1][1].append(slots[frame])
        previous = frame
    rate = timecode.rate("29.97", drop=True)
    body = "Scenarist_SCC V1.0\n\n" + "".join(f"{timecode.of(f, rate)}\t{' '.join(w)}\n\n" for f, w in lines)
    out = Path(path).expanduser()
    if out.suffix.lower() != ".scc":
        raise ValueError(f"an SCC file is named .scc, not {out.name!r}: name it so")
    out = check_write(out, overwrite=overwrite)
    config.write_text_atomic(out, body)
    return SccFile(str(out), len(cues), notes)


# ------------------------------------------------------------ two scripts of one weight

def _stem(ink: Any) -> float:
    """The usual width of an upright stroke, over the height of the inked picture: the median run of ink along the
    rows of the middle half."""
    rows = np.flatnonzero(ink.any(axis=1))
    if not rows.size:
        raise ValueError("the sample drew nothing: pass a sample in letters the font has")
    height = int(rows[-1] - rows[0] + 1)
    runs: list[int] = []
    for row in ink[rows[0] + height // 4: rows[0] + 3 * height // 4 + 1]:
        edges = np.flatnonzero(np.diff(np.concatenate([[0], row.astype(np.int8), [0]])))
        runs += [int(b - a) for a, b in zip(edges[::2], edges[1::2])]
    if not runs:
        raise ValueError("no upright strokes found: pass a sample with letters that have them")
    return float(np.median(runs)) / height


def weight_match(first: Any, second: Any, *, first_sample: str = "nhlimu", second_sample: str = "कमलपन",
                 tolerance: float = 0.25) -> dict[str, Any]:
    """Whether two fonts look about as heavy, for two scripts on one screen: each sample is drawn and the width of
    its upright strokes measured against its height.

    - `first`, `second`: a font file, or a loaded Pillow font.
    - `tolerance`: how far the ratio may be from 1.

    Returns {"first", "second" (stroke over height), "ratio" (second over first), "matched", "advice"}. It is a rough
    measure of weight, not of size or style: look at the two together.

        >>> nl.captions.weight_match("NotoSans-Regular.ttf", "NotoSansDevanagari-Regular.ttf")"""
    from PIL import Image, ImageDraw, ImageFont
    stems = []
    for font, sample in ((first, first_sample), (second, second_sample)):
        if isinstance(font, str | os.PathLike):
            path = Path(font).expanduser()
            if not path.is_file():
                raise FileNotFoundError(f"{path}: no such font file; pass the path of a .ttf or .otf")
            font = ImageFont.truetype(str(path), 200)
        left, top, right, bottom = font.getbbox(sample)
        picture = Image.new("L", (int(right - left) + 40, int(bottom - top) + 40), 0)
        ImageDraw.Draw(picture).text((20 - left, 20 - top), sample, font=font, fill=255)
        stems.append(_stem(np.asarray(picture) > 127))
    ratio = stems[1] / stems[0]
    matched = abs(ratio - 1) <= tolerance
    advice = "" if matched else ("choose a " + ("lighter" if ratio > 1 else "heavier") + " weight of the second font, "
                                 "or a " + ("heavier" if ratio > 1 else "lighter") + " one of the first")
    return {"first": round(stems[0], 4), "second": round(stems[1], 4), "ratio": round(ratio, 3), "matched": matched,
            "advice": advice}


# ------------------------------------------------------------ verses off the faces

def place(table: pd.DataFrame, faces: list[list[tuple[float, float, float, float]]] | None = None, *,
          film: str | os.PathLike[str] | None = None, band: float = 0.25) -> pd.DataFrame:
    """A copy of a caption or verse table with `position` "bottom" or "top" for each row, keeping words off faces.

    - `faces`: for each row, the face boxes as shares of the frame (x, y, width, height).
    - `film`: instead of `faces`, the film the rows belong to: a frame at each row's middle is searched with the
      optional face detector.
    - `band`: the share of the frame's height the words take.

    Bottom unless a face is there and the top covers less of one. Where faces fill both, the less covered wins.

        >>> verses = nl.captions.place(nl.captions.verses(lines, taps), film="poem.mp4")"""
    if not 0 < band <= 0.5:
        raise ValueError(f"band is {band!r}: give a share of the height, more than 0 and at most 0.5")
    if faces is None:
        if film is None:
            raise ValueError("nothing says where the faces are: pass faces= (a list per row) or film=")
        faces = _faces_at(film, [(float(a) + float(b)) / 2 for a, b in zip(table.start_s, table.end_s)])
    if len(faces) != len(table):
        raise ValueError(f"{len(faces)} lists of faces for {len(table)} rows: give one list per row, empty for none")

    def covered(boxes: list[tuple[float, float, float, float]], top: float, bottom: float) -> float:
        return sum(w * max(0.0, min(y + h, bottom) - max(y, top)) for _, y, w, h in boxes)

    out = table.copy()
    out["position"] = ["top" if covered(f, 0.0, band) < covered(f, 1 - band, 1.0) else "bottom" for f in faces]
    return out


def _faces_at(film: str | os.PathLike[str], times: list[float]) -> list[list[tuple[float, float, float, float]]]:
    from . import scoring
    from ._performance import _faces_in
    from .effects import _video_info
    path = Path(film).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"{path}: no such film; pass the path of the video the captions belong to")
    usable, why = scoring.faces_status()
    if not usable:
        raise RuntimeError(f"faces cannot be found here: {why}. Or pass faces= yourself")
    info = _video_info(path)
    return _faces_in(path, info["dur"], info["w"], info["h"], times)

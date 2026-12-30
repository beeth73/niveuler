# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The pipeline (0.1.5, #17): selects and stringouts, client notes, and the konte (the cut as a sheet).

Everything is kept where you can see it: selects in a CSV or JSON file you name, client notes on the timeline
(`tl.client_notes`), and the konte as a CSV you can edit and build a cut from again.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd

from . import _probe, config
from .catalog import sha256
from .plan import check_write, json_with
from .result import Result

if TYPE_CHECKING:
    from .timeline import Timeline

SELECT = ["path", "id", "start", "end", "rating", "tags"]
KONTE = ["number", "file", "start", "seconds", "koma", "sound", "voice", "hold", "speed", "reverse", "freeze"]
FLAGS = ("sound", "voice", "reverse", "freeze")
NOTE = ["n", "time", "note", "who", "status", "answer"]
MAX_NOTES = 2000


def _read_csv(path: Path) -> list[list[str]]:
    if path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError(f"{path.name} is over 8 MB: too large for a sheet")
    text = path.read_text(encoding="utf-8-sig")
    return [r for r in csv.reader(io.StringIO(text)) if any(c.strip() for c in r)]


def _write_csv(path: Path, header: list[str], rows: list[list[Any]]) -> None:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    config.write_text_atomic(path, out.getvalue())


def _number(name: str, raw: Any, lo: float, hi: float, *, lo_open: bool = False) -> float:
    from .timeline import _num
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, not {raw!r}") from None
    return _num(name, value, lo, hi, lo_open=lo_open)


# ------------------------------------------------------------ selects

def _check_select(row: dict[str, Any], what: str) -> dict[str, Any]:
    from .timeline import MAX_AT
    start = _number(f"{what} start", row.get("start"), 0.0, MAX_AT)
    end = _number(f"{what} end", row.get("end"), start, MAX_AT, lo_open=True)
    rating = _number(f"{what} rating", row.get("rating") or 0, 0, 5)
    if rating != int(rating):
        raise ValueError(f"{what} rating is a whole number from 0 to 5")
    tags = row.get("tags") or []
    if isinstance(tags, str):
        tags = tags.split(";")
    tags = list(dict.fromkeys(str(t).strip() for t in tags if str(t).strip()))
    if len(tags) > 20 or any(len(t) > 50 or ";" in t for t in tags):
        raise ValueError(f"{what}: at most 20 tags of up to 50 characters, without \";\"")
    return {"path": str(row.get("path") or ""), "id": str(row.get("id") or ""), "start": start, "end": end,
            "rating": int(rating), "tags": tags}


def load_selects(path: str | os.PathLike[str]) -> pd.DataFrame:
    """The selects in a .csv or .json file that `select` wrote (or you did)."""
    p = Path(path).expanduser()
    if p.suffix.lower() == ".json":
        d = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(d, dict) or not isinstance(d.get("selects"), list):
            raise ValueError(f"{p.name}: not a selects file")
        raw = d["selects"]
    else:
        rows = _read_csv(p)
        if not rows or not {"path", "start", "end"} <= set(rows[0]):
            raise ValueError(f"{p.name}: a selects sheet has the columns {', '.join(SELECT)}")
        raw = [dict(zip(rows[0], r)) for r in rows[1:]]
    return pd.DataFrame([_check_select(r, f"select {i}") for i, r in enumerate(raw, 1)], columns=SELECT)


def _is_selects(p: Path) -> bool:
    if p.suffix.lower() == ".json":
        return json_with("selects")(p)
    try:
        return _read_csv(p)[0] == SELECT
    except (OSError, ValueError, IndexError):
        return False


def select(selects: str | os.PathLike[str] | pd.DataFrame | None, media: Any, start: float, end: float, *, rating: int = 0,
           tags: str | Iterable[str] = ()) -> pd.DataFrame:
    """Mark a range of a file as worth keeping, and return all the selects.

    - `selects`: the .csv or .json file to keep them in (made if missing), a table of selects to add to, or None.
    - `media`: the file, or its row from a media table.
    - `start`, `end`: the range in seconds (for a still, only end - start, its hold, matters).
    - `rating`: 0 (none) to 5.
    - `tags`: words to group by.

        >>> select("selects.csv", "interview.mp4", 12.0, 19.5, rating=4, tags=["answer"])"""
    path = media if isinstance(media, str | os.PathLike) else media["path"]
    p = Path(path).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"{p}: no such file")
    row = _check_select({"path": str(p.resolve()), "id": sha256(p), "start": start, "end": end, "rating": rating,
                         "tags": [tags] if isinstance(tags, str) else list(tags)}, "the select")
    target = None
    if isinstance(selects, str | os.PathLike):
        target = Path(selects).expanduser()
        if target.suffix.lower() not in (".csv", ".json"):
            raise ValueError("selects are kept in a .csv or .json file")
        rows = load_selects(target).to_dict("records") if target.is_file() else []
    else:
        rows = [] if selects is None else selects.to_dict("records")
    rows.append(row)
    if target is not None:
        out = check_write(target, ours=_is_selects)
        if out.suffix.lower() == ".json":
            config.write_text_atomic(out, json.dumps({"selects": rows}, indent=1, ensure_ascii=False))
        else:
            _write_csv(out, SELECT, [[*(r[c] for c in SELECT[:-1]), ";".join(r["tags"])] for r in rows])
    return pd.DataFrame(rows, columns=SELECT)


def _ordered(rows: list[dict[str, Any]], by: str) -> list[dict[str, Any]]:
    """The selects in stringout order."""
    first: dict[str, int] = {}
    for i, r in enumerate(rows):
        first.setdefault(r["path"], i)
    place: dict[str, Callable[[dict[str, Any]], Any]] = {"file": lambda r: (first[r["path"]], r["start"]),
             "rating": lambda r: (-r["rating"], first[r["path"]], r["start"]),
             "tag": lambda r: (not r["tags"], r["tags"][:1], first[r["path"]], r["start"])}
    if by not in place:
        raise ValueError(f"by is tag, rating or file, not {by!r}")
    return sorted(rows, key=place[by])


def stringout(selects: str | os.PathLike[str] | pd.DataFrame, by: str = "file", *, size: tuple[int, int] = (1920, 1080),
              fps: float | None = None) -> Timeline:
    """A Timeline of the selected ranges end to end, grouped: by "file" (as first selected, then by time), by
    "rating" (best first) or by "tag" (each select once, under its first tag; untagged last). `selects` is the
    file or the table."""
    from .timeline import MAX_SHOTS, Timeline
    table = load_selects(selects) if isinstance(selects, str | os.PathLike) else selects
    rows = _ordered(table.to_dict("records"), by)
    if not rows:
        raise ValueError("there are no selects")
    if len(rows) > MAX_SHOTS:
        raise ValueError(f"at most {MAX_SHOTS} selects fit one timeline")
    tl = Timeline(size=size) if fps is None else Timeline(size=size, fps=fps)
    for r in rows:
        tl.add(r["path"], start=r["start"], seconds=r["end"] - r["start"])
    return tl


# ------------------------------------------------------------ openers

def openers(tl: Timeline, shots: Iterable[int]) -> dict[int, Timeline]:
    """Versions of the cut that each open on another shot, to watch side by side: for every number in `shots`
    (1 is the first), a copy with that shot moved to the front. The cut itself is not changed, and none is chosen.
    Cuts that were snapped to the music are not snapped again."""
    wanted = list(dict.fromkeys(shots))
    if not 1 <= len(wanted) <= 6:
        raise ValueError("give 1 to 6 shots to try as openings")
    bad = [n for n in wanted if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= len(tl.shots)]
    if bad:
        raise ValueError(f"there is no shot {bad[0]}: shots are 1 to {len(tl.shots)}")
    out = {}
    for n in wanted:
        version = tl.copy()
        out[n] = version if n == 1 else version.move(n, 1)
    return out


# ------------------------------------------------------------ client notes

def _seconds(raw: str) -> float:
    """12.5, 1:02.5 or 0:01:02.5, as seconds."""
    from .timeline import MAX_AT
    s = raw.strip()
    if not re.fullmatch(r"(\d{1,3}:){0,2}\d{1,7}(\.\d+)?", s):
        raise ValueError(f"a time is seconds, m:ss or h:mm:ss, not {raw!r}")
    total = 0.0
    for part in s.split(":"):
        total = total * 60 + float(part)
    return _number("time", total, 0.0, MAX_AT)


def check_client_notes(raw: object) -> list[dict[str, Any]]:
    """`tl.client_notes` as read from a saved timeline, every field checked."""
    from .timeline import MAX_AT
    if not isinstance(raw, list) or len(raw) > MAX_NOTES:
        raise ValueError(f"client notes are a list of at most {MAX_NOTES}")
    out = []
    for i, r in enumerate(raw, 1):
        if not isinstance(r, dict) or set(r) != set(NOTE):
            raise ValueError(f"client note {i} has the fields {', '.join(NOTE)}")
        texts = {k: r[k] for k in ("note", "who", "status", "answer")}
        if not all(isinstance(v, str) and len(v) <= 500 for v in texts.values()) or \
                r["status"] not in ("open", "addressed", "declined") or r["n"] != i or isinstance(r["n"], bool):
            raise ValueError(f"client note {i}: numbered in order, text of up to 500 characters, and open, "
                             f"addressed or declined")
        out.append({"n": i, "time": _number(f"client note {i} time", r["time"], 0.0, MAX_AT), **texts})
    return out


class ClientNotes(Result):
    """The client notes on a cut and where each stands: open, addressed (how) or declined (why)."""

    kind = "client_notes"

    def __init__(self, notes: list[dict[str, Any]]):
        self.notes = notes

    def table(self) -> pd.DataFrame:
        """One row per note."""
        return pd.DataFrame(self.notes, columns=NOTE)

    def _fields(self) -> dict[str, Any]:
        return {"notes": [dict(r) for r in self.notes],
                **{s: sum(r["status"] == s for r in self.notes) for s in ("open", "addressed", "declined")}}

    def __str__(self) -> str:
        d = self._fields()
        rows = [f"  {r['n']}. {r['time']:.1f} s {r['status']}: {r['note']}"
                + (f" ({r['who']})" if r["who"] else "") + (f" - {r['answer']}" if r["answer"] else "")
                for r in self.notes]
        return "\n".join([f"client notes: {d['open']} open, {d['addressed']} addressed, {d['declined']} declined",
                          *rows])


def notes_table(tl: Any) -> ClientNotes:
    """The client notes kept on the cut."""
    return ClientNotes([dict(r) for r in getattr(tl, "client_notes", [])])


def notes_import(tl: Any, csv_path: str | os.PathLike[str]) -> ClientNotes:
    """Add a client's notes to the cut as open notes, from rows of time,note[,who] (a header row is allowed).
    Times are seconds, m:ss or h:mm:ss into the film. Nothing is added unless every row can be read."""
    p = Path(csv_path).expanduser()
    rows = _read_csv(p)
    if rows and rows[0][0].strip().lower() == "time":
        rows = rows[1:]
    have = list(getattr(tl, "client_notes", []))
    if len(have) + len(rows) > MAX_NOTES:
        raise ValueError(f"a cut keeps at most {MAX_NOTES} client notes")
    new = []
    for i, r in enumerate(rows, 1):
        if len(r) < 2 or not r[1].strip():
            raise ValueError(f"{p.name}, note {i}: give time,note[,who]")
        note, who = r[1].strip(), r[2].strip() if len(r) > 2 else ""
        if len(note) > 500 or len(who) > 100:
            raise ValueError(f"{p.name}, note {i}: a note is at most 500 characters and a name 100")
        new.append({"n": len(have) + i, "time": _seconds(r[0]), "note": note, "who": who, "status": "open",
                    "answer": ""})
    tl.client_notes = have + new
    return notes_table(tl)


def _answer(tl: Any, n: int, status: str, words: str) -> Timeline:
    have = getattr(tl, "client_notes", [])
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= len(have):
        raise ValueError(f"there is no client note {n}: there are {len(have)}")
    if not isinstance(words, str) or not words.strip() or len(words) > 500:
        raise ValueError("say how or why, in up to 500 characters")
    have[n - 1].update(status=status, answer=words.strip())
    done: Timeline = tl
    return done


def address(tl: Timeline, n: int, how: str) -> Timeline:
    """Mark client note `n` as addressed, saying how. Returns the timeline."""
    return _answer(tl, n, "addressed", how)


def decline(tl: Timeline, n: int, why: str) -> Timeline:
    """Mark client note `n` as declined, saying why. Returns the timeline."""
    return _answer(tl, n, "declined", why)


# ------------------------------------------------------------ the konte

class Konte(Result):
    """The cut as a sheet, one row per cut: number, file, start, seconds, seconds+koma at the film's rate,
    whether the clip's sound is on, whether it is a voice, and the reason for a hold."""

    kind = "konte"

    def __init__(self, rows: list[dict[str, Any]], fps: float):
        self.rows, self.fps = rows, fps

    def table(self) -> pd.DataFrame:
        """One row per cut."""
        return pd.DataFrame(self.rows, columns=KONTE)

    def save(self, path: str | os.PathLike[str], *, overwrite: bool = False) -> Path:
        """Write the sheet as CSV. Never inside a folder of originals; another file only with overwrite=True."""
        out = check_write(path, overwrite=overwrite)
        _write_csv(out, KONTE, [[("yes" if r[c] else "no") if c in FLAGS else r[c] for c in KONTE]
                                for r in self.rows])
        return out

    def _fields(self) -> dict[str, Any]:
        return {"fps": self.fps, "rows": [dict(r) for r in self.rows]}

    def __str__(self) -> str:
        rows = [f"  {r['number']:3d}. {r['koma']:>7}  {Path(r['file']).name}"
                + (" (voice)" if r["voice"] else "") + (f" hold: {r['hold']}" if r["hold"] else "")
                for r in self.rows]
        return "\n".join([f"konte: {len(rows)} cuts, seconds+koma at {self.fps:g} a second", *rows])


def konte(tl: Timeline) -> Konte:
    """The cut's konte. Lengths in seconds+koma are counted from the film's start, so they add up to its frames."""
    base = round(tl.fps)
    rows, t, done = [], 0.0, 0
    for i, s in enumerate(tl.shots, 1):
        t += s.seconds
        frames = round(t * tl.fps) - done
        done += frames
        rows.append({"number": i, "file": s.source, "start": round(s.start, 4), "seconds": round(s.seconds, 4),
                     "koma": f"{frames // base}+{frames % base}", "sound": s.sound, "voice": s.voice, "hold": s.hold,
                     "speed": getattr(s, "speed", 1.0), "reverse": getattr(s, "reverse", False),
                     "freeze": getattr(s, "freeze", False)})
    return Konte(rows, tl.fps)


def _yes(raw: str, what: str, default: bool) -> bool:
    word = raw.strip().lower()
    if not word:
        return default
    if word in ("yes", "true", "1", "on"):
        return True
    if word in ("no", "false", "0", "off"):
        return False
    raise ValueError(f"{what} is yes or no, not {raw!r}")


def from_konte(csv_path: str | os.PathLike[str], size: tuple[int, int], fps: float) -> Timeline:
    """A Timeline from a konte sheet. Needs the columns file and seconds or koma; start, sound, voice and hold are
    optional; speed, reverse and freeze too; rows are cuts in order. Every value is checked as Timeline.load checks it, and every file must exist
    (a relative path is from the sheet's folder). It holds the shots only: no titles, song or dissolves."""
    from .timeline import FPS_RANGE, MAX_SHOTS, Timeline, _num
    p = Path(csv_path).expanduser()
    sheet = _read_csv(p)
    head = [c.strip().lower() for c in sheet[0]] if sheet else []
    if "file" not in head or not {"seconds", "koma"} & set(head):
        raise ValueError(f"{p.name}: a konte has the columns file and seconds (or koma)")
    if len(sheet) - 1 > MAX_SHOTS:
        raise ValueError(f"at most {MAX_SHOTS} cuts fit one timeline")
    fps = _num("fps", fps, *FPS_RANGE)
    shots = []
    for i, cells in enumerate(sheet[1:], 1):
        r = dict(zip(head, (c.strip() for c in cells)))
        src = Path(r.get("file") or "").expanduser()
        src = src if src.is_absolute() else p.parent / src
        if not r.get("file") or not src.is_file():
            raise FileNotFoundError(f"cut {i}: {r.get('file')!r} is not a file")
        kind = _probe.kind_of(src)
        if kind not in ("photo", "video"):
            raise ValueError(f"cut {i}: {src.name} is not a picture or a video")
        koma = None
        if r.get("koma"):
            m = re.fullmatch(r"(\d{1,6})\+(\d{1,3})", r["koma"])
            if not m or int(m[2]) >= round(fps):
                raise ValueError(f"cut {i}: koma is seconds+frames, such as 2+6, not {r['koma']!r}")
            koma = (int(m[1]) * round(fps) + int(m[2])) / fps
        seconds = _number(f"cut {i} seconds", r["seconds"], 0.0, 1e9, lo_open=True) if r.get("seconds") else koma
        if seconds is None:
            raise ValueError(f"cut {i}: give seconds or koma")
        if koma is not None and abs(koma - seconds) > 1.0 / fps + 1e-3:
            raise ValueError(f"cut {i}: seconds ({seconds:g}) and koma ({r['koma']}) disagree; clear the one "
                             f"you did not mean")
        still = kind == "photo"
        shots.append({"source": str(src.resolve()), "seconds": seconds, "still": still,
                      "start": 0.0 if still else (r.get("start") or "0"),
                      "sound": not still and _yes(r.get("sound", ""), f"cut {i} sound", True),
                      "voice": not still and _yes(r.get("voice", ""), f"cut {i} voice", False),
                      "hold": r.get("hold", "")})
        shots[-1]["start"] = _number(f"cut {i} start", shots[-1]["start"], 0.0, 1e9)
        speed = _number(f"cut {i} speed", r.get("speed") or 1, 0.1, 8.0)       # given to the shot only when set
        if speed != 1.0:
            shots[-1]["speed"] = speed
        for flag in ("reverse", "freeze"):
            if _yes(r.get(flag, ""), f"cut {i} {flag}", False):
                shots[-1][flag] = True
    return Timeline.load({"size": list(size), "fps": fps, "shots": shots})

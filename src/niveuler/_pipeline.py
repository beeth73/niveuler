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
from collections.abc import Callable, Iterable, Mapping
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
KONTE = ["number", "file", "start", "seconds", "koma", "sound", "voice", "hold", "speed", "reverse", "freeze",
         "thumbnail", "camera", "action"]
NOTES = {"thumbnail": 1024, "camera": 200, "action": 200}     # what a person writes on a cut, and its length
FLAGS = ("sound", "voice", "reverse", "freeze")
NOTE = ["n", "time", "note", "who", "status", "answer"]
MAX_NOTES = 2000


def _read_csv(path: Path) -> list[list[str]]:
    if path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError(f"{path.name} is over 8 MB: too large for a sheet: split it into smaller sheets")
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
            raise ValueError(f"{p.name}: not a selects file: give the file that select() wrote")
        raw = d["selects"]
    else:
        rows = _read_csv(p)
        if not rows or not {"path", "start", "end"} <= set(rows[0]):
            raise ValueError(f"{p.name}: a selects sheet has the columns {', '.join(SELECT)}: add that header row")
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
        raise FileNotFoundError(f"{p}: no such file: give the path of an existing file")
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


# ------------------------------------------------------------ dailies

_DAY_DATE = re.compile(r"(?<!\d)(20\d\d)[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?!\d)")
_DAY_WORD = re.compile(r"(?<![a-z])day[ _.-]?(\d{1,3})(?!\d)", re.IGNORECASE)
_SCENE = re.compile(r"(?<![a-z])(?:scene|scn|sc)[ _.-]?(\d{1,4}[a-z]?)(?![a-z\d])", re.IGNORECASE)


def _natural(text: str) -> list[int | str]:
    return [int(t) if t.isdecimal() else t.casefold() for t in re.split(r"(\d+)", text)]


def _found(parts: list[str], *patterns: re.Pattern[str]) -> re.Match[str] | None:
    """The first match in the file's name, else in the nearest folder that has one."""
    for part in reversed(parts):
        for pattern in patterns:
            m = pattern.search(part)
            if m:
                return m
    return None


def dailies_plan(files: Iterable[str | os.PathLike[str]]) -> dict[str, Any]:
    """Group clips into dailies by shooting day and scene, from their names and folders alone; no file is opened.

    - `files`: the paths of a folder listing.

    A day is a date (2026-05-02, 20260502) or "day 3"; a scene is "scene 12", "sc12" or "scn 12A". The file's own
    name is read first, then its folders, nearest first. Returns {"dailies": [{"day", "scene", "name", "files"}],
    "skipped": paths that are not video by their extension}, in order of day and scene, files in natural order.
    What cannot be told is left empty ("" day or scene), not guessed.

        >>> for group in dailies_plan(sorted(Path("rushes").rglob("*")))["dailies"]:
        ...     print(group["name"], len(group["files"]))"""
    groups: dict[tuple[str, str], list[str]] = {}
    skipped: list[str] = []
    for item in files:
        p = Path(item).expanduser()
        if p.name.startswith(".") or _probe.kind_of(p) != "video":
            skipped.append(p.as_posix())          # the same on every system (Windows CI, 0.1.5)
            continue
        parts = [*p.parts[:-1], p.stem]
        day, m = "", _found(parts, _DAY_DATE, _DAY_WORD)
        if m:
            day = "-".join(m.groups()) if len(m.groups()) == 3 else f"day {int(m[1])}"
        s = _found(parts, _SCENE)
        scene = s[1].upper().lstrip("0") or "0" if s else ""
        groups.setdefault((day, scene), []).append(str(p))
    out = []
    for day, scene in sorted(groups, key=lambda k: (not k[0], _natural(k[0]), not k[1], _natural(k[1]))):
        label = [f"day-{day.removeprefix('day ')}" if day else "day-unknown",
                 f"scene-{scene}" if scene else "scene-unknown"]
        out.append({"day": day, "scene": scene, "name": "_".join(["dailies", *label]),
                    "files": sorted(groups[day, scene], key=lambda f: _natural(Path(f).name))})
    return {"dailies": out, "skipped": skipped}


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
            raise ValueError(f"client note {i} has the fields {', '.join(NOTE)}: save the timeline again with niveuler")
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
    whether the clip's sound is on, whether it is a voice, the reason for a hold, and your own thumbnail (a path),
    camera and action."""

    kind = "konte"

    def __init__(self, rows: list[dict[str, Any]], fps: float):
        self.rows, self.fps = rows, fps

    def table(self) -> pd.DataFrame:
        """One row per cut."""
        return pd.DataFrame(self.rows, columns=KONTE)

    def annotate(self, *, thumbnails: Mapping[int, str | os.PathLike[str]] | None = None,
                 camera: Mapping[int, str] | None = None, action: Mapping[int, str] | None = None,
                 sheet: str | os.PathLike[str] | None = None) -> Konte:
        """Write on the cuts: a thumbnail's path, the camera, the action. Each is given by cut number (1 is the
        first). No picture is opened or made. Returns this konte.

        - `sheet`: a konte CSV you edited; its thumbnail, camera and action are taken up, cut by cut in order.
          What you give by number overrides it.

            >>> tl.konte().annotate(camera={1: "pan left"}, action={1: "she turns"}).save("konte.csv")"""
        if sheet is not None:
            read = _read_csv(Path(sheet).expanduser())
            head = [c.strip().lower() for c in read[0]] if read else []
            if len(read) - 1 != len(self.rows):
                raise ValueError(f"the sheet has {max(0, len(read) - 1)} cuts and this konte {len(self.rows)}: use the sheet saved from this cut")
            cells = [dict(zip(head, r)) for r in read[1:]]
            for name in NOTES:
                for i, r in enumerate(cells, 1):
                    if r.get(name, "").strip():
                        self._write(name, i, r[name])
        for name, said in (("thumbnail", thumbnails), ("camera", camera), ("action", action)):
            for n, value in (said or {}).items():
                self._write(name, n, os.fspath(value))
        return self

    def _write(self, name: str, n: int, value: str) -> None:
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= len(self.rows):
            raise ValueError(f"there is no cut {n}: cuts are 1 to {len(self.rows)}")
        if not isinstance(value, str) or len(value) > NOTES[name]:
            raise ValueError(f"cut {n}: {name} is text of at most {NOTES[name]} characters")
        words = value.strip() if name == "thumbnail" else " ".join(value.split())
        self.rows[n - 1][name] = words or None

    def save(self, path: str | os.PathLike[str], *, overwrite: bool = False) -> Path:
        """Write the sheet as CSV. Never inside a folder of originals; another file only with overwrite=True."""
        out = check_write(path, overwrite=overwrite)
        _write_csv(out, KONTE, [[("yes" if r[c] else "no") if c in FLAGS else "" if r[c] is None else r[c] for c in KONTE]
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
                     "freeze": getattr(s, "freeze", False), "thumbnail": None, "camera": None, "action": None})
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
    optional; speed, reverse and freeze too; thumbnail, camera and action are not read into the cut (see
    `Konte.annotate`); rows are cuts in order. Every value is checked as Timeline.load checks it, and every file must exist
    (a relative path is from the sheet's folder). It holds the shots only: no titles, song or dissolves."""
    from .timeline import FPS_RANGE, MAX_SHOTS, Timeline, _num
    p = Path(csv_path).expanduser()
    sheet = _read_csv(p)
    head = [c.strip().lower() for c in sheet[0]] if sheet else []
    if "file" not in head or not {"seconds", "koma"} & set(head):
        raise ValueError(f"{p.name}: a konte has the columns file and seconds (or koma): add the header row file,seconds")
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


def dailies(files: Iterable[str | os.PathLike[str]], folder: str | os.PathLike[str], *,
            size: tuple[int, int] = (1280, 720), overwrite: bool = False) -> Any:
    """Dailies (0.1.5): one quick film per shooting day and scene, grouped by `dailies_plan` from the clips' names
    and folders, each clip whole and in order, rendered as a draft into `folder` as "dailies_day-<day>_scene-<scene>.mp4". One plan;
    nothing is rendered until it is applied."""
    from pathlib import Path

    from .plan import Plan
    from .timeline import Timeline
    d = dailies_plan(files)
    if not d["dailies"]:
        raise ValueError("no clips to make dailies from: give the paths of video files")
    folder = Path(folder).expanduser()
    steps: list[Any] = []
    notes: list[str] = [f"left out, not video: {len(d['skipped'])} files"] if d["skipped"] else []
    refusals: list[Any] = []
    for g in d["dailies"]:
        tl = Timeline(size=size)
        for f in g["files"]:
            tl.add(f)
        p = tl.plan(folder / f"{g['name']}.mp4", overwrite=overwrite, draft=True)
        steps += p.steps
        refusals += p.refusals
    return Plan(f"dailies: {len(d['dailies'])} films into {folder.name}", overwrite=overwrite, steps=steps,
                notes=notes, refusals=refusals)

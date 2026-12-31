# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The archive (0.1.5, #19): say what was done to an old file, and show a photograph as a museum shows it, with its
label beside it and nothing written over it.

    >>> nl.archive.label("The Gateway, from the harbour", "print.jpg", date="about 1930",
    ...                  source="family album", credit="scanned by me").save("label.png")
    >>> record = nl.archive.restoration("song_78rpm.wav", "song_clean.wav", "hiss reduced at 40%")
    >>> m = tl.manifest("film.mp4"); m.add_restoration(record)
"""
from __future__ import annotations

import os
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import pandas as pd
from PIL import Image, ImageOps

from . import _color, _decode, _probe, text
from .catalog import sha256
from .result import Result

FIELD = 200        # characters in one field of a label or one line of a record


def _words(name: str, value: object) -> str:
    if not isinstance(value, str) or len(value) > FIELD:
        raise ValueError(f"{name} is text of at most {FIELD} characters")
    return " ".join(value.split())


class Restoration(Result):
    """What was done to an old file: the original and the restored file, each by name and content fingerprint,
    and the steps between them in your words."""

    kind = "restoration"

    def __init__(self, original: dict[str, Any], restored: dict[str, Any], done: list[str]):
        self.original, self.restored, self.done = original, restored, done

    def _fields(self) -> dict[str, Any]:
        return {"original": dict(self.original), "restored": dict(self.restored), "done": list(self.done)}

    def __str__(self) -> str:
        return "\n".join([f"{Path(self.restored['path']).name} restored from {Path(self.original['path']).name}:",
                          *(f"  {d}" for d in self.done)])


def by_year(photos: Iterable[str | os.PathLike[str]],
            captions: Mapping[str, str] | None = None) -> pd.DataFrame:
    """Photographs in the order of their years, for material with no camera date.

    - `captions`: your captions, by file name or full path. The first year in a caption (1800 to 2099) dates the
      picture, ahead of the file's own date, since a scan is dated when it was scanned.
    - Without a year in the caption, the camera date is used, if there is one.

    Returns path, year and dated_by ("caption", "camera" or empty), oldest first; undated pictures come last, in the
    order given. Nothing in any file is changed."""
    said = captions or {}
    rows: list[dict[str, Any]] = []
    for item in photos:
        p = Path(item).expanduser()
        if not p.is_file():
            raise FileNotFoundError(f"{p}: no such photograph")
        year, how = None, ""
        found = re.search(r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)", said.get(str(item)) or said.get(p.name) or "")
        if found:
            year, how = int(found[1]), "caption"
        else:
            try:
                taken = str(_probe.photo_fields(p).get("taken_at") or "")
            except Exception:  # a file that cannot be read is undated, not a reason to stop
                taken = ""
            if taken[:4].isdigit():
                year, how = int(taken[:4]), "camera"
        rows.append({"path": str(p), "year": year, "dated_by": how})
    rows.sort(key=lambda r: (r["year"] is None, r["year"] or 0))
    return pd.DataFrame(rows, columns=["path", "year", "dated_by"]).astype({"year": "Int64"})


def table(photos: Iterable[str | os.PathLike[str]], *, order: str = "year",
          captions: Mapping[str, str] | None = None) -> pd.DataFrame:
    """The photographs of an exhibit as a table, a row for each museum label: path, title, year and dated_by.

    - `order`: "year" (as `by_year` dates them, oldest first, undated last), "name" (by file name, numbers read as
      numbers, so 2 comes before 10) or "added" (the order you gave them).
    - `captions`: your captions, by file name or full path. A caption is the picture's title; without one the file's
      name is.

        >>> for row in nl.archive.table(photos, order="name", captions=said).itertuples():
        ...     nl.archive.label(row.title, row.path).save(f"label-{row.Index:02d}.png")"""
    if order not in ("year", "name", "added"):
        raise ValueError(f'order is "year", "name" or "added", not {order!r}')
    said = captions or {}
    given = list(photos)
    dated = by_year(given, captions)
    year = {str(r.path): (r.year, r.dated_by) for r in dated.itertuples()}
    paths = [str(Path(p).expanduser()) for p in given]
    if order == "year":
        paths = [str(p) for p in dated.path]
    elif order == "name":
        paths.sort(key=lambda p: [int(t) if t.isdecimal() else t.casefold()
                                  for t in re.split(r"(\d+)", Path(p).name)])
    words = {str(Path(p).expanduser()): said.get(str(p)) or said.get(Path(p).name) or "" for p in given}
    rows = [{"path": p, "title": " ".join(words[p].split())[:FIELD] or Path(p).stem, "year": year[p][0],
             "dated_by": year[p][1]} for p in paths]
    return pd.DataFrame(rows, columns=["path", "title", "year", "dated_by"]).astype({"year": "Int64"})


def restoration(original: str | os.PathLike[str], restored: str | os.PathLike[str], *done: object) -> Restoration:
    """Record a restoration: which file it came from, which file came out, and what was done.

    Each step is text ("speed corrected from 76 to 78 rpm") or the result of a niveuler step, such as what
    `nl.audio.clean` returned, whose first line is kept. niveuler records what you tell it: it cannot compare two
    files and find out what changed. Keep the original; the record is how someone gets back to it."""
    if not done:
        raise ValueError("say what was done: a restoration record with no steps records nothing")
    if len(done) > 50:
        raise ValueError("at most 50 steps")
    steps = [_words("each step", d if isinstance(d, str) else str(d).split("\n")[0][:FIELD]) for d in done]
    files = []
    for name in (original, restored):
        p = Path(name).expanduser()
        if not p.is_file():
            raise FileNotFoundError(f"{p}: no such file")
        files.append({"id": sha256(p), "path": str(p.resolve())})
    if files[0]["id"] == files[1]["id"]:
        raise ValueError("the restored file is the original, byte for byte: nothing was done to it")
    return Restoration(files[0], files[1], steps)


def label(title: str, photo: str | os.PathLike[str] | None = None, *, date: str = "", place: str = "", source: str = "", credit: str = "",
          frame: tuple[int, int] = (1920, 1080), like: Any = None, ground: str = "#f2efe8", ink: str = "#1c1b19",
          language: str | None = None, font: Any = None) -> Image.Image:
    """A museum label as a picture: the photograph (if given) on a plain ground, whole and as it is, and under it
    the title, the date and place, then the source and the credit. Nothing is written over the photograph, nothing
    is graded, and it is never enlarged.

    Returns an RGB image: `.save()` it, then add the file to a cut as a still. `like=` takes a film's shape."""
    head = _words("title", title)
    if not head:
        raise ValueError("a label needs a title")
    when = ", ".join(x for x in (_words("date", date), _words("place", place)) if x)
    lines = [(head, 0.045), (when, 0.028), (_words("source", source), 0.024), (_words("credit", credit), 0.024)]
    if like is not None:
        from .effects import shape_of
        frame = shape_of(like, long_side=4096)
    W, H = frame
    if W < 160 or H < 160 or W * H > 8192 * 8192:
        raise ValueError(f"a {W}x{H} frame cannot hold a label")
    margin, gap = int(min(W, H) * 0.06), int(min(W, H) * 0.012)
    sizes = [max(10, int(min(W, H) * share)) for words, share in lines if words]
    blocks = [text.render(words, size=size, color=ink, width=W - 2 * margin, align="left", language=language, font=font)
              for words, size in zip([w for w, _ in lines if w], sizes)]
    under = sum(b.height for b in blocks) + gap * (len(blocks) - 1)
    room = H - 2 * margin - under - (margin // 2 if photo is not None else 0)
    if room < (H // 4 if photo is not None else 0):
        raise ValueError(f"the label's text does not fit a {W}x{H} frame: give shorter lines")
    out = Image.new("RGB", (W, H), ground)
    y = margin + (room if photo is not None else room // 2)
    if photo is not None:
        path = Path(photo).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"{path}: no such photograph")
        with Image.open(_decode.as_png(str(path))) as f:
            picture = _color.to_srgb(ImageOps.exif_transpose(f)).convert("RGBA")
        picture.thumbnail((W - 2 * margin, room), Image.Resampling.LANCZOS)     # only ever smaller
        out.paste(picture, ((W - picture.width) // 2, margin + (room - picture.height) // 2), picture)
        y += margin // 2
    for b, size in zip(blocks, sizes):
        out.paste(b, (margin - int(size * 0.25), y), b)        # less render's own padding: one left edge
        y += b.height + gap
    return out

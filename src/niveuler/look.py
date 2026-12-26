# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Contact sheets: see any slice of the media table, with every thumbnail numbered and labelled.

    >>> sheet = look(lib[lib.kind == "photo"].head(24))
    >>> sheet                          # in a notebook: the picture itself
    >>> print(sheet)                   # #1 a1b2c3 trip/fort.jpg ... (what each number is)
    >>> sheet.save("~/Desktop/fort.png")   # planned and checked first (D13)

The numbers and short ids printed on each thumbnail are the shared names a person and an
AI agent use for the same file: "#7 is soft" and "id a1b2c3" both point at one row (D14).
"""
from __future__ import annotations

import io
import math
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageFont

from . import _color, _ff
from . import picture
from ._progress import progress
from .plan import Plan, Step
from .result import Result

BG, INK, QUIET, TILE = (18, 18, 18), (236, 236, 236), (150, 150, 150), (44, 44, 44)


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1 has one fixed-size default font
        return ImageFont.load_default()


def _video_frame(path: Path, dur_s, side: int) -> Image.Image:
    at = max(0.0, (dur_s or 0) / 3)  # a third of the way in: past fades, usually representative
    out = _ff.run(["ffmpeg", "-loglevel", "error", "-ss", f"{at:.2f}", "-i", str(path), "-frames:v", "1",
                          "-vf", f"scale={side}:{side}:force_original_aspect_ratio=decrease:{_color.to709()}",
                          "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
    if out.returncode != 0 or not out.stdout:
        raise RuntimeError("could not read a frame")
    return Image.open(io.BytesIO(out.stdout)).convert("RGB")


def _thumb(path: Path, kind: str, dur_s, side: int) -> tuple[Image.Image, str]:
    """A thumbnail fitted inside side x side, and a note ("" or why it is a placeholder)."""
    try:
        if kind == "photo":
            a = picture.load(path, max_side=side)
            return Image.fromarray((a * 255 + 0.5).astype("uint8")), ""
        if kind == "video":
            return _video_frame(path, dur_s, side), ""
    except Exception as e:
        return _placeholder(side, "unreadable"), f"{type(e).__name__}"
    return _placeholder(side, kind), ""


def _placeholder(side: int, word: str) -> Image.Image:
    im = Image.new("RGB", (side, side * 2 // 3), TILE)
    d = ImageDraw.Draw(im)
    f = _font(max(12, side // 10))
    w = d.textlength(word, font=f)
    d.text(((side - w) / 2, side // 3 - side // 12), word, fill=QUIET, font=f)
    return im


class ContactSheet(Result):
    """A grid of thumbnails for some rows of a media table. `items` says which number is which file."""

    kind = "contact_sheet"

    def __init__(self, image: Image.Image, items: pd.DataFrame, truncated: int, cols: int):
        self.image, self.items, self.truncated, self.cols = image, items, truncated, cols
        self.saved_to: str | None = None

    def _fields(self) -> dict:
        return {"items": self.items, "cols": self.cols, "truncated": self.truncated,
                "width": self.image.width, "height": self.image.height, "saved_to": self.saved_to}

    def __str__(self) -> str:
        more = f" ({self.truncated} more not shown)" if self.truncated else ""
        lines = [f"contact sheet: {len(self.items)} items in {self.cols} columns{more}"]
        for r in self.items.itertuples():
            note = f"  [{r.note}]" if r.note else ""
            lines.append(f"  #{r.n:<3} {r.short_id}  {r.path}{note}")
        return "\n".join(lines)

    def to_png_bytes(self) -> bytes:
        buf = io.BytesIO()
        self.image.save(buf, "PNG", optimize=True)
        return buf.getvalue()

    def _repr_png_(self):  # Jupyter shows the sheet itself
        return self.to_png_bytes()

    def plan_save(self, path, *, overwrite: bool = False) -> Plan:
        """A plan to write the sheet as PNG. Nothing is written until `.apply()`."""
        out = Path(path).expanduser().resolve()
        data = self.to_png_bytes()

        def run():
            out.write_bytes(data)
            self.saved_to = str(out)

        return Plan(f"save a contact sheet of {len(self.items)} items", overwrite=overwrite,
                    steps=[Step(f"write {self.image.width}x{self.image.height} PNG", [str(out)],
                                est_bytes=len(data), est_seconds=0.1, run=run)])

    def save(self, path, *, overwrite: bool = False) -> Path:
        """Plan and apply in one call. Raises PlanRefused (writing nothing) if the plan is refused."""
        self.plan_save(path, overwrite=overwrite).apply()
        assert self.saved_to is not None
        return Path(self.saved_to)


def look(rows: pd.DataFrame, *, size: int = 220, cols: int | None = None, limit: int = 60,
         root=None) -> ContactSheet:
    """Show rows of a media table as a numbered contact sheet.

    rows:  a media table or any slice of it (filtering keeps the folder root in `attrs`).
    size:  thumbnail box in pixels.  cols: columns (default: a roughly 16:10 grid).
    limit: at most this many items; the rest are counted in `truncated`.
    root:  the scanned folder, if `rows` lost it (pass `lib.attrs["root"]`).
    """
    root = Path(root or rows.attrs.get("root") or ".")
    shown = rows.head(limit)
    n = len(shown)
    cols = cols or max(1, min(n, math.ceil(math.sqrt(n * 1.6)))) if n else 1
    nrows = max(1, math.ceil(n / cols))
    pad, label_h = 10, 36
    cell_w, cell_h = size + pad, size + label_h + pad
    sheet = Image.new("RGB", (cols * cell_w + pad, nrows * cell_h + pad), BG)
    d = ImageDraw.Draw(sheet)
    f_big, f_small = _font(14), _font(11)
    items = []
    for i, (_, r) in enumerate(progress(shown.iterrows(), total=n, desc="look")):
        x0, y0 = pad + (i % cols) * cell_w, pad + (i // cols) * cell_h
        thumb, note = _thumb(root / r["path"], r.get("kind", "other"), r.get("dur_s"), size)
        sheet.paste(thumb, (x0 + (size - thumb.width) // 2, y0 + (size - thumb.height) // 2))
        sid = str(r.get("id") or "")[:6]
        d.text((x0, y0 + size + 4), f"#{i + 1}  {sid}", fill=INK, font=f_big)
        name = Path(r["path"]).name
        while d.textlength(name, font=f_small) > size and len(name) > 4:
            name = name[:-2]
        if name != Path(r["path"]).name:
            name = name[:-1] + "…"
        d.text((x0, y0 + size + 21), name, fill=QUIET, font=f_small)
        items.append({"n": i + 1, "short_id": sid, "id": r.get("id"), "path": r["path"],
                      "kind": r.get("kind"), "note": note})
    df = pd.DataFrame(items, columns=["n", "short_id", "id", "path", "kind", "note"])
    return ContactSheet(sheet, df, max(0, len(rows) - n), cols)

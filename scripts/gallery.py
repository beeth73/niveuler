# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Render the docs gallery (docs/project/gallery/*.png and docs/project/gallery.md) from nl.example media only.

    python scripts/gallery.py

Everything here is generated on the machine, so the pictures are the same everywhere and hold nothing
personal. Re-run after a change to titles, contact sheets, scoring or the review, and commit the result.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import niveuler as nl
from niveuler import _decode, scoring, text

OUT = Path(__file__).resolve().parents[1] / "docs" / "project" / "gallery"


def save(img: Image.Image, name: str) -> str:
    OUT.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(OUT / name, optimize=True)
    return f"gallery/{name}"


def over_example(card: Image.Image) -> Image.Image:
    base = Image.fromarray((np.clip(_decode.image(nl.example("photo")), 0, 1) * 255).astype(np.uint8)).convert("RGBA")
    base = base.resize(card.size)
    return Image.alpha_composite(base, card)


def main() -> None:
    lines = ["# Gallery", "", "Made by `scripts/gallery.py` from niveuler's generated examples, so anyone can re-make them.", ""]

    folder = nl.example("folder")
    lib = nl.scan(folder)
    OUT.mkdir(parents=True, exist_ok=True)
    lib.nl.look(size=200).save(OUT / "contact_sheet.png", overwrite=True)
    lines += ["## A contact sheet", "", "```python", "lib = nl.scan(folder)", "lib.nl.look()", "```", "",
              "![contact sheet](gallery/contact_sheet.png)", ""]

    samples = [("Latin", "My Year", None), ("Devanagari", "माझं वर्ष", "mr"), ("Japanese", "私の一年", "ja"),
               ("Arabic", "سنتي", "ar")]
    tiles = []
    for _, words, lang in samples:
        if not text.CAN_SHAPE and lang in ("mr", "ar"):
            continue
        try:
            tiles.append(over_example(text.card(words, frame=(640, 360), language=lang)))
        except text.MissingFont:
            continue
    grid = Image.new("RGB", (640 * 2 + 10, 370 * ((len(tiles) + 1) // 2) - 10), "white")
    for i, t in enumerate(tiles):
        grid.paste(t.convert("RGB"), ((i % 2) * 650, (i // 2) * 370))
    lines += ["## Titles in any script", "", "```python", 'nl.title("clip.mp4", "माझं वर्ष")', "```", "",
              f"![titles]({save(grid, 'titles.png')})", ""]

    s = scoring.clip(nl.example("clip"))
    W, H, pad = 960, 300, 40
    chart = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(chart)
    t_max = max(float(s.t_s.max()), 0.5)
    def xy(t, v):
        return pad + (W - 2 * pad) * t / t_max, H - pad - (H - 2 * pad) * v
    d.rectangle([pad, pad, W - pad, H - pad], outline="#999999")
    colours = {"sharp": "#4c72b0", "exposure": "#dd8452", "steady": "#55a868", "score": "#222222"}
    for i, (col, c) in enumerate(colours.items()):
        d.line([xy(t, v) for t, v in zip(s.t_s, s[col])], fill=c, width=4 if col == "score" else 2)
        d.text((pad + 10 + i * 110, 12), col, fill=c)
    d.text((W - pad - 60, H - pad + 10), f"{t_max:.1f} s", fill="#555555")
    d.text((8, pad - 6), "1", fill="#555555"); d.text((8, H - pad - 6), "0", fill="#555555")
    chart.save(OUT / "scores.png", optimize=True)
    lines += ["## How usable each moment is", "", "```python", 'nl.scoring.clip("clip.mp4")', "```", "",
              "![scores](gallery/scores.png)", "",
              "The example clip is a drawn landscape with a slow pan; real footage moves all four lines more.", ""]

    review = nl.critique.review(nl.example("clip"))
    lines += ["## A review", "", "```python", 'print(nl.critique.review("clip.mp4"))', "```", "", "```text",
              str(review).replace(str(nl.example("clip").parent) + "/", ""), "```", ""]

    (OUT.parent / "gallery.md").write_text("\n".join(lines), encoding="utf-8")
    print("wrote", OUT.parent / "gallery.md")


if __name__ == "__main__":
    main()

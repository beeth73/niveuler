# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Measure stills, and check that a graded copy still looks like its original.

    >>> m = measure("fort.jpg")                       # sharpness, exposure, saturation, crush, clip
    >>> report = drift("fort.jpg", "fort_graded.png") # what the grade changed, and whether it went too far

Why drift exists: in the year-end film, a finishing pass added 20 to 37 % saturation and crushed
3 to 7 % of the shadows, and nobody noticed until the film was watched. Measured against the
corrected original, a natural grade stayed within a few percent. `drift` makes that check routine.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageOps

from . import _decode
from .result import Result

MEASURE_SIDE = 1024  # measurements are made at this long side, so they compare across resolutions


def load(src, max_side: int | None = MEASURE_SIDE) -> np.ndarray:
    """An image as float32 RGB in 0..1, turned upright by its EXIF tag, longest side at most max_side.

    src: a path, a PIL image, or an array (uint8 0..255, uint16 0..65535 or float 0..1).
    """
    if isinstance(src, np.ndarray):
        a = src
        if a.dtype == np.uint8:
            a = a.astype(np.float32) / 255.0
        elif a.dtype == np.uint16:
            a = a.astype(np.float32) / 65535.0
        a = np.clip(a.astype(np.float32), 0, 1)
        if a.ndim == 2:
            a = np.repeat(a[..., None], 3, axis=2)
        im = None
    else:
        if isinstance(src, Image.Image):
            im = ImageOps.exif_transpose(src)
            if im.mode in ("I;16", "I;16B", "I;16L", "I"):
                a = np.repeat((np.asarray(im, dtype=np.float32) / 65535.0)[..., None], 3, axis=2)
            else:
                a = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
        else:
            a = _decode.image(src)  # any still: Pillow, LibRaw for camera RAW, or FFmpeg (D24)
    if max_side and max(a.shape[:2]) > max_side:
        k = max_side / max(a.shape[:2])
        size = (max(1, round(a.shape[1] * k)), max(1, round(a.shape[0] * k)))
        a = np.asarray(Image.fromarray((a * 255 + 0.5).astype(np.uint8)).resize(size, Image.Resampling.LANCZOS),
                       dtype=np.float32) / 255.0
    return a


def luma(a: np.ndarray) -> np.ndarray:
    """Rec. 709 luma of gamma-encoded RGB."""
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722


def measure(src) -> dict:
    """Numbers that describe how a still looks. All are resolution-independent.

    sharpness   variance of the Laplacian of luma at MEASURE_SIDE (higher is sharper; compare within a set)
    luma_median median brightness, 0..1
    saturation  mean chroma (max - min of RGB), 0..1
    crushed     share of pixels with luma below 0.02 (lost shadow detail)
    clipped     share of pixels with luma above 0.98 (lost highlight detail)
    cast        mean (R - G, B - G) over the midtones; near 0 for neutral light
    """
    a = load(src)
    y = luma(a)
    p = np.pad(y, 1, mode="edge")
    lap = p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:] - 4 * y
    chroma = a.max(axis=2) - a.min(axis=2)
    mid = (y > 0.15) & (y < 0.85)
    if mid.sum() > 100:
        m = a[mid].mean(axis=0)
        cast = (float(m[0] - m[1]), float(m[2] - m[1]))
    else:
        cast = (0.0, 0.0)
    return {
        "sharpness": float(lap.var() * 1000),
        "luma_median": float(np.median(y)),
        "saturation": float(chroma.mean()),
        "crushed": float((y < 0.02).mean()),
        "clipped": float((y > 0.98).mean()),
        "cast": cast,
    }


@dataclass(frozen=True)
class Limits:
    """How far a grade may move a still before it reads as edited. Defaults come from the year-end film:
    the look the user accepted stayed within +4 to 10 % saturation; the one they rejected added 20 to 37 %."""
    saturation_rel: float = 0.15   # relative change in mean chroma
    crushed_add: float = 0.02      # added share of crushed shadows (2 percentage points)
    clipped_add: float = 0.01      # added share of clipped highlights
    luma_shift: float = 0.12       # change in median brightness
    cast_shift: float = 0.04       # change in colour cast, either axis


@dataclass(repr=False)
class Drift(Result):
    """What a grade changed (`changes`) and which limits it broke (`problems`, plain sentences)."""
    original: dict
    graded: dict
    changes: dict = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    kind = "drift"

    def _fields(self) -> dict:
        return {"ok": self.ok, "problems": self.problems, "changes": self.changes,
                "original": self.original, "graded": self.graded}

    @property
    def ok(self) -> bool:
        return not self.problems

    def __str__(self) -> str:
        c = self.changes
        head = (f"saturation {c['saturation_rel']:+.0%}, shadows crushed {c['crushed_add']:+.1%}, "
                f"highlights clipped {c['clipped_add']:+.1%}, brightness {c['luma_shift']:+.2f}")
        return ("looks natural: " if self.ok else "went too far: ") + head + \
            ("" if self.ok else " | " + "; ".join(self.problems))


def drift(original, graded, limits: Limits = Limits()) -> Drift:
    """Compare a graded still with its original and say what changed and what went too far.

    Both are measured at the same size, so an upscaled or recompressed copy compares fairly.
    Crops change the content and therefore the numbers; compare the same framing.
    """
    o, g = measure(original), measure(graded)
    ch = {
        "saturation_rel": (g["saturation"] - o["saturation"]) / max(o["saturation"], 1e-3),
        "crushed_add": g["crushed"] - o["crushed"],
        "clipped_add": g["clipped"] - o["clipped"],
        "luma_shift": g["luma_median"] - o["luma_median"],
        "cast_shift": max(abs(g["cast"][0] - o["cast"][0]), abs(g["cast"][1] - o["cast"][1])),
        "sharpness_rel": (g["sharpness"] - o["sharpness"]) / max(o["sharpness"], 1e-6),
    }
    probs = []
    if abs(ch["saturation_rel"]) > limits.saturation_rel:
        probs.append(f"saturation {'up' if ch['saturation_rel'] > 0 else 'down'} {abs(ch['saturation_rel']):.0%} "
                     f"(limit {limits.saturation_rel:.0%})")
    if ch["crushed_add"] > limits.crushed_add:
        probs.append(f"{ch['crushed_add']:.1%} more of the picture is crushed black (limit {limits.crushed_add:.0%})")
    if ch["clipped_add"] > limits.clipped_add:
        probs.append(f"{ch['clipped_add']:.1%} more is clipped white (limit {limits.clipped_add:.0%})")
    if abs(ch["luma_shift"]) > limits.luma_shift:
        probs.append(f"brightness moved {ch['luma_shift']:+.2f} (limit {limits.luma_shift:.2f})")
    if ch["cast_shift"] > limits.cast_shift:
        probs.append(f"colour cast moved {ch['cast_shift']:.3f} (limit {limits.cast_shift:.2f})")
    return Drift(o, g, ch, probs)


def measure_all(lib, *, columns=("sharpness", "luma_median", "saturation", "crushed", "clipped")):
    """Add picture measurements to the photo rows of a media table. Returns a new table.

    Rows that cannot be read keep NaN and get an `error` if they had none.
    """
    import pandas as pd

    from .catalog import absolute

    out = lib.copy()
    for c in columns:
        out[c] = np.nan
    from ._progress import progress

    photos = out[out.kind == "photo"]
    for i, row in progress(photos.iterrows(), total=len(photos), desc="measure", unit="photo"):
        try:
            m = measure(absolute(out, row))
        except Exception as e:
            if pd.isna(out.at[i, "error"]):
                out.at[i, "error"] = f"{type(e).__name__}: {e}"[:300]
            continue
        for c in columns:
            out.at[i, c] = m[c]
    return out

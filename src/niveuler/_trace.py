# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""A photograph traced into pen strokes and a skyline, with numpy and Pillow alone (0.1.4).

For `scene.drawing`: Blender draws what is traced here. Three readings of a picture:

- `strokes(path)`: its edges as polylines, longest first. Edges are where brightness changes most (a Sobel
  gradient on a softened copy), thinned to one pixel, followed pixel to pixel into chains, and simplified
  (Ramer-Douglas-Peucker) so a stroke is a few points, not hundreds.
- `one_line(strokes)`: the strokes joined into one continuous line, each next stroke the nearest by its closer
  end, so the pen never lifts, as in a continuous-line drawing.
- `skyline(path)`: the outline of what stands against the sky: the sky is the bright, smooth region that reaches
  the top edge, and for each column the skyline is where it stops. Made for buildings in daylight; a picture
  with no sky at its top gives none, and says so.

Points are in shares of the picture (x from the left, y from the top), so they fit any frame.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter

from . import _decode


def _rgb(path, long_side: int) -> np.ndarray:
    from PIL import ImageOps
    with Image.open(_decode.as_png(path)) as f:
        im = ImageOps.exif_transpose(f).convert("RGB")
    k = long_side / max(im.size)
    if k < 1:
        im = im.resize((max(8, round(im.width * k)), max(8, round(im.height * k))), Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def _gray(path, long_side: int) -> np.ndarray:
    return _rgb(path, long_side) @ np.array([0.299, 0.587, 0.114], np.float32)


def _blur(a: np.ndarray, r: float) -> np.ndarray:
    lo, hi = float(a.min()), float(a.max())
    u8 = Image.fromarray(((a - lo) / max(1e-6, hi - lo) * 255).astype(np.uint8))
    return np.asarray(u8.filter(ImageFilter.GaussianBlur(r)), np.float32) / 255 * (hi - lo) + lo


def _even(g: np.ndarray) -> np.ndarray:
    """Local contrast evened out, so the carving in a faded print shows as clearly as in a crisp photograph."""
    r = max(g.shape) / 24
    m = _blur(g, r)
    s = np.sqrt(np.maximum(_blur((g - m) ** 2, r), 0)) + 0.04
    return np.clip((g - m) / s * 0.18 + 0.5, 0, 1)


def _gradient(g: np.ndarray) -> np.ndarray:
    p = np.pad(g, 1, mode="edge")
    gx = (p[1:-1, 2:] - p[1:-1, :-2]) * 2 + (p[:-2, 2:] - p[:-2, :-2]) + (p[2:, 2:] - p[2:, :-2])
    gy = (p[2:, 1:-1] - p[:-2, 1:-1]) * 2 + (p[2:, :-2] - p[:-2, :-2]) + (p[2:, 2:] - p[:-2, 2:])
    return np.hypot(gx, gy)


def _thin(m: np.ndarray) -> np.ndarray:
    """Zhang-Suen thinning: a band of edge pixels becomes a line one pixel wide, its shape kept."""
    m = np.pad(m.astype(bool), 1)
    while True:
        changed = False
        for step in (0, 1):
            P = [np.roll(np.roll(m, -dy, 0), -dx, 1) for dy, dx in
                 ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))]
            n = sum(p.astype(np.uint8) for p in P)
            a = sum(((~P[i]) & P[(i + 1) % 8]).astype(np.uint8) for i in range(8))
            if step == 0:
                c = ~(P[0] & P[2] & P[4]) & ~(P[2] & P[4] & P[6])
            else:
                c = ~(P[0] & P[2] & P[6]) & ~(P[0] & P[4] & P[6])
            gone = m & (n >= 2) & (n <= 6) & (a == 1) & c
            if gone.any():
                m &= ~gone
                changed = True
        if not changed:
            return m[1:-1, 1:-1]


NEIGH = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


def _chains(m: np.ndarray) -> list[np.ndarray]:
    """One-pixel lines followed into chains of (row, col), starting at their ends, then any closed loops."""
    on = {(int(r), int(c)) for r, c in zip(*np.nonzero(m))}
    def around(p):
        return [(p[0] + dy, p[1] + dx) for dy, dx in NEIGH if (p[0] + dy, p[1] + dx) in on]
    seen: set = set()
    out = []
    ends = [p for p in on if len(around(p)) == 1]
    for start in ends + sorted(on):
        if start in seen:
            continue
        chain, p = [start], start
        seen.add(start)
        while True:
            nxt = [q for q in around(p) if q not in seen]
            if not nxt:
                break
            p = nxt[0]
            seen.add(p)
            chain.append(p)
        if len(chain) > 1:
            out.append(np.array(chain, dtype=np.float32))
    return out


def _simplify(pts: np.ndarray, eps: float) -> np.ndarray:
    """Ramer-Douglas-Peucker: the fewest points that stay within eps pixels of the chain."""
    if len(pts) < 3:
        return pts
    keep = np.zeros(len(pts), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        seg = pts[b] - pts[a]
        rel = pts[a + 1:b] - pts[a]
        n = np.hypot(*seg)
        d = np.abs(seg[0] * rel[:, 1] - seg[1] * rel[:, 0]) / n if n > 0 else np.hypot(rel[:, 0], rel[:, 1])
        i = int(np.argmax(d))
        if d[i] > eps:
            keep[a + 1 + i] = True
            stack += [(a, a + 1 + i), (a + 1 + i, b)]
    return pts[keep]


def _length(p: np.ndarray) -> float:
    return float(np.hypot(*np.diff(p, axis=0).T).sum()) if len(p) > 1 else 0.0


def strokes(path, *, detail: float = 0.5, most: int = 400, long_side: int = 720) -> list[list[list[float]]]:
    """The picture's edges as strokes, longest first: each a list of [x, y] in shares of the picture.
    `detail` from 0 (only the strongest outlines) to 1 (fine texture too); `most` caps the strokes kept."""
    g = _gray(path, long_side)
    mag = _gradient(_blur(_even(g), 1.4))
    keep_share = 0.04 + 0.12 * float(np.clip(detail, 0, 1))         # the strongest 4% to 16% of pixels
    level = float(np.quantile(mag, 1 - keep_share))
    if level <= 0.02:                        # a flat (or nearly flat) picture has no outlines to draw
        return []
    edge = mag > level
    h, w = g.shape
    shortest = max(6.0, 0.025 * max(h, w) * (1.2 - detail))
    lines = [_simplify(c, 1.1) for c in _chains(_thin(edge))]
    lines = [c for c in lines if _length(c) >= shortest]
    lines.sort(key=_length, reverse=True)
    return [[[round(float(c) / (w - 1), 5), round(float(r) / (h - 1), 5)] for r, c in s] for s in lines[:most]]


def one_line(strokes_: list, *, most: int = 90, join: float = 0.02, thin: float = 0.25) -> list[list[float]]:
    """The longest strokes joined into one line: from the longest, always on to the nearest unused stroke by its
    nearer end (reversed if need be), so the pen never lifts. Points are [x, y, width]: a join longer than
    `join` (a share of the picture) is straight and `thin` of the pen's width, so it reads as the pen passing over
    and not as an outline; `most` keeps the line to the strongest outlines, so it stays readable."""
    left = [np.array(s, dtype=np.float32) for s in strokes_[:most] if len(s) > 1]
    if not left:
        return []
    first = left.pop(0)
    line = [np.column_stack([first, np.ones(len(first))])]
    while left:                       # on to the nearest stroke by its nearer end, so the pen wanders as a hand does
        end = line[-1][-1, :2]
        d0 = np.array([np.hypot(*(s[0] - end)) for s in left])
        d1 = np.array([np.hypot(*(s[-1] - end)) for s in left])
        i0, i1 = int(np.argmin(d0)), int(np.argmin(d1))
        s = left.pop(i0) if d0[i0] <= d1[i1] else left.pop(i1)[::-1]
        if min(d0[i0], d1[i1]) > join:   # a long join is drawn thin, as a pen passing lightly over (Gene, Pompo)
            line.append(np.array([[*end, thin], [*s[0], thin]]))
        line.append(np.column_stack([s, np.ones(len(s))]))
    return [[round(float(x), 5), round(float(y), 5), float(w)] for x, y, w in np.concatenate(line)]


def skyline(path, *, long_side: int = 960) -> list[list[float]] | None:
    """The outline of what stands against the sky, left to right, as [x, y] shares; None when the picture has
    no sky along its top (the bright, smooth region touching the top edge covers under a fifth of it)."""
    rgb = _rgb(path, long_side)
    rgb = np.stack([_blur(rgb[..., i], 1.5) for i in range(3)], axis=-1)
    g = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
    h, w = g.shape
    band = rgb[: max(2, h // 30)].reshape(-1, 3)
    ref = np.median(band, axis=0)
    spread = float(np.median(np.abs(band - ref).sum(axis=1)))
    near = np.abs(rgb - ref).sum(axis=-1) < max(0.18, 3 * spread)                 # the sky's own colour
    pale = (g > float(ref @ np.array([0.299, 0.587, 0.114])) - 0.1) & (rgb.max(-1) - rgb.min(-1) < 0.12)
    cand = near | pale                                                           # or a pale cloud in it
    sky = np.zeros_like(cand)
    sky[0] = cand[0]
    for _ in range(h):                       # grow from the top edge through bright, smooth pixels
        grown = sky.copy()
        grown[1:] |= sky[:-1]
        grown[:, 1:] |= sky[:, :-1]
        grown[:, :-1] |= sky[:, 1:]
        grown &= cand
        if (grown == sky).all():
            break
        sky = grown
    if sky[0].mean() < 0.2 or sky.all() or g[sky].mean() <= g[~sky].mean():
        return None                          # no sky along the top, or what reaches the top is darker than below
    rows = np.where(sky.any(axis=0), h - np.argmax(sky[::-1], axis=0), 0).astype(np.float32)
    rows = np.asarray(Image.fromarray(rows[None, :]).filter(ImageFilter.MedianFilter(5)), dtype=np.float32)[0] \
        if w >= 5 else rows
    pts = np.stack([rows, np.arange(w, dtype=np.float32)], axis=1)
    pts = _simplify(pts, 0.5)                # within half a pixel of the traced edge, at twice a frame's width
    return [[round(float(c) / (w - 1), 5), round(min(1.0, float(r) / (h - 1)), 5)] for r, c in pts]

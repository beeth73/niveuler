# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was
# not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Landscapes drawn from numbers, for the example media (0.1.2): a sky with a sun, ridges that fade into the haze
with distance, and water that mirrors the sky. Seeded, so every machine draws the same pictures; no one's rights,
nothing downloaded. Gradients proved the pipeline and sold nothing (the first notebook's film strip, 0.1.2)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Palette:
    sky_top: tuple
    sky_low: tuple
    sun: tuple
    haze: tuple
    near: tuple


DUSK = Palette((18, 24, 64), (250, 150, 84), (255, 222, 160), (206, 120, 112), (16, 14, 30))
DAWN = Palette((44, 62, 112), (250, 180, 160), (255, 236, 200), (150, 150, 180), (20, 34, 52))
GOLDEN = Palette((46, 96, 170), (255, 190, 112), (255, 246, 218), (236, 172, 120), (14, 18, 22))


def _ridge(x: np.ndarray, rng: np.random.Generator, rough: float) -> np.ndarray:
    """A mountain line: a few octaves of seeded sines, rougher for nearer ridges."""
    y = np.zeros_like(x)
    for octave in range(5):
        f = (1.5 + rng.random()) * 2 ** octave
        y += np.sin(2 * np.pi * (f * x + rng.random())) * (rough ** octave) / (1 + octave * 0.3)
    return y / 2.2


def draw(w: int, h: int, palette: Palette, *, seed: int = 4, t: float = 0.0, sun_x: float = 0.68,
         sun_y: float = 0.44, layers: int = 4, horizon: float = 0.62, water: bool = False) -> np.ndarray:
    """One frame, w x h, as uint8 RGB. `t` (0 to 1) drifts the ridges with parallax and lifts the sun."""
    p = {k: np.array(v, np.float32) for k, v in vars(palette).items()}
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    v, u = yy / h, xx / w
    sky_h = horizon if water else 1.0
    s = np.clip(v / sky_h, 0, 1)[..., None] ** 0.8
    img = p["sky_top"] * (1 - s) + p["sky_low"] * s
    sx, sy = sun_x - 0.12 * t, sun_y - 0.20 * t                     # the sun climbs as the camera pans past it
    d = np.hypot((u - sx) * w / h, v - sy)
    glow = np.exp(-d / 0.16)[..., None]
    img = img * (1 - 0.55 * glow) + p["sun"] * 0.55 * glow
    img = np.where((d < 0.045)[..., None], p["sun"], img)
    base = horizon if water else 1.0
    x = np.arange(w, dtype=np.float32) / w
    for k in range(layers):
        near = (k + 1) / layers
        lr = np.random.default_rng(seed * 31 + k)
        ridge = _ridge(x + t * (0.25 + 0.9 * near ** 2), lr, 0.35 + 0.25 * near)   # a pan: near ridges slide past fastest
        top = base - (0.30 - 0.06 * k) * (water and 0.55 or 1.0) + ridge * (0.06 + 0.05 * near)
        if not water:
            top = top - 0.18 + 0.12 * k
        mask = (v >= top[None, :]) & (v < base if water else True)
        mix = near ** 0.6                                   # atmospheric perspective: far ridges melt into the haze
        colour = p["haze"] * (1 - mix) + p["near"] * mix
        shade = colour * (1 - 0.25 * np.clip((v - top[None, :]) * 4, 0, 1))[..., None]
        img = np.where(mask[..., None], shade, img)
    if water:
        below = v >= horizon
        src = np.clip((2 * horizon - v) * h, 0, h - 1).astype(int)
        ripple = (np.sin(v * 180 + u * 9 + t * 6) * 3).astype(int)
        cols = np.clip(xx.astype(int) + ripple, 0, w - 1)
        mirror = img[src, cols] * 0.72 + p["sky_top"] * 0.18
        img = np.where(below[..., None], mirror, img)
    return np.clip(img, 0, 255).astype(np.uint8)

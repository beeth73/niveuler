# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Colour grading: built-in looks, your own .cube LUTs, simple controls and letterboxing (0.1.3, D67).

    >>> g = nl.grade.Grade("warm film", strength=0.8, exposure=+0.3)
    >>> g.preview(nl.example("photo"))                      # before | after, in a notebook
    >>> tl.grade("teal and orange").letterbox("2.39")        # the whole cut, under its titles
    >>> tl.grade(lut="~/LUTs/my_look.cube", strength=0.6)    # your own creative LUT
    >>> tl.add("clip.mov", lut="~/LUTs/slog3_to_709.cube")   # a camera LUT for one shot (log to Rec.709)
    >>> g.save_plan("~/Desktop/warm.cube").apply()          # the same look as a .cube for Resolve or Premiere
    >>> print(nl.grade.describe())                         # every look, in words

Everything compiles to one 3D LUT: a .cube LUT read here (3D or 1D, any size up to 129), then the look, then the
controls, blended with the untouched picture by `strength`. The preview, the render and a saved .cube are the
same table, so what you see is what is rendered. Looks work on Rec.709 pictures, after niveuler has brought every
source to Rec.709; a camera's log footage needs its maker's LUT on the shot first.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from . import cache
from ._color import (
    CannotConvertColour as CannotConvertColour,  # public here: raised when planning HDR on FFmpeg before 8 (0.1.5)
)
from .config import new_temp
from .plan import Plan, Step
from .result import Result

SIZE = 33                     # the industry's usual 3D LUT size; a larger custom LUT keeps its own (up to 65)
MAX_CUBE_SIZE = 129
MAX_CUBE_BYTES = 64 * 1024 * 1024
_W = np.array([0.2126, 0.7152, 0.0722], np.float32)   # Rec.709 luma


class LutError(ValueError):
    """A .cube file that cannot be used, with the reason."""


# ------------------------------------------------------------------ building blocks (Rec.709, 0..1)

def _luma(x):
    return (x * _W).sum(-1, keepdims=True)


def _sat(x, s):
    y = _luma(x)
    return y + (x - y) * s


def _scurve(x, k):
    """Contrast without clipping: blend towards smoothstep (k > 0) or away from it (k < 0); 0 and 1 stay put."""
    return x + k * (x * x * (3 - 2 * x) - x)


def _lift(x, a):
    return a + x * (1 - a)


def _gain(x, w):
    return x * w


def _lin(x):
    return np.clip(x, 0, None) ** 2.4


def _enc(x):
    return np.clip(x, 0, None) ** (1 / 2.4)


def _rolloff(x):
    """Bring values above 0.8 smoothly back under 1, so pushed highlights roll off instead of clipping."""
    k = 0.8
    over = np.maximum(x - k, 0)
    return np.where(x > k, k + (1 - k) * (1 - np.exp(-over / (1 - k))), x)


def _warm(x, w, tint=0.0):
    """White balance in linear light: w > 0 warmer, w < 0 cooler; tint > 0 towards magenta, < 0 towards green."""
    lin = _lin(x) * np.array([1 + 0.12 * w + 0.03 * tint, 1 - 0.06 * tint, 1 - 0.12 * w + 0.03 * tint], np.float32)
    return _enc(lin)


def _split(x, shadows, highlights, amount=1.0):
    y = _luma(x)
    return x + amount * (np.array(shadows, np.float32) * (1 - y) ** 2 + np.array(highlights, np.float32) * y ** 2)


def _mono(x, weights=(0.2126, 0.7152, 0.0722)):
    y = (x * np.array(weights, np.float32)).sum(-1, keepdims=True) / sum(weights)
    return np.repeat(y, 3, axis=-1)


LOOKS = {
    "neutral": ("no change (letterbox, or a custom LUT, alone)", lambda x: x),
    "teal and orange": ("the blockbuster split: shadows teal, skin and highlights warm, a little contrast",
                        lambda x: _sat(_scurve(_split(x, (-0.05, 0.01, 0.05), (0.06, 0.015, -0.05)), 0.25), 1.08)),
    "warm film": ("print film warmth: warmer balance, a soft S-curve, blacks lifted a touch, highlights rolled off",
                  lambda x: _sat(_rolloff(_lift(_scurve(_warm(x, 0.45), 0.3), 0.025) * 1.04), 0.95)),
    "bleach bypass": ("silver kept in the print: half the colour, hard contrast", lambda x: _scurve(_sat(x, 0.45), 0.55)),
    "cool night": ("day for night: a stop and a half darker, blue, little colour, highlights kept",
                   lambda x: _scurve(_sat(_split(_enc(_lin(_warm(x, -0.9)) * 0.35), (0.0, 0.01, 0.06), (0, 0, 0.02)),
                                          0.55), 0.2)),
    "golden hour": ("late sun: warm balance, golden highlights",
                    lambda x: _sat(_split(_warm(x, 0.7), (0, 0, 0), (0.05, 0.03, -0.04)), 1.05)),
    "faded": ("a faded print: lifted blacks, softer whites, gentle colour",
              lambda x: _sat(_gain(_lift(_warm(x, 0.15), 0.08), 0.93), 0.8)),
    "matte": ("blacks lifted to a soft matte, colour kept", lambda x: _lift(_scurve(x, 0.15), 0.06)),
    "vivid": ("more colour and a little punch", lambda x: _sat(_scurve(x, 0.2), 1.25)),
    "black and white": ("plain black and white with a gentle curve", lambda x: _scurve(_mono(x), 0.15)),
    "noir": ("hard black and white, as through a red filter: dark skies, bright faces",
             lambda x: _scurve(_mono(x, (0.75, 0.25, 0.0)), 0.6)),
    "sepia": ("old print toning: black and white, warm brown",
              lambda x: _scurve(_mono(x), 0.1) * np.array([1.07, 0.97, 0.80], np.float32)),
}


def describe() -> str:
    """Every built-in look, in words."""
    return "\n".join(f"{k:<16} {why}" for k, (why, _) in LOOKS.items())


# ------------------------------------------------------------------ .cube files

@dataclass(frozen=True)
class Cube:
    """A LUT read from a .cube file: a 3D table (size, size, size, 3) indexed [b, g, r], or a 1D one (size, 3)."""

    table: np.ndarray
    dims: int
    domain_min: tuple
    domain_max: tuple
    title: str = ""

    @property
    def size(self) -> int:
        return int(self.table.shape[0])

    def __call__(self, x: np.ndarray) -> np.ndarray:
        lo, hi = np.array(self.domain_min, np.float32), np.array(self.domain_max, np.float32)
        u = np.clip((x - lo) / (hi - lo), 0, 1) * (self.size - 1)
        if self.dims == 1:
            out = np.empty_like(x)
            grid = np.arange(self.size, dtype=np.float32)
            for c in range(3):
                out[..., c] = np.interp(u[..., c], grid, self.table[:, c])
            return out
        return _trilinear(self.table, u)


def _trilinear(t: np.ndarray, u: np.ndarray) -> np.ndarray:
    """Look up (..., 3) points u (in table steps, r g b) in a [b, g, r] table by trilinear interpolation."""
    n = t.shape[0]
    i0 = np.clip(np.floor(u).astype(np.int64), 0, n - 2)
    f = (u - i0).astype(np.float32)
    r0, g0, b0 = i0[..., 0], i0[..., 1], i0[..., 2]
    fr, fg, fb = f[..., 0:1], f[..., 1:2], f[..., 2:3]
    out = np.zeros(u.shape, np.float32)
    for db, wb in ((0, 1 - fb), (1, fb)):
        for dg, wg in ((0, 1 - fg), (1, fg)):
            for dr, wr in ((0, 1 - fr), (1, fr)):
                out = out + t[b0 + db, g0 + dg, r0 + dr] * (wb * wg * wr)
    return out


def read_cube(path) -> Cube:
    """Read a .cube LUT (Adobe/Resolve format, 3D or 1D), checking it fully; raises LutError naming the problem."""
    p = Path(path).expanduser()
    if p.suffix.lower() != ".cube":
        raise LutError(f"{p.name}: niveuler reads LUTs in the .cube format, not {p.suffix or 'a file without an extension'}")
    if not p.is_file():
        raise LutError(f"no LUT file at {p}")
    if p.stat().st_size > MAX_CUBE_BYTES:
        raise LutError(f"{p.name} is larger than {MAX_CUBE_BYTES // 2**20} MB; no usable .cube is that big")
    size = dims = None
    lo: tuple[float, ...] = (0.0, 0.0, 0.0)
    hi: tuple[float, ...] = (1.0, 1.0, 1.0)
    title, rows = "", []
    for n, raw in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        key = line.split()[0].upper()
        try:
            if key == "TITLE":
                title = line[5:].strip().strip('"')[:200]
            elif key in ("LUT_3D_SIZE", "LUT_1D_SIZE"):
                if size is not None:
                    raise LutError(f"{p.name}: line {n} gives a second size")
                size, dims = int(line.split()[1]), 3 if key == "LUT_3D_SIZE" else 1
                limit = MAX_CUBE_SIZE if dims == 3 else 65536
                if not 2 <= size <= limit:
                    raise LutError(f"{p.name}: size {size} is outside 2 to {limit}")
            elif key == "DOMAIN_MIN":
                lo = tuple(float(v) for v in line.split()[1:4])
            elif key == "DOMAIN_MAX":
                hi = tuple(float(v) for v in line.split()[1:4])
            elif key in ("LUT_3D_INPUT_RANGE", "LUT_1D_INPUT_RANGE"):
                a, b = (float(v) for v in line.split()[1:3])
                lo, hi = (a, a, a), (b, b, b)
            elif key[0].isalpha():
                continue                                     # other keywords (e.g. Resolve's comments) are ignored
            else:
                v = [float(t) for t in line.split()]
                if len(v) != 3:
                    raise LutError(f"{p.name}: line {n} should hold three numbers")
                rows.append(v)
        except (ValueError, IndexError) as e:
            if isinstance(e, LutError):
                raise
            raise LutError(f"{p.name}: line {n} cannot be read ({raw.strip()[:60]!r})") from None
    if size is None or dims is None:
        raise LutError(f"{p.name} has no LUT_3D_SIZE or LUT_1D_SIZE line")
    want = size ** 3 if dims == 3 else size
    if len(rows) != want:
        raise LutError(f"{p.name}: a size-{size} {dims}D LUT holds {want} rows, this file {len(rows)}")
    if len(lo) != 3 or len(hi) != 3 or any(b <= a for a, b in zip(lo, hi)):
        raise LutError(f"{p.name}: DOMAIN_MIN must be below DOMAIN_MAX in every channel")
    t = np.array(rows, np.float32)
    if not np.isfinite(t).all():
        raise LutError(f"{p.name} holds values that are not numbers")
    if dims == 3:
        t = t.reshape(size, size, size, 3)                   # red changes fastest: [b, g, r]
    return Cube(t, dims, lo, hi, title)


def cube_text(table: np.ndarray, title: str = "niveuler") -> str:
    """A 3D table indexed [b, g, r] as .cube text."""
    n = table.shape[0]
    head = [f'TITLE "{title}"', f"LUT_3D_SIZE {n}", "DOMAIN_MIN 0.0 0.0 0.0", "DOMAIN_MAX 1.0 1.0 1.0"]
    rows = (f"{r:.6f} {g:.6f} {b:.6f}" for r, g, b in table.reshape(-1, 3))
    return "\n".join([*head, *rows]) + "\n"


def _identity(n: int) -> np.ndarray:
    g = np.linspace(0, 1, n, dtype=np.float32)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")
    return np.stack([r, gg, b], -1)                         # [b, g, r] -> (r, g, b)


# ------------------------------------------------------------------ a grade

@dataclass(frozen=True)
class Grade:
    """A whole grade: an optional .cube LUT, a built-in look, controls, and how much of it to use."""

    look: str | None = "neutral"
    lut: str | None = None                # a creative .cube LUT, run before the look
    strength: float = 1.0                 # 0 = the untouched picture, 1 = the full grade
    exposure: float = 0.0                 # stops, in linear light, highlights rolled off
    contrast: float = 0.0                 # -1 to 1, an S-curve that never clips
    saturation: float = 1.0               # 0 = black and white, 2 = twice the colour
    warmth: float = 0.0                   # -1 (cooler) to 1 (warmer)
    tint: float = 0.0                     # -1 (green) to 1 (magenta)

    def __post_init__(self):
        look = (self.look or "neutral").strip().lower()
        if look not in LOOKS:
            raise ValueError(f"no look called {self.look!r}; looks are {', '.join(LOOKS)}")
        object.__setattr__(self, "look", look)
        for name, lo, hi in (("strength", 0, 1), ("exposure", -4, 4), ("contrast", -1, 1), ("saturation", 0, 2),
                             ("warmth", -1, 1), ("tint", -1, 1)):
            v = getattr(self, name)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
                raise ValueError(f"{name} must be a number from {lo} to {hi}, not {v!r}")
            object.__setattr__(self, name, float(v))
        if self.lut is not None:
            p = Path(self.lut).expanduser().resolve()
            read_cube(p)                                     # refused now, not mid-render
            object.__setattr__(self, "lut", str(p))

    @property
    def is_identity(self) -> bool:
        return (self.look == "neutral" and self.lut is None and self.exposure == 0 and self.contrast == 0
                and self.saturation == 1 and self.warmth == 0 and self.tint == 0) or self.strength == 0

    def __call__(self, x: np.ndarray) -> np.ndarray:
        """The grade applied to RGB values (..., 3) in 0..1 (Rec.709); float32 out, clipped to 0..1."""
        x = np.clip(np.asarray(x, np.float32), 0, 1)
        y = x
        if self.lut is not None:
            y = np.clip(read_cube(self.lut)(y), 0, 1)
        y = LOOKS[self.look or "neutral"][1](y)
        if self.exposure:
            y = _rolloff(_enc(_lin(y) * 2 ** self.exposure))
        if self.warmth or self.tint:
            y = _warm(y, self.warmth, self.tint)
        if self.contrast:
            y = _scurve(np.clip(y, 0, 1), self.contrast)
        if self.saturation != 1:
            y = _sat(y, self.saturation)
        y = np.clip(y, 0, 1)
        return (x + (y - x) * self.strength).astype(np.float32)

    def table(self) -> np.ndarray:
        """The grade as a 3D LUT indexed [b, g, r]: 33 points a side, or a custom LUT's own size up to 65."""
        n = SIZE
        if self.lut is not None:
            c = read_cube(self.lut)
            n = min(65, max(SIZE, c.size if c.dims == 3 else SIZE))
        return self(_identity(n))

    def key(self) -> str:
        """A short name for this grade's content (a custom LUT by its bytes, not its file name)."""
        d = asdict(self)
        if self.lut:
            d["lut"] = hashlib.sha256(Path(self.lut).read_bytes()).hexdigest()   # the content, not the name
        return hashlib.sha256(repr(sorted(d.items())).encode()).hexdigest()[:16]

    def cube_file(self) -> Path:
        """The grade baked to a .cube in the cache (named by its content), for FFmpeg's lut3d filter."""
        p = cache.root() / "luts" / f"grade-{self.key()}.cube"
        if not p.is_file():
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = new_temp(p.parent, f".{p.stem}.", ".tmp")
            tmp.write_text(cube_text(self.table(), str(self)), encoding="ascii")
            tmp.replace(p)
        return p

    def to_dict(self) -> dict:
        """The settings that differ from the defaults, as plain data (how a timeline saves its grade)."""
        return {k: v for k, v in asdict(self).items() if v != Grade.__dataclass_fields__[k].default}

    def __str__(self) -> str:
        parts = [self.look or "neutral"]
        if self.lut:
            parts.insert(0, f"LUT {Path(self.lut).name}")
        parts += [f"{k} {v:+g}" for k, v in (("exposure", self.exposure), ("contrast", self.contrast),
                                             ("warmth", self.warmth), ("tint", self.tint)) if v]
        if self.saturation != 1:
            parts.append(f"saturation {self.saturation:g}")
        if self.strength != 1:
            parts.append(f"at {self.strength:.0%}")
        return "grade: " + ", ".join(parts)

    def preview(self, source, *, width: int = 640) -> Preview:
        """Before and after, side by side, on a still or a video's middle frame."""
        from PIL import Image

        from . import picture
        a = picture.load(source, max_side=width)                # float RGB, 0..1
        b = self(a)
        both = np.concatenate([a, np.ones((a.shape[0], 8, 3), np.float32), b], 1)
        return Preview(Image.fromarray((both * 255 + 0.5).clip(0, 255).astype(np.uint8)), str(self))

    def save_plan(self, path, *, overwrite: bool = False) -> Plan:
        """Write this grade as a .cube file (for Resolve, Premiere, Final Cut or a camera monitor)."""
        out = Path(path).expanduser().resolve()
        if out.suffix.lower() != ".cube":
            raise ValueError(f"a LUT is saved as .cube, not {out.suffix or 'a name without an extension'!r}")
        n = self.table().shape[0]

        def run():
            tmp = new_temp(out.parent, f".{out.stem}.", ".tmp")
            tmp.write_text(cube_text(self.table(), str(self)), encoding="ascii")
            tmp.replace(out)

        return Plan(f"save {self} as {out.name}", overwrite=overwrite,
                    steps=[Step(f"write a {n}-point 3D LUT", [str(out)], est_bytes=n ** 3 * 27, est_seconds=0.5, run=run)])


class Preview(Result):
    """Before | after, as one picture (shown in a notebook)."""

    kind = "grade_preview"

    def __init__(self, image, what: str):
        self.image, self.what = image, what

    def _fields(self) -> dict:
        return {"grade": self.what, "size": list(self.image.size)}

    def __str__(self) -> str:
        return f"before | after: {self.what}"

    def _repr_png_(self):
        import io

        b = io.BytesIO()
        self.image.save(b, "PNG")
        return b.getvalue()

    def save(self, path, *, overwrite: bool = False) -> Path:
        """Write the before | after picture to `path` (a .png or .jpg): never among originals, never over a file
        unless `overwrite=True`."""
        import io

        from PIL import Image

        from .config import write_bytes_atomic
        from .plan import check_write
        p = check_write(path, overwrite=overwrite)
        b = io.BytesIO()
        fmt = Image.registered_extensions().get(p.suffix.lower())
        if fmt is None:
            raise ValueError(f"save the preview as .png or .jpg, not {p.suffix or 'a name without an extension'!r}")
        self.image.save(b, fmt)
        write_bytes_atomic(p, b.getvalue())        # replaces a hard link, never writes through it (0.1.5)
        return p


def make(look=None, **settings) -> Grade:
    """A Grade from a look name, a Grade, or settings (the same words Grade takes)."""
    if isinstance(look, Grade):
        return Grade(**{**asdict(look), **settings}) if settings else look
    return Grade(look if look is not None else "neutral", **settings)


# ------------------------------------------------------------------ letterbox

RATIOS = {"2.39": 2.39, "2.35": 2.35, "2.40": 2.40, "2.00": 2.0, "2:1": 2.0, "1.85": 1.85, "16:9": 16 / 9,
          "4:3": 4 / 3, "1:1": 1.0, "4:5": 0.8, "9:16": 9 / 16}


def ratio(value) -> float:
    """A picture shape as a number: "2.39", "1.85", "4:3", 2.39 ..."""
    if isinstance(value, bool) or value is None:
        r = float("nan")
    elif isinstance(value, (int, float)):
        r = float(value)
    elif isinstance(value, str) and value.strip() in RATIOS:
        r = RATIOS[value.strip()]
    elif isinstance(value, str) and ":" in value:
        try:
            a, b = (float(v) for v in value.split(":"))
            r = a / b
        except (ValueError, ZeroDivisionError):
            r = float("nan")
    else:
        try:
            r = float(value)
        except (TypeError, ValueError):
            r = float("nan")
    if not math.isfinite(r) or not 0.3 <= r <= 4:
        raise ValueError(f"a letterbox shape is a ratio such as '2.39', '1.85' or '4:3' (0.3 to 4), not {value!r}")
    return r


def bars(size: tuple[int, int], shape) -> tuple[int, int]:
    """Black bars for `shape` in a frame of `size`: (top/bottom height, left/right width), in even pixels."""
    W, H = size
    r = ratio(shape)
    if r > W / H:
        return int(round((H - W / r) / 4)) * 2, 0
    return 0, int(round((W - H * r) / 4)) * 2


def letterbox_filter(size: tuple[int, int], shape) -> str:
    """FFmpeg drawbox filters painting the bars (the picture is not scaled: the bars mask it, as on a film set)."""
    t, s = bars(size, shape)
    f = []
    if t:
        f += [f"drawbox=x=0:y=0:w=iw:h={t}:color=black:t=fill", f"drawbox=x=0:y=ih-{t}:w=iw:h={t}:color=black:t=fill"]
    if s:
        f += [f"drawbox=x=0:y=0:w={s}:h=ih:color=black:t=fill", f"drawbox=x=iw-{s}:y=0:w={s}:h=ih:color=black:t=fill"]
    return ",".join(f)


def lut_filter(path: Path) -> str:
    """FFmpeg's lut3d on a cache file, in 16-bit RGB, frames retagged Rec.709 after."""
    from ._color import TAG_FRAMES
    from ._ff import filter_path
    return f"format=gbrp16le,lut3d=file={filter_path(path)}:interp=tetrahedral,{TAG_FRAMES}"


def shot_lut(path) -> Path:
    """A shot's own .cube, checked and copied into the cache under a safe name (its content's hash)."""
    p = Path(path).expanduser().resolve()
    c = read_cube(p)
    data = p.read_bytes()
    out = cache.root() / "luts" / f"shot-{hashlib.sha256(data).hexdigest()[:16]}.cube"
    if not out.is_file():
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = new_temp(out.parent, f".{out.stem}.", ".tmp")
        if c.dims == 3:
            tmp.write_bytes(data)
        else:                                               # FFmpeg's lut3d takes 3D only: bake a 1D LUT to 3D
            tmp.write_text(cube_text(c(_identity(SIZE)), c.title or p.stem), encoding="ascii")
        tmp.replace(out)
    return out

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Masks without a model (0.1.5, #18): soft shapes, luma and colour keys, cut-outs, and the plan of a multiplane
move. numpy and Pillow only; nothing here renders video, and no mask is guessed by a model.

A mask is a float array, height x width, from 0 (left out) to 1 (kept).

    >>> m = nl.masks.shape((1920, 1080), "ellipse", box=(600, 100, 1300, 1000), feather=40)
    >>> nl.masks.apply(Image.open("portrait.jpg"), m).save("figure.png")     # then tl.layer("figure.png", ...)
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from collections.abc import Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt
from PIL import Image, ImageColor, ImageDraw, ImageEnhance, ImageFilter
from PIL.PngImagePlugin import PngInfo

from . import cache

if TYPE_CHECKING:
    from .plan import Plan

Mask = npt.NDArray[np.float32]

MAX_SIDE = 8192
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)      # Rec.709, on the sRGB values


def _size(size: Any) -> tuple[int, int]:
    w, h = size
    if not all(isinstance(v, (int, np.integer)) and 1 <= v <= MAX_SIDE for v in (w, h)):
        raise ValueError(f"size is (width, height) in whole pixels from 1 to {MAX_SIDE}, not {size!r}")
    return int(w), int(h)


def _number(what: str, v: Any, lo: float, hi: float) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float, np.number)) or not math.isfinite(v) or not lo <= v <= hi:
        raise ValueError(f"{what} must be a number from {lo:g} to {hi:g}, not {v!r}")
    return float(v)


def shape(size: tuple[int, int], kind: str = "ellipse", *, box: Sequence[float] | None = None,
          points: Sequence[Sequence[float]] | None = None, feather: float = 0.0) -> Mask:
    """A mask of one shape with a smooth edge.

    - `size`: (width, height) of the mask, the picture\'s own size.
    - `kind`: "ellipse" or "rect", inside `box` (left, top, right, bottom in pixels; the whole picture without
      one), or "polygon" through `points` [(x, y), ...].
    - `feather`: how soft the edge is, in pixels."""
    w, h = _size(size)
    feather = _number("feather", feather, 0.0, 1000.0)
    if kind not in ("ellipse", "rect", "polygon"):
        raise ValueError(f"kind is ellipse, rect or polygon, not {kind!r}")
    ss = 4 if w * h <= 4_000_000 else 2 if w * h <= 16_000_000 else 1       # drawn larger, then shrunk: no steps
    im = Image.new("L", (w * ss, h * ss), 0)
    draw = ImageDraw.Draw(im)
    if kind == "polygon":
        if points is None or box is not None or not 3 <= len(points) <= 2000:
            raise ValueError("a polygon takes points, 3 to 2000 of them, and no box")
        xy = [(_number("x", x, -w, 2 * w) * ss, _number("y", y, -h, 2 * h) * ss) for x, y in points]
        draw.polygon(xy, fill=255)
    else:
        if points is not None:
            raise ValueError(f"a {kind} takes a box, not points")
        a, b, c, d = (0, 0, w, h) if box is None else (_number("box", v, -2 * MAX_SIDE, 2 * MAX_SIDE) for v in box)
        if c <= a or d <= b:
            raise ValueError("a box is (left, top, right, bottom), right of left and bottom below top: swap the numbers")
        edges = (a * ss, b * ss, max(a * ss, c * ss - 1), max(b * ss, d * ss - 1))
        (draw.ellipse if kind == "ellipse" else draw.rectangle)(edges, fill=255)
    if ss > 1:
        im = im.resize((w, h), Image.Resampling.BOX)
    if feather:
        im = im.filter(ImageFilter.GaussianBlur(feather / 2))
    return np.asarray(im, np.float32) / 255.0


def _rgba(image: Any) -> Mask:
    """A picture (PIL, or an array of grey, RGB or RGBA; 8-bit or 0 to 1) as H x W x 4 floats from 0 to 1."""
    if isinstance(image, Image.Image):
        return np.asarray(image.convert("RGBA"), np.float32) / 255.0
    a = np.asarray(image)
    scale = 255.0 if a.dtype == np.uint8 else 1.0
    if a.dtype != np.uint8 and not (np.issubdtype(a.dtype, np.floating) and a.size and np.isfinite(a).all()
                                    and a.min() >= 0 and a.max() <= 1):
        raise ValueError("a picture array is 8-bit, or floats from 0 to 1")
    a = a.astype(np.float32) / scale
    if a.ndim == 2:
        a = np.stack([a] * 3, axis=-1)
    if a.ndim != 3 or a.shape[2] not in (3, 4):
        raise ValueError(f"a picture is height x width (x 3 or 4), not {a.shape}")
    return a if a.shape[2] == 4 else np.concatenate([a, np.ones_like(a[..., :1])], axis=-1)


def _ramp(outside: Mask, soft: float) -> Mask:
    """1 where `outside` (how far past the edge of the selection) is 0 or less, falling to 0 over `soft`."""
    if soft <= 0:
        return (outside <= 1e-6).astype(np.float32)
    return np.clip(1.0 - outside / soft, 0.0, 1.0).astype(np.float32)


def luma_key(image: Any, low: float, high: float, *, soft: float = 0.05) -> Mask:
    """A mask of the pixels whose brightness is between `low` and `high` (0 black, 1 white), fading out over `soft`
    beyond them. `1 - mask` keeps everything else."""
    low, high = _number("low", low, 0.0, 1.0), _number("high", high, 0.0, 1.0)
    if high < low:
        raise ValueError("low is at most high")
    y = _rgba(image)[..., :3] @ LUMA
    return _ramp(np.asarray(np.maximum(low - y, y - high), np.float32), _number("soft", soft, 0.0, 1.0))


def colour_key(image: Any, colour: str | Sequence[float], tolerance: float, *, soft: float = 0.05) -> Mask:
    """A mask of the pixels close to `colour` (a name, "#rrggbb" or (r, g, b) in 0 to 255): within `tolerance`
    (0 the colour itself, 1 black to white), fading out over `soft` beyond it. To take a green screen away, keep
    `1 - mask`."""
    rgb = ImageColor.getrgb(colour) if isinstance(colour, str) else tuple(colour)
    target = np.array([_number("colour", v, 0, 255) for v in rgb[:3]], np.float32) / 255.0
    if target.shape != (3,):
        raise ValueError("colour is a name, \"#rrggbb\" or (r, g, b)")
    far = np.linalg.norm(_rgba(image)[..., :3] - target, axis=-1) / math.sqrt(3.0)
    return _ramp(np.asarray(far - _number("tolerance", tolerance, 0.0, 1.0), np.float32), _number("soft", soft, 0.0, 1.0))


def apply(image: Any, mask: Any, background: Any = None) -> Image.Image:
    """The picture cut out by the mask, as an RGBA image.

    - `mask`: 0 to 1, the picture\'s height x width.
    - `background`: None leaves the rest transparent (the cut-out to use as a layer); a colour or a picture of the
      same size is put behind it instead."""
    a = _rgba(image).copy()
    m = np.asarray(mask, np.float32)
    if m.shape != a.shape[:2] or not np.isfinite(m).all():
        raise ValueError(f"the mask is {m.shape}, the picture {a.shape[:2]}: they must be the same size")
    a[..., 3] *= np.clip(m, 0.0, 1.0)
    if background is not None:
        if isinstance(background, str) or (isinstance(background, tuple) and len(background) in (3, 4)):
            rgb = ImageColor.getrgb(background) if isinstance(background, str) else background
            behind = np.ones_like(a)
            behind[..., :3] = np.array(rgb[:3], np.float32) / 255.0
        else:
            behind = _rgba(background)
            if behind.shape != a.shape:
                raise ValueError("the background picture must be the same size as the picture")
        front = a[..., 3:]
        alpha = front + behind[..., 3:] * (1 - front)
        colour = a[..., :3] * front + behind[..., :3] * behind[..., 3:] * (1 - front)
        a = np.concatenate([colour / np.maximum(alpha, 1e-6), alpha], axis=-1)
    return Image.fromarray(np.rint(np.clip(a, 0, 1) * 255).astype(np.uint8), "RGBA")


def multiplane(layers: Sequence[tuple[Any, float]], size: tuple[int, int], shift: Sequence[float]) -> list[dict[str, Any]]:
    """The plan of a parallax move over stills: where each level goes, so nearer levels move faster. Nothing is
    rendered.

    - `layers`: [(picture, depth), ...], all pictures the same size; depth 1 is the nearest plane, 4 moves a quarter
      as far.
    - `size`: the frame, (width, height).
    - `shift`: how far the camera travels, (dx, dy) in frame pixels as seen on a level at depth 1. The pictures move
      the other way, half of it before the middle and half after.

    Returns one dict per level, farthest first (the order to lay them): layer (its number in `layers`), depth, dx,
    dy (pixels moved), x and y (start and end of its centre, as shares of the frame), scale (width as a share of the
    frame\'s, the same framing for every level so they stay registered, enlarged enough that no frame edge shows) and
    uncovers (pixels it slides against the level behind: how much of what was behind it comes into view)."""
    W, H = _size(size)
    if not layers:
        raise ValueError("there are no layers")
    dx, dy = (_number("shift", v, -MAX_SIDE, MAX_SIDE) for v in shift)
    sizes, depths = [], []
    for picture, depth in layers:
        sizes.append(picture.size if isinstance(picture, Image.Image) else np.asarray(picture).shape[1::-1])
        depths.append(_number("depth", depth, 1.0, 1000.0))
    if len({tuple(s) for s in sizes}) > 1:
        raise ValueError("the levels must be the same size, cut from one picture, to stay registered")
    iw, ih = sizes[0]
    nearest = min(depths)
    mx, my = abs(dx) / nearest, abs(dy) / nearest
    cover = max(1.0, (iw / ih) / (W / H))                  # the width share at which the picture fills the frame
    scale = cover * max(1.0 + mx / W, 1.0 + my / H)
    out, behind = [], None
    for i in sorted(range(len(layers)), key=lambda i: -depths[i]):
        x, y = -dx / depths[i], -dy / depths[i]
        uncovers = 0.0 if behind is None else math.hypot(x - behind[0], y - behind[1])
        behind = (x, y)
        out.append({"layer": i, "depth": depths[i], "dx": round(x, 2), "dy": round(y, 2),
                    "x": (round(0.5 - x / 2 / W, 6), round(0.5 + x / 2 / W, 6)),
                    "y": (round(0.5 - y / 2 / H, 6), round(0.5 + y / 2 / H, 6)),
                    "scale": round(scale, 6), "uncovers": round(uncovers, 2)})
    return out


# ------------------------------------------------------------ moving shapes, and a cut from a still

MAX_KEYS = 200          # keyframes of one value, as a layer takes
MAX_FRAMES = 20000      # frames of one moving mask


def _track(what: str, v: Any, seconds: float, lo: float, hi: float) -> Any:
    """A number in range, or keyframes [[times], [values]] checked as a layer's are."""
    from . import _keys
    if not _keys.is_keys(v):
        return _number(what, v, lo, hi)
    ts = _keys.times(what, v[0], v[1], seconds, max_keys=MAX_KEYS, rising=True)
    return [ts, [_number(f"a {what} keyframe value", x, lo, hi) for x in v[1]]]


def moving_shape(size: tuple[int, int], kind: str, seconds: float, fps: float, *, x: Any, y: Any, width: Any,
                 height: Any, feather: Any = 0.0, ease: str = "linear") -> Iterator[Mask]:
    """The masks of a shape that moves, one for each frame.

    - `kind`: "ellipse" or "rect".
    - `x`, `y` (the centre), `width`, `height`, `feather`: pixels, each a number or keyframes [[times], [values]]
      in seconds from the start, as a layer takes them.
    - `ease`: "linear", "in", "out" or "in out", between keyframes.

        >>> for mask in nl.masks.moving_shape((1920, 1080), "ellipse", 2.0, 25, x=[[0, 2], [400, 1500]], y=540,
        ...                                   width=300, height=300, feather=30):
        ...     ..."""
    from ._layers import EASES, value_at
    w, h = _size(size)
    if kind not in ("ellipse", "rect"):
        raise ValueError(f"a moving shape is an ellipse or a rect, not {kind!r}: use shape() for a polygon")
    seconds, fps = _number("seconds", seconds, 0.04, 86400.0), _number("fps", fps, 1.0, 240.0)
    count = max(1, round(seconds * fps))
    if count > MAX_FRAMES:
        raise ValueError(f"{count} frames are too many: at most {MAX_FRAMES}, so make the move shorter or in parts")
    if ease not in EASES:
        raise ValueError(f"ease is one of {', '.join(EASES)}, not {ease!r}")
    tracks = {"x": _track("x", x, seconds, -w, 2 * w), "y": _track("y", y, seconds, -h, 2 * h),
              "width": _track("width", width, seconds, 1, 2 * MAX_SIDE),
              "height": _track("height", height, seconds, 1, 2 * MAX_SIDE),
              "feather": _track("feather", feather, seconds, 0, 1000)}

    def frame(n: int) -> Mask:
        at = {k: value_at(v, n / fps, ease) for k, v in tracks.items()}
        box = (at["x"] - at["width"] / 2, at["y"] - at["height"] / 2,
               at["x"] + at["width"] / 2, at["y"] + at["height"] / 2)
        return shape((w, h), kind, box=box, feather=at["feather"])

    return map(frame, range(count))              # everything is checked above, before the first frame is asked for


def cut(image: Any, *, background: str | Sequence[float] | None = None, tolerance: float = 0.15,
        low: float | None = None, high: float | None = None, soft: float = 0.05, clean: int = 1,
        feather: float = 1.0) -> Mask:
    """A mask cut from a still by a key, with its edge cleaned.

    - `background`: a colour to take away (a plain wall, a green screen), within `tolerance`; or
    - `low` and `high`: the brightness (0 to 1) to keep.
    - `clean`: pixels of specks to drop outside and holes to fill inside (0 leaves the key as it is).
    - `feather`: how soft the finished edge is, in pixels.

        >>> figure = nl.masks.apply(photo, nl.masks.cut(photo, background="#00ff00"))"""
    if (background is None) == (low is None and high is None):
        raise ValueError("say what to key on, one of the two: background= (a colour to take away) or low= and high= "
                         "(the brightness to keep)")
    if background is not None:
        m = 1.0 - colour_key(image, background, tolerance, soft=soft)
    else:
        m = luma_key(image, 0.0 if low is None else low, 1.0 if high is None else high, soft=soft)
    if isinstance(clean, bool) or not isinstance(clean, int) or not 0 <= clean <= 20:
        raise ValueError(f"clean is a whole number of pixels from 0 to 20, not {clean!r}")
    feather = _number("feather", feather, 0.0, 1000.0)
    im = Image.fromarray(np.rint(np.clip(m, 0, 1) * 255).astype(np.uint8))
    if clean:
        k = 2 * clean + 1
        for step in (ImageFilter.MinFilter, ImageFilter.MaxFilter,      # drops specks outside
                     ImageFilter.MaxFilter, ImageFilter.MinFilter):     # fills holes inside
            im = im.filter(step(k))
    if feather:
        im = im.filter(ImageFilter.GaussianBlur(feather / 2))
    return np.asarray(im, np.float32) / 255.0


# ------------------------------------------------------------ what made a mask

TAG = "niveuler_mask"      # the PNG text field a saved cut-out keeps its record in
RECORD = 4000              # characters of one record


def record(mask: Any, made_by: str, **settings: Any) -> dict[str, Any]:
    """What made a mask, for the manifest: {"made_by" (such as "shape", "cut" or a file's name), "settings",
    "sha256" of the mask's pixels as 8-bit, with its size}."""
    m = np.asarray(mask)
    if m.ndim != 2 or not m.size:
        raise ValueError("a mask is height x width: pass what shape(), cut() or a key returned")
    pixels = np.rint(np.clip(m, 0, 1) * 255).astype(np.uint8)
    digest = hashlib.sha256(f"{pixels.shape}".encode() + pixels.tobytes()).hexdigest()
    out = {"made_by": str(made_by)[:100], "settings": settings, "sha256": digest}
    try:
        long = len(json.dumps(out)) > RECORD
    except (TypeError, ValueError):
        raise ValueError("settings are plain values (numbers, words, lists): a picture or an array cannot be "
                         "written down, so name its file instead") from None
    if long:
        raise ValueError(f"the settings take over {RECORD} characters: record fewer, such as a file's name in place "
                         f"of its points")
    return out


def save(picture: Image.Image, path: str | os.PathLike[str], made_by: Mapping[str, Any], *,
         overwrite: bool = False) -> Path:
    """Write a cut-out as a PNG that carries the record of its mask (from `record`), so a manifest can list it.
    Never inside a folder of originals; an existing file only with overwrite=True."""
    from .plan import check_write
    if Path(path).suffix.lower() != ".png":
        raise ValueError("a cut-out is saved as .png, which keeps its transparency and its record: name it so")
    out = check_write(path, overwrite=overwrite)
    info = PngInfo()
    info.add_text(TAG, json.dumps(dict(made_by)))
    _write_png(picture, out, info)
    return out


def _write_png(picture: Image.Image, out: Path, info: PngInfo | None = None) -> None:
    """Whole or not at all: written beside the target, then renamed over it."""
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(f".{out.stem}.{os.getpid()}.part.png")
    try:
        picture.save(part, "PNG", pnginfo=info)
        part.replace(out)
    finally:
        part.unlink(missing_ok=True)


def records_of(files: Iterable[str | os.PathLike[str]]) -> list[dict[str, Any]]:
    """The mask records carried by the PNG files among `files`, one for each file, with its name. Files without one,
    or that cannot be read, are passed over."""
    out: list[dict[str, Any]] = []
    for f in dict.fromkeys(str(x) for x in files):
        if not f.lower().endswith(".png") or len(out) >= 500:
            continue
        try:
            with Image.open(f) as im:
                raw = im.info.get(TAG)
            d = json.loads(raw) if isinstance(raw, str) and len(raw) <= RECORD else None
        except (OSError, ValueError):
            continue
        if isinstance(d, dict):
            out.append({**d, "file": Path(f).name})
    return out


# ------------------------------------------------------------ compositing passes

def composite(plate: Any, beauty: Any, matte: Any, shadow: Any = None) -> Image.Image:
    """The passes put back together: the plate, multiplied by the shadow pass, with the beauty over it by the matte.
    All are the same height and width; shadow is 1 (or 255) where there is none."""
    back = _rgba(plate)[..., :3].copy()
    front = _rgba(beauty)[..., :3]
    a = np.asarray(matte, np.float32)
    a = a / 255.0 if np.asarray(matte).dtype == np.uint8 else a
    dark = None if shadow is None else _rgba(shadow)[..., :3]
    if front.shape != back.shape or a.shape != back.shape[:2] or (dark is not None and dark.shape != back.shape):
        raise ValueError(f"plate, beauty, matte and shadow must be one size; the plate is {back.shape[1]}x"
                         f"{back.shape[0]}: resize the others to it")
    if dark is not None:
        back *= dark
    a = a[..., None]
    mixed = front * a + back * (1 - a)
    return Image.fromarray(np.rint(np.clip(mixed, 0, 1) * 255).astype(np.uint8), "RGB")


def shadow_pass(matte: Any, offset: Sequence[float] = (12, 18), *, softness: float = 16.0,
                opacity: float = 0.5) -> Mask:
    """The multiply pass of a drop shadow: the matte moved by `offset` pixels, softened, and darkened by `opacity`.
    1 where there is no shadow."""
    m = np.rint(np.clip(np.asarray(matte, np.float32), 0, 1) * 255).astype(np.uint8)
    if m.ndim != 2:
        raise ValueError("a matte is height x width: pass the mask, not the picture")
    dx, dy = (round(_number("offset", v, -MAX_SIDE, MAX_SIDE)) for v in offset)
    softness, opacity = _number("softness", softness, 0.0, 1000.0), _number("opacity", opacity, 0.0, 1.0)
    moved = Image.new("L", (m.shape[1], m.shape[0]), 0)
    moved.paste(Image.fromarray(m), (dx, dy))
    if softness:
        moved = moved.filter(ImageFilter.GaussianBlur(softness / 2))
    return np.asarray(1.0 - opacity * np.asarray(moved, np.float32) / 255.0, np.float32)


def passes(plate: str | os.PathLike[str], cutout: str | os.PathLike[str], folder: str | os.PathLike[str], *,
           offset: Sequence[float] = (12, 18), softness: float = 16.0, opacity: float = 0.5,
           overwrite: bool = False) -> Plan:
    """A plan that writes a still's compositing passes into `folder`: beauty.png (the figure's colour), matte.png
    (its shape), shadow.png (a multiply pass) and composite.png (all put back over the plate).

    - `plate`: the background picture.
    - `cutout`: a picture with transparency, the plate's size (from `apply`).

        >>> nl.masks.passes("wall.jpg", "figure.png", "out/passes").apply()"""
    from .plan import Plan, Step, check_write
    back, figure, root = Path(plate).expanduser(), Path(cutout).expanduser(), Path(folder).expanduser()
    for f in (back, figure):
        if not f.is_file():
            raise FileNotFoundError(f"{f}: no such picture; give the path of an existing file")
    with Image.open(back) as b, Image.open(figure) as c:
        if b.size != c.size:
            raise ValueError(f"the cut-out is {c.size[0]}x{c.size[1]} and the plate {b.size[0]}x{b.size[1]}: cut it "
                             f"from a picture of the plate's size, or resize one")
        if "A" not in c.getbands():
            raise ValueError(f"{figure.name} has no transparency: pass a cut-out made with nl.masks.apply")
        pixels = b.size[0] * b.size[1]
    names = ("beauty", "matte", "shadow", "composite")
    targets = {n: root / f"{n}.png" for n in names}

    def run() -> None:
        out = {n: check_write(p, overwrite=overwrite) for n, p in targets.items()}
        with Image.open(back) as b, Image.open(figure) as c:
            rgba = c.convert("RGBA")
            matte = np.asarray(rgba, np.float32)[..., 3] / 255.0
            beauty = rgba.convert("RGB")
            dark = shadow_pass(matte, offset, softness=softness, opacity=opacity)
            grey = Image.fromarray(np.rint(dark * 255).astype(np.uint8))
            _write_png(beauty, out["beauty"])
            _write_png(Image.fromarray(np.rint(matte * 255).astype(np.uint8)), out["matte"])
            _write_png(grey, out["shadow"])
            _write_png(composite(b.convert("RGB"), beauty, matte, grey), out["composite"])

    plan = Plan(f"write the compositing passes of {figure.name}", overwrite=overwrite)
    plan.steps.append(Step("beauty, matte, shadow and composite", [str(p) for p in targets.values()],
                           est_bytes=pixels * 8, est_seconds=max(1.0, pixels / 4e6), run=run))
    return plan


def _fit(mask: Any, size: tuple[int, int]) -> Mask:
    m = np.asarray(mask, np.float32)
    if m.shape != (size[1], size[0]) or not np.isfinite(m).all():
        raise ValueError(f"the mask must be {size[1]} x {size[0]} (height x width) of numbers, not {m.shape}: "
                         f"make it from this picture")
    return np.clip(m, 0, 1)


def _mix(base: Mask, over: Mask, m: Mask) -> Image.Image:
    return Image.fromarray(np.rint(base + (over - base) * m[..., None]).astype(np.uint8), "RGB")


def _rgb(image: Any, size: tuple[int, int] | None = None) -> Mask:
    a = np.asarray(_rgba(image)[..., :3] * 255, np.float32)
    if size is not None and (a.shape[1], a.shape[0]) != size:
        raise ValueError(f"both pictures must be {size[0]}x{size[1]}; one is {a.shape[1]}x{a.shape[0]}: resize it")
    return a


def behind(picture: Any, mask: Any, overlay: Any) -> Image.Image:
    """`overlay` (a title or graphic with transparency, the picture's size) laid behind the subject the mask keeps:
    over the picture everywhere else (0.1.5)."""
    base = _rgb(picture)
    size = (base.shape[1], base.shape[0])
    top = _rgb(overlay, size)
    alpha = np.asarray(_rgba(overlay)[..., 3] * (1 - _fit(mask, size)), np.float32)
    return _mix(base, top, alpha)


def blur_background(picture: Any, mask: Any, radius: float = 12.0) -> Image.Image:
    """The subject left sharp and everything else blurred by `radius` pixels (0.1.5)."""
    base = _rgb(picture)
    size = (base.shape[1], base.shape[0])
    soft = Image.fromarray(base.astype(np.uint8), "RGB").filter(
        ImageFilter.GaussianBlur(_number("radius", radius, 0, 500)))
    return _mix(np.asarray(soft, np.float32), base, _fit(mask, size))


def grade_apart(picture: Any, mask: Any, *, subject: Mapping[str, float] | None = None,
                background: Mapping[str, float] | None = None) -> Image.Image:
    """Grade the subject and the background apart (0.1.5): a selective grade by the mask.

    - `subject`, `background`: any of "brightness", "contrast" and "saturation", each a factor where 1 leaves it
      as it is (0 to 4).
    """
    base = _rgb(picture)
    size = (base.shape[1], base.shape[0])
    plate = Image.fromarray(base.astype(np.uint8), "RGB")
    tools = {"brightness": ImageEnhance.Brightness, "contrast": ImageEnhance.Contrast,
             "saturation": ImageEnhance.Color}

    def graded(changes: Mapping[str, float] | None) -> Mask:
        out = plate
        for k, v in (changes or {}).items():
            if k not in tools:
                raise ValueError(f"a grade takes brightness, contrast and saturation, not {k!r}")
            out = tools[k](out).enhance(_number(k, v, 0, 4))
        return np.asarray(out, np.float32)

    return _mix(graded(background), graded(subject), _fit(mask, size))


def double_exposure(picture: Any, inside: Any, mask: Any, strength: float = 1.0) -> Image.Image:
    """A second picture screened into the silhouette the mask keeps, as a double exposure (0.1.5). `inside` is the
    picture's size; `strength` from 0 to 1."""
    base = _rgb(picture)
    size = (base.shape[1], base.shape[0])
    other = _rgb(inside, size)
    screen = 255 - (255 - base) * (255 - other) / 255
    keep = np.asarray(_fit(mask, size) * _number("strength", strength, 0, 1), np.float32)
    return _mix(base, np.asarray(screen, np.float32), keep)


def cut_cached(path: str | os.PathLike[str], **settings: Any) -> Mask:
    """`cut` of a still file, kept in the cache by the file's content and the settings, so the same cut is made
    once (0.1.5). The settings are `cut`'s."""
    source = Path(path).expanduser()
    if not source.is_file():
        raise FileNotFoundError(f"{source}: no such picture; check the path")
    key = hashlib.sha256()
    key.update(source.read_bytes())
    key.update(json.dumps(settings, sort_keys=True, default=list).encode())
    kept = cache.root() / "masks" / f"{key.hexdigest()[:32]}.png"
    if kept.is_file():
        with Image.open(kept) as im:
            return np.asarray(np.asarray(im, np.float32) / 255, np.float32)
    with Image.open(source) as im:
        mask = cut(im, **settings)
    kept.parent.mkdir(parents=True, exist_ok=True)
    _write_png(Image.fromarray(np.rint(np.clip(mask, 0, 1) * 255).astype(np.uint8), "L"), kept)
    return np.asarray(np.rint(np.clip(mask, 0, 1) * 255) / 255, np.float32)

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Open any still on any system (decision D24).

Order: Pillow (JPEG, PNG, TIFF, WebP, AVIF, GIF, JPEG 2000, ...), then LibRaw for camera RAW (the
`raw` extra: `pip install niveuler[raw]`), then FFmpeg (HEIC, EXR, and whatever else it reads).
No tool that exists on only one operating system is used. The source file is only read.

    >>> a = image("P1310127.RW2")          # float32 RGB 0..1, upright
    >>> p = as_png("photo.heic")           # a 16-bit PNG in niveuler's cache, for tools that need a file
    >>> which("photo.exr")                 # "ffmpeg": the decoder that worked
"""
from __future__ import annotations

import os
import warnings
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from . import _color, _ff, cache
from ._probe import is_raw

# A decompression bomb (a tiny file that expands to billions of pixels) is refused rather than filling memory.
# 400 megapixels covers every camera and panorama in use; NIVEULER_MAX_PIXELS changes it (critique S7).
# Pillow only refuses images over TWICE its MAX_IMAGE_PIXELS (between 1x and 2x it just warns), so it is set
# to half the limit: every Image.open anywhere in niveuler then refuses at exactly MAX_PIXELS (review finding 5).
MAX_PIXELS = int(os.environ.get("NIVEULER_MAX_PIXELS", 400_000_000))
Image.MAX_IMAGE_PIXELS = MAX_PIXELS // 2
# Between that setting and the limit Pillow would warn "could be decompression bomb DOS attack" about pictures
# niveuler allows on purpose (a 250 MP panorama). Only that warning, at exactly this setting, is silenced: a lower
# limit the person sets themselves still warns, and anything over MAX_PIXELS is still refused (D57).
warnings.filterwarnings("ignore", category=Image.DecompressionBombWarning,
                        message=rf"Image size \(\d+ pixels\) exceeds limit of {MAX_PIXELS // 2} pixels")


def _limit() -> int:
    """The pixel count refused, as Pillow applies it (twice its setting; tests may lower the setting)."""
    return 2 * Image.MAX_IMAGE_PIXELS if Image.MAX_IMAGE_PIXELS else 0


class CannotDecode(RuntimeError):
    """No available decoder could read the file. The message says what was tried and what to install."""


def _pillow(path: Path) -> np.ndarray:
    with Image.open(path) as f:
        f.seek(0)
        im: Image.Image = ImageOps.exif_transpose(f)
        if im.mode in ("I;16", "I;16B", "I;16L", "I"):
            a = np.asarray(im, dtype=np.float32) / 65535.0
            return np.repeat(a[..., None], 3, axis=2)
        if im.mode == "F":
            a = np.clip(np.asarray(im, dtype=np.float32), 0, 1)
            return np.repeat(a[..., None], 3, axis=2)
        return np.asarray(_color.to_srgb(im).convert("RGB"), dtype=np.float32) / 255.0   # ICC profile -> sRGB


def _libraw(path: Path) -> np.ndarray:
    try:
        import rawpy
    except ImportError as e:
        raise CannotDecode(f"{path.name} is camera RAW; install LibRaw support with `pip install niveuler[raw]`") from e
    with rawpy.imread(str(path)) as r:
        rgb = r.postprocess(use_camera_wb=True, output_bps=16)  # demosaic, camera white balance, sRGB
    return rgb.astype(np.float32) / 65535.0


def _ffmpeg(path: Path) -> np.ndarray:
    probe = _ff.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0:s=x", str(path)], capture_output=True, text=True)
    if probe.returncode != 0 or "x" not in probe.stdout:
        raise CannotDecode(f"FFmpeg cannot read {path.name}: {probe.stderr.strip()[:160]}. Check the file opens elsewhere, or export it again")
    pw, ph = (int(v) for v in probe.stdout.strip().splitlines()[0].split("x")[:2])
    if _limit() and pw * ph > _limit():
        raise Image.DecompressionBombError(f"{path.name} has {pw * ph:,} pixels, over the limit of {_limit():,} "
                                           f"(NIVEULER_MAX_PIXELS). Resize the picture, or raise NIVEULER_MAX_PIXELS if you trust it")
    out = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-frames:v", "1", "-vf", _color.filter_709(),
                          "-f", "rawvideo", "-pix_fmt", "rgb48le", "-"], capture_output=True)
    if out.returncode != 0 or not out.stdout:
        raise CannotDecode(f"FFmpeg cannot decode {path.name}: {out.stderr.decode(errors='replace').strip()[:160]}. Check the file opens elsewhere, or export it again")
    px = np.frombuffer(out.stdout, "<u2")
    # the first frame's real size (HEIC grids and rotation can differ from the stream's tile size)
    w, h = (int(v) for v in probe.stdout.strip().splitlines()[0].split("x")[:2])
    if px.size != w * h * 3:
        h2 = px.size // (3 * w) if w else 0
        if h2 * w * 3 != px.size:
            raise CannotDecode(f"FFmpeg returned an unexpected frame size for {path.name}: the file may be damaged, export it again")
        h = h2
    return px.reshape(h, w, 3).astype(np.float32) / 65535.0


def _order(path: Path):
    if is_raw(path):
        return [("libraw", _libraw), ("pillow", _pillow), ("ffmpeg", _ffmpeg)]  # Pillow reads DNG previews at best
    return [("pillow", _pillow), ("ffmpeg", _ffmpeg), ("libraw", _libraw)]


def image_with(path) -> tuple[np.ndarray, str]:
    """(float32 RGB 0..1 array, name of the decoder that worked)."""
    path = Path(path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"{path}: no such file: check the path")
    tried = []
    for name, fn in _order(path):
        try:
            a = fn(path)
            if a.ndim == 3 and a.shape[2] >= 3 and a.size:
                return np.ascontiguousarray(a[..., :3]), name
        except Image.DecompressionBombError:
            raise  # too many pixels: refused outright, not retried with another decoder
        except CannotDecode as e:
            tried.append(f"{name}: {e}")
        except Exception as e:  # each decoder fails in its own way on files it does not know
            tried.append(f"{name}: {type(e).__name__}: {str(e)[:120]}")
    raise CannotDecode(f"could not open {path.name}. Tried " + "; ".join(tried)
                       + ". Check the file opens elsewhere, or convert it to JPEG or MP4")


def image(path) -> np.ndarray:
    return image_with(path)[0]


def which(path) -> str:
    return image_with(path)[1]


def as_png(path) -> Path:
    """A 16-bit PNG of the still in niveuler's cache, keyed by content (decision D24). Files FFmpeg and
    Blender can already read are not converted; their own path is returned."""
    from .catalog import sha256
    src = Path(path).expanduser().resolve()
    if src.suffix.lower() in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"):
        try:
            with Image.open(src) as im:
                if _color.is_srgb(im):
                    return src            # FFmpeg reads it as is; a non-sRGB profile is converted below
        except Exception:
            return src
    d = cache.root() / "decoded"
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"{sha256(src)[:32]}-srgb.png"   # -srgb: decoded into sRGB (D43)
    if not out.exists():
        a = image(src)
        u16 = (np.clip(a, 0, 1) * 65535 + 0.5).astype(np.uint16)
        from .config import temp_beside
        tmp = temp_beside(out)                 # a name of its own: two renders decoding one still shared one (0.1.5.1)
        # Pillow writes 16-bit RGB PNG only through raw mode; FFmpeg does it simply and identically everywhere
        r = _ff.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb48le",
                            "-s", f"{u16.shape[1]}x{u16.shape[0]}", "-i", "-", str(tmp)],
                           input=u16.astype("<u2").tobytes(), capture_output=True)
        if r.returncode != 0:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(_ff.explain("the 16-bit picture could not be written", r.stderr.decode(errors="replace")))
        from .config import settle
        return settle(tmp, out)
    return out

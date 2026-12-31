# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Small wrappers around ffprobe and Pillow. Internal: the public API is in catalog, picture and critique."""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

from PIL import ExifTags, Image

from . import _ff

# Camera RAW: developed with LibRaw (the `raw` extra), see _decode (decision D24).
RAW = {".dng", ".rw2", ".raw", ".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw", ".srf", ".sr2", ".orf", ".raf",
       ".pef", ".ptx", ".srw", ".x3f", ".3fr", ".fff", ".iiq", ".mos", ".mef", ".mrw", ".kdc", ".dcr", ".erf",
       ".rwl", ".gpr", ".k25", ".bay"}
PHOTO = {".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".apng", ".heic", ".heif", ".hif", ".avif", ".jxl", ".tif", ".tiff",
         ".webp", ".bmp", ".dib", ".gif", ".tga", ".ppm", ".pgm", ".pbm", ".pnm", ".pfm", ".jp2", ".j2k", ".jpf",
         ".exr", ".hdr", ".dds", ".ico", ".icns", ".psd", ".qoi", ".sgi", ".pcx", ".xbm", ".xpm"} | RAW
VIDEO = {".mp4", ".mov", ".qt", ".m4v", ".mts", ".m2ts", ".ts", ".m2t", ".tod", ".mod", ".avi", ".divx", ".mkv",
         ".mk3d", ".webm", ".3gp", ".3g2", ".mpg", ".mpeg", ".mpe", ".m1v", ".m2v", ".vob", ".flv", ".f4v", ".wmv",
         ".asf", ".ogv", ".mxf", ".dv", ".y4m", ".rm", ".rmvb", ".nut", ".insv", ".lrv", ".braw", ".r3d", ".hevc",
         ".h264", ".h265", ".264", ".265", ".ivf", ".bik", ".gifv"}
AUDIO = {".wav", ".wave", ".bwf", ".mp3", ".mp2", ".m4a", ".m4b", ".aac", ".flac", ".alac", ".ogg", ".oga", ".opus",
         ".aiff", ".aif", ".aifc", ".caf", ".wma", ".ac3", ".eac3", ".dts", ".amr", ".ape", ".wv", ".mka", ".au",
         ".snd", ".spx", ".tta", ".mpc", ".w64", ".rf64"}


def kind_of(path: Path, probe: bool = False) -> str:
    """photo, video, audio or other, from the extension. With probe=True an unknown extension is
    asked of ffprobe, so any format FFmpeg can read is recognised even when its name is not listed."""
    ext = path.suffix.lower()
    if ext in PHOTO:
        return "photo"
    if ext in VIDEO:
        return "video"
    if ext in AUDIO:
        return "audio"
    if probe and have_ffprobe() and path.is_file():
        try:
            streams = ffprobe(path).get("streams", [])
        except (RuntimeError, ValueError):
            return "other"
        types = {s.get("codec_type") for s in streams}
        if "video" in types:
            v = next(s for s in streams if s.get("codec_type") == "video")
            frames = int(v.get("nb_frames") or 0)
            still = v.get("disposition", {}).get("attached_pic") or frames == 1 or v.get("codec_name") in ("mjpeg", "png") and not frames
            return "photo" if still and "audio" not in types else "video"
        if "audio" in types:
            return "audio"
    return "other"


def is_raw(path: Path) -> bool:
    return path.suffix.lower() in RAW


def have_ffprobe() -> bool:
    return shutil.which("ffprobe") is not None


_PROBED: dict[tuple, dict] = {}      # (path, size, mtime) -> ffprobe's JSON; one probe per source (0.1.4)


def ffprobe(path: str | os.PathLike) -> dict:
    """ffprobe's JSON for one file. Raises RuntimeError if ffprobe fails.

    Remembered per file by its path, size and modification time, so building and rendering a cut probe each
    source once instead of once per question (a clip was probed five times for one draft). A file that changes
    is probed again; each caller gets its own copy, so changing one answer cannot change another's."""
    import copy
    try:
        st = os.stat(path)
        key: tuple | None = (os.path.realpath(path), st.st_size, st.st_mtime_ns)
    except OSError:
        if "://" not in str(path):                   # a missing file, said plainly (0.1.4), not FFmpeg's "file:..."
            raise FileNotFoundError(f"{path} is not a file: check the path") from None
        key = None
    if key is not None and key in _PROBED:
        return copy.deepcopy(_PROBED[key])
    out = _ff.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True,
    )
    if out.returncode != 0:
        raise RuntimeError(_ff.explain(f"ffprobe could not read {path}", out.stderr))
    info = json.loads(out.stdout)
    if key is not None:
        if len(_PROBED) >= 2000:
            _PROBED.pop(next(iter(_PROBED)))             # the oldest
        _PROBED[key] = copy.deepcopy(info)
    return info


def _rate(s: str | None) -> float | None:
    if not s or s in ("0/0", "0"):
        return None
    try:
        return float(Fraction(s))
    except (ValueError, ZeroDivisionError):
        return None


def _iso(s: str | None) -> str | None:
    """An ffprobe creation_time (UTC) as naive wall-clock time in this machine's time zone (decision D6)."""
    if not s:
        return None
    try:
        t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone().replace(tzinfo=None).isoformat()


def av_fields(path: str | os.PathLike) -> dict:
    """Width, height, fps, duration, codecs and creation time of a video or audio file."""
    info = ffprobe(path)
    fmt = info.get("format", {})
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    dur = fmt.get("duration") or (v or a or {}).get("duration")
    return {
        "w": v.get("width") if v else None,
        "h": v.get("height") if v else None,
        "fps": _rate(v.get("avg_frame_rate") or v.get("r_frame_rate")) if v else None,
        "dur_s": float(dur) if dur else None,
        "vcodec": v.get("codec_name") if v else None,
        "acodec": a.get("codec_name") if a else None,
        "sample_rate": int(a["sample_rate"]) if a and a.get("sample_rate") else None,
        "channels": a.get("channels") if a else None,
        "taken_at": _iso(fmt.get("tags", {}).get("creation_time")),
        "color": _color_of(v),
        **_source_fields(info),
    }


def _source_fields(info: dict) -> dict:
    """The camera's own record of a clip (0.1.4): its start timecode, reel (tape or card name) and camera, as an
    editor's conform and an EDL need them. Read from the container's and streams' tags; None when not written."""
    tags = [dict(info.get("format", {}).get("tags", {}))] + [dict(s.get("tags", {})) for s in info.get("streams", [])]

    def first(*keys):
        for tg in tags:
            low = {str(k).lower(): v for k, v in tg.items()}
            for k in keys:
                v = low.get(k)
                if isinstance(v, str) and v.strip():
                    return v.strip()[:100]
        return None

    make = first("com.apple.quicktime.make", "make")
    model = first("com.apple.quicktime.model", "model")
    camera = model if make and model and model.lower().startswith(make.lower()) else " ".join(filter(None, (make, model)))
    return {"timecode": first("timecode"), "reel": first("reel_name", "reel", "com.apple.proapps.reel"),
            "camera": camera or None}


def _color_of(v: dict | None) -> str | None:
    """'HDR (HLG)', 'wide gamut (bt2020)', 'Rec.709' or 'untagged' for a video stream (D43)."""
    if not v:
        return None
    from ._color import describe_stream
    return describe_stream(v.get("color_primaries"), v.get("color_transfer"))


_EXIF_IFD = 0x8769
_DATETIME_ORIGINAL = next(k for k, v in ExifTags.TAGS.items() if v == "DateTimeOriginal")
_ORIENTATION = next(k for k, v in ExifTags.TAGS.items() if v == "Orientation")


def photo_fields(path: Path) -> dict:
    """Pixel size (as displayed, after EXIF rotation), orientation tag and capture time of a still.

    Capture time comes from EXIF DateTimeOriginal, which has no time zone; it is kept as local
    camera time in ISO form without an offset.
    """
    if is_raw(path) or path.suffix.lower() in (".heic", ".heif", ".hif", ".exr", ".jxl"):
        try:
            with Image.open(path) as im:  # some of these Pillow reads; then its EXIF path below is used
                im.size  # noqa: B018 - opening and reading the size proves Pillow can decode it
        except Exception:
            return _other_still_fields(path)
    with Image.open(path) as im:
        w, h = im.size
        exif = im.getexif()
        orient = exif.get(_ORIENTATION)
        raw = exif.get_ifd(_EXIF_IFD).get(_DATETIME_ORIGINAL) or exif.get(306)  # 306 = DateTime
    if orient in (5, 6, 7, 8):  # rotated 90 or 270 degrees when displayed
        w, h = h, w
    taken = None
    if isinstance(raw, str):
        try:
            taken = datetime.strptime(raw.strip(), "%Y:%m:%d %H:%M:%S").isoformat()
        except ValueError:
            taken = None
    return {"w": w, "h": h, "orientation": orient, "taken_at": taken}


def _other_still_fields(path: Path) -> dict:
    """Size and capture time of stills Pillow cannot open: RAW through LibRaw's metadata, others through ffprobe."""
    if is_raw(path):
        try:
            import rawpy
            with rawpy.imread(str(path)) as r:
                w, h, flip = r.sizes.width, r.sizes.height, r.sizes.flip
            if flip in (5, 6):  # LibRaw's flip codes for 90 and 270 degrees
                w, h = h, w
            return {"w": w, "h": h, "orientation": None, "taken_at": _raw_time(path)}
        except ImportError:
            return {"error": "camera RAW: install `niveuler[raw]` to read it"}
    info = ffprobe(path)
    v: dict = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    tags = info.get("format", {}).get("tags", {})
    return {"w": v.get("width"), "h": v.get("height"), "orientation": None, "taken_at": _iso(tags.get("creation_time"))}


def _raw_time(path: Path) -> str | None:
    """DateTimeOriginal from a RAW file's TIFF-style header, if Pillow can read the header alone."""
    try:
        with Image.open(path) as im:
            raw = im.getexif().get_ifd(_EXIF_IFD).get(_DATETIME_ORIGINAL)
        return datetime.strptime(raw.strip(), "%Y:%m:%d %H:%M:%S").isoformat() if raw else None
    except Exception:
        return None

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""One working colour space: sRGB for stills, Rec.709 for video (the same primaries and white point).
Everything is converted into it on the way in and tagged on the way out (critique C1 to C5, decision D43).

- Stills: an embedded ICC profile (Display P3 from phones, Adobe RGB from cameras) is converted to sRGB
  with LittleCMS through Pillow. Untagged stills are taken as sRGB, as every browser and phone does.
- Video: FFmpeg's scale filter reads each frame's colour tags and converts primaries, transfer and matrix
  to Rec.709, which also brings HLG and PQ (HDR) clips down to SDR. Untagged video passes unchanged.
- Outputs: video is tagged BT.709 so players do not guess.
"""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageCms

FULL_709 = "out_primaries=bt709:out_transfer=bt709:out_color_matrix=bt709"   # FFmpeg 8 and later
MATRIX_709 = "out_color_matrix=bt709"                                        # any FFmpeg: matrix only


def full_conversion() -> bool:
    """Whether this FFmpeg's scale filter converts primaries and transfer (and so HDR to SDR)."""
    from . import _ff
    return _ff.scale_converts_colour()


def to709() -> str:
    """Options for FFmpeg's scale filter that bring a picture to Rec.709: primaries, transfer and matrix
    where this FFmpeg supports it, else the matrix only (older builds cannot convert HDR)."""
    return FULL_709 if full_conversion() else MATRIX_709


def filter_709() -> str:
    """The conversion as a filter on its own, with the frames tagged Rec.709."""
    return f"scale={to709()},{TAG_FRAMES}"


# the frames themselves carry the tags, so every encoder writes them (encoder options alone did not, D43)
TAG_FRAMES = "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709"


TAGS = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
HDR_TRANSFERS = {"smpte2084", "arib-std-b67"}
WIDE_PRIMARIES = {"bt2020", "smpte431", "smpte432"}

_SRGB = ImageCms.createProfile("sRGB")


class CannotConvertColour(RuntimeError):
    """A clip is HDR or wide gamut and this FFmpeg's scale cannot convert primaries and transfer (before FFmpeg 8)."""


def check_convertible(sources) -> None:
    """Refuse, before anything is written, a clip this FFmpeg cannot bring to Rec.709 (0.1.5).

    Older FFmpeg converts only the matrix, yet the frames are tagged Rec.709 (TAG_FRAMES), so an HDR clip would come
    out labelled SDR with HDR pixels: washed out, and the label false (third-party audit, 30 Dec 2026). Untagged and
    Rec.709 clips pass; nothing is probed at all where FFmpeg converts (the common case)."""
    if full_conversion():
        return
    from . import _ff, _probe
    for src in dict.fromkeys(str(s) for s in sources):
        said = _probe.av_fields(src).get("color")
        if said and (said.startswith("HDR") or said.startswith("wide gamut")):
            v = _ff.version()
            have = f"FFmpeg {v[0]}.{v[1]}" if v else "this FFmpeg"
            raise CannotConvertColour(
                f"{Path(src).name} is {said}, and {have} cannot convert colour primaries and transfer, so the film "
                f"would be labelled Rec.709 with {said.split(' (')[0]} pixels (washed out). FFmpeg 8 or later converts "
                f"it; `niveuler doctor` shows what this build can do. Or give the shot a camera LUT to Rec.709 "
                f"(lut=...), which is your own conversion.")


def profile_name(im: Image.Image) -> str | None:
    icc = im.info.get("icc_profile")
    if not icc:
        return None
    try:
        return ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(icc))).strip()
    except (OSError, ImageCms.PyCMSError):
        return "unreadable profile"


def is_srgb(im: Image.Image) -> bool:
    name = profile_name(im)
    return name is None or "srgb" in name.lower().replace(" ", "")


def to_srgb(im: Image.Image) -> Image.Image:
    """The picture converted from its embedded profile to sRGB (unchanged if it has none or is sRGB)."""
    icc = im.info.get("icc_profile")
    if not icc or is_srgb(im):
        return im if im.mode in ("RGB", "RGBA") else im.convert("RGBA" if "A" in im.getbands() else "RGB")
    try:
        src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
    except (OSError, ImageCms.PyCMSError):
        return im.convert("RGB")             # an unreadable profile: treat as sRGB rather than fail
    mode = "RGBA" if "A" in im.getbands() else "RGB"
    base = im.convert(mode)
    out = ImageCms.profileToProfile(base, src, _SRGB, renderingIntent=ImageCms.Intent.PERCEPTUAL, outputMode=mode)
    if out is None:  # only when inPlace=True, which is not used here
        return base
    out.info.pop("icc_profile", None)
    return out


def describe_stream(primaries: str | None, transfer: str | None) -> str:
    """'HDR (HLG)', 'wide gamut (bt2020)', 'Rec.709' or 'untagged', for notes and doctor."""
    if transfer in HDR_TRANSFERS:
        return f"HDR ({'HLG' if transfer == 'arib-std-b67' else 'PQ'})"
    if primaries in WIDE_PRIMARIES:
        return f"wide gamut ({primaries})"
    if primaries in (None, "", "unknown") and transfer in (None, "", "unknown"):
        return "untagged"
    return "Rec.709" if primaries in ("bt709", None, "", "unknown") else str(primaries)

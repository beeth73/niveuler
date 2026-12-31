# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Every still and video format we can make here is recognised, sized and decoded (decision D24).

Samples are made with FFmpeg on the machine running the tests, so a format is skipped (not failed)
when that FFmpeg build cannot encode it. Camera RAW needs a real file: set NIVEULER_TEST_RAW to one.
"""
import os
import subprocess
from pathlib import Path

import numpy as np
import pytest

import niveuler as nl
from niveuler import _decode, _probe

from .conftest import needs_ffmpeg, stored

pytestmark = needs_ffmpeg

STILLS = {  # extension: extra ffmpeg output options
    "jpg": [], "png": [], "tif": [], "bmp": [], "gif": [], "tga": [], "ppm": [], "jp2": [], "avif": ["-c:v", "libaom-av1", "-still-picture", "1"],
    "webp": ["-c:v", "libwebp"], "exr": ["-pix_fmt", "gbrpf32le"], "heic": ["-c:v", "libx265", "-f", "heif"],
    "jxl": ["-c:v", "libjxl"], "qoi": [], "sgi": [], "pcx": [], "dds": [],
}
VIDEOS = {
    "mp4": ["-c:v", "libx264"], "mov": ["-c:v", "prores_ks"], "mkv": ["-c:v", "libx265"], "webm": ["-c:v", "libvpx-vp9"],
    "avi": ["-c:v", "mpeg4"], "mpg": ["-c:v", "mpeg2video"], "ts": ["-c:v", "libx264"], "mts": ["-c:v", "libx264", "-f", "mpegts"],
    "flv": ["-c:v", "flv"], "wmv": ["-c:v", "wmv2"], "mxf": ["-c:v", "mpeg2video", "-b:v", "5M"],
    "3gp": ["-c:v", "h263", "-s", "352x288"], "m4v": ["-c:v", "libx264"], "dv": ["-c:v", "dvvideo", "-s", "720x576"],
    "y4m": ["-pix_fmt", "yuv420p"], "ogv": ["-c:v", "libtheora"], "nut": ["-c:v", "ffv1"],
}


def make(out: Path, src: list[str], opts: list[str]) -> bool:
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *src, *opts, str(out)], capture_output=True)
    return r.returncode == 0 and out.exists() and out.stat().st_size > 0


@pytest.fixture(scope="module")
def samples(tmp_path_factory):
    d = tmp_path_factory.mktemp("formats")
    made = {}
    for ext, opts in STILLS.items():
        if make(d / f"still.{ext}", ["-f", "lavfi", "-i", "testsrc2=s=96x64:d=1", "-frames:v", "1"], opts):
            made[ext] = "photo"
    for ext, opts in VIDEOS.items():
        if make(d / f"clip.{ext}", ["-f", "lavfi", "-i", "testsrc2=s=96x64:r=25:d=1"], opts):
            made[ext] = "video"
    return d, made


def test_most_formats_could_be_made(samples):
    _, made = samples
    assert len(made) >= 20, sorted(made)


@pytest.mark.parametrize("ext", sorted(STILLS))
def test_still_is_recognised_sized_and_decoded(samples, ext):
    d, made = samples
    if ext not in made:
        pytest.skip(f"this FFmpeg cannot write .{ext}")
    p = d / f"still.{ext}"
    assert _probe.kind_of(p) == "photo"
    a, how = _decode.image_with(p)
    assert a.shape[2] == 3 and a.dtype == np.float32 and a.min() >= 0 and a.max() <= 1
    if ext not in ("dds",):  # some encoders pad to block sizes
        assert a.shape[:2] == (64, 96), (ext, a.shape, how)
    assert a.std() > 0.05  # a real picture, not a black or grey frame


@pytest.mark.parametrize("ext", sorted(VIDEOS))
def test_video_is_recognised_and_read(samples, ext):
    d, made = samples
    if ext not in made:
        pytest.skip(f"this FFmpeg cannot write .{ext}")
    p = d / f"clip.{ext}"
    assert _probe.kind_of(p) == "video"
    f = _probe.av_fields(p)
    assert f["w"] and f["h"] and (f["dur_s"] is None or f["dur_s"] > 0.5)


def test_scan_sizes_every_sample(samples):
    d, made = samples
    lib = nl.scan(d)
    rows = lib.set_index("ext")
    for ext, kind in made.items():
        r = rows.loc[f".{ext}"]
        r = r.iloc[0] if r.ndim > 1 else r
        assert r.kind == kind, ext
        assert pd_notna(r.w) and r.w > 0, (ext, r.get("error"))


def pd_notna(v):
    import pandas as pd
    return not pd.isna(v)


def test_unknown_extension_is_identified_by_probing(samples, tmp_path):
    d, made = samples
    p = tmp_path / "mystery.bin"
    p.write_bytes((d / "clip.mp4").read_bytes())
    assert _probe.kind_of(p) == "other"
    assert _probe.kind_of(p, probe=True) == "video"


def test_raw_extensions_are_photos():
    for ext in (".rw2", ".cr3", ".nef", ".arw", ".orf", ".raf", ".dng"):
        assert _probe.kind_of(Path(f"x{ext}")) == "photo" and _probe.is_raw(Path(f"x{ext}"))


def test_unreadable_still_says_what_was_tried(tmp_path):
    p = tmp_path / "broken.heic"
    p.write_bytes(b"not a picture")
    with pytest.raises(_decode.CannotDecode, match="Tried"):
        _decode.image(p)


@pytest.mark.skipif(not os.environ.get("NIVEULER_TEST_RAW"), reason="set NIVEULER_TEST_RAW to a camera RAW file")
def test_real_raw_file_develops():
    pytest.importorskip("rawpy")
    a, how = _decode.image_with(os.environ["NIVEULER_TEST_RAW"])
    assert how == "libraw" and min(a.shape[:2]) > 500 and a.std() > 0.02


@pytest.mark.parametrize("name", [stored(n) for n in ("sample.heic", "sample.avif", "sample.exr")])
def test_stored_samples_decode_everywhere(name):
    """Small synthetic files kept in the repo, for formats many FFmpeg builds cannot write."""
    p = Path(__file__).parent / "data" / name
    a, how = _decode.image_with(p)
    assert a.shape[:2] == (64, 96) and a.std() > 0.05, (name, a.shape, how)
    assert nl.picture.measure(p)["saturation"] > 0


def test_ffmpeg_reads_and_writes_local_files_only():
    from niveuler import _ff
    cmd = _ff.harden(["ffmpeg", "-f", "lavfi", "-i", "color=red", "-i", "https://evil.example/a.mp4",
                      "-i", "concat:a.mp4|b.mp4", "-i", "-", "-y", "-out.mp4"])
    assert "https://evil.example/a.mp4" not in cmd and "concat:a.mp4|b.mp4" not in cmd
    assert cmd.count("-protocol_whitelist") == 2                     # the two file inputs, not lavfi or the pipe
    assert cmd[-1].startswith("file:") and cmd[-1].endswith("-out.mp4")
    assert "color=red" in cmd and cmd[cmd.index("-", 1) - 1] == "-i"
    probe = _ff.harden(["ffprobe", "-v", "error", "x.mov"])
    assert probe[-1].startswith("file:") and probe[-3:-1] == ["-protocol_whitelist", "file,pipe"]


@needs_ffmpeg
def test_ffmpeg_refuses_a_url_and_times_out(tmp_path):
    from niveuler import _ff
    r = _ff.run(["ffprobe", "-v", "error", "http://127.0.0.1:9/x.mp4"], capture_output=True, text=True)
    assert r.returncode != 0                                         # read as a local file that does not exist
    with pytest.raises(RuntimeError, match="did not finish"):
        _ff.run(["ffmpeg", "-v", "error", "-re", "-f", "lavfi", "-i", "sine=duration=30", "-f", "null", "-"],
                timeout=0.5, capture_output=True)


def test_a_display_p3_photo_is_converted_to_srgb(tmp_path):
    from PIL import Image

    from niveuler import _color, _decode
    p3 = _p3_profile()
    if p3 is None:
        pytest.skip("no Display P3 profile on this system")
    # the same numbers mean a more saturated colour in P3; converted to sRGB they must change
    Image.new("RGB", (8, 8), (40, 200, 40)).save(tmp_path / "p3.png", icc_profile=p3)
    a = _decode.image(tmp_path / "p3.png")[0, 0] * 255
    assert abs(a[1] - 200) > 3 or abs(a[0] - 40) > 3              # changed by the profile
    with Image.open(tmp_path / "p3.png") as im:
        assert not _color.is_srgb(im)
    out = _decode.as_png(tmp_path / "p3.png")
    assert out != tmp_path / "p3.png"                               # FFmpeg gets a converted copy
    Image.new("RGB", (8, 8), (40, 200, 40)).save(tmp_path / "plain.png")
    assert _decode.as_png(tmp_path / "plain.png") == (tmp_path / "plain.png").resolve()
    assert (_decode.image(tmp_path / "plain.png")[0, 0] * 255).round().tolist() == [40, 200, 40]


def _p3_profile():
    """macOS ships Display P3; elsewhere the test is skipped (Pillow cannot build one)."""
    f = Path("/System/Library/ColorSync/Profiles/Display P3.icc")
    return f.read_bytes() if f.is_file() else None


@needs_ffmpeg
def test_hdr_clips_become_rec709_and_outputs_are_tagged(tmp_path):
    import subprocess

    from niveuler import _ff, _probe
    if "libx265" not in _ff.encoders():
        pytest.skip("no libx265 to make an HLG test clip")
    if not _ff.scale_converts_colour():
        pytest.skip("this FFmpeg cannot convert HDR (needs FFmpeg 8); doctor says so")
    hlg = tmp_path / "hlg.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25:duration=1",
                    "-vf", "format=yuv420p10le", "-c:v", "libx265", "-x265-params",
                    "log-level=error:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc", str(hlg)], check=True)
    assert _probe.av_fields(hlg)["color"] == "HDR (HLG)"
    assert any(r.kind == "colour" for r in nl.critique.review(str(hlg)).issues.itertuples())
    tl = nl.Timeline(size=(320, 180), fps=25).add(str(hlg), seconds=1.0)
    out = tmp_path / "cut.mp4"
    tl.plan(out).apply()
    assert _probe.av_fields(out)["color"] == "Rec.709"
    assert not any(r.kind == "colour" for r in tl.check(out).issues.itertuples())


@needs_ffmpeg
def test_renders_still_work_where_ffmpeg_cannot_convert_primaries(tmp_path, monkeypatch):
    """Older FFmpeg (before 8) has no out_primaries in scale: niveuler sets the matrix only, and renders."""
    from niveuler import _color, _ff, _probe
    monkeypatch.setattr(_ff, "scale_converts_colour", lambda: False)
    assert _color.to709() == _color.MATRIX_709
    out = tmp_path / "old.mp4"
    nl.Timeline(size=(320, 180), fps=25).add(nl.example("clip"), seconds=1.0).add(nl.example("photo"), seconds=1.0) \
        .plan(out).apply()
    assert _probe.av_fields(out)["color"] == "Rec.709"


def test_no_imagemath_anywhere():
    """CVE-2026-137940 crashes Pillow's ImageMath integer divide on a crafted TIFF; niveuler never calls it (D46)."""
    from pathlib import Path
    src = Path(__file__).parents[1] / "src" / "niveuler"
    assert not [p.name for p in src.rglob("*.py") if "ImageMath" in p.read_text(encoding="utf-8")]


@needs_ffmpeg
def test_percent_in_a_still_name_is_not_a_frame_pattern(tmp_path):
    """Review finding 8: FFmpeg read a%d.jpg as a sequence and showed a1.jpg instead."""
    import subprocess

    from niveuler import _ff
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=64x48", "-frames:v", "1",
                    str(tmp_path / "a1.jpg")], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=green:s=64x48", "-frames:v", "1",
                    str(tmp_path / "x.jpg")], check=True)
    (tmp_path / "a%d.jpg").write_bytes((tmp_path / "x.jpg").read_bytes())
    r = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(tmp_path / "a%d.jpg"), "-frames:v", "1",
                 "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1x1", "-"], capture_output=True)
    assert r.returncode == 0 and r.stdout[1] > 100 and r.stdout[0] < 50, r.stdout      # green, not red
    out = tmp_path / "frame%d.jpg"
    assert _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(tmp_path / "x.jpg"), "-frames:v", "1",
                    str(out)], capture_output=True).returncode == 0
    assert out.exists() and not (tmp_path / "frame1.jpg").exists()


def test_ffprobe_input_named_like_an_option_stays_a_file():
    """Review finding 13."""
    from niveuler import _ff
    cmd = _ff.harden(["ffprobe", "-v", "error", "-show_data.mp4"])
    assert cmd[-1].startswith("file:") and cmd[-1].endswith("-show_data.mp4")


def test_a_fake_photo_is_refused_when_added(tmp_path):
    """Review finding 7: a non-image with a photo extension made the render spin for up to an hour."""
    fake = tmp_path / "fake.jpg"
    fake.write_text("not a picture")
    with pytest.raises(ValueError, match="cannot be read"):
        nl.Timeline(size=(320, 180)).add(fake, seconds=1)


def test_render_time_limit_follows_the_cut_length():
    from niveuler import _render
    assert _render.time_limit(6) < 600 and _render.time_limit(600) > 3600


def test_a_stated_sequence_is_still_read_as_one():
    from niveuler import _ff
    cmd = _ff.harden(["ffmpeg", "-framerate", "25", "-pattern_type", "sequence", "-i", "/x/f_%04d.png", "o.mov"])
    assert cmd.count("-pattern_type") == 1 and cmd[cmd.index("-pattern_type") + 1] == "sequence"

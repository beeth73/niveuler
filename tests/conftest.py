# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Test media made on the fly: no real photos or videos in the repo."""
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

def pytest_sessionstart(session):
    """In CI (NIVEULER_REQUIRE_FFMPEG=1) a missing FFmpeg fails the run instead of quietly skipping most
    media tests (critique Q2)."""
    import os
    if os.environ.get("NIVEULER_REQUIRE_FFMPEG") == "1" and not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.exit("NIVEULER_REQUIRE_FFMPEG=1 but ffmpeg/ffprobe are not installed", returncode=3)


def _can_shape():
    from niveuler import text
    return text.CAN_SHAPE


needs_shaping = pytest.mark.skipif(not _can_shape(), reason="no FriBiDi here: complex scripts are refused (doctor)")

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                                  reason="ffmpeg/ffprobe not installed")


@pytest.fixture(scope="session")
def _examples_once(tmp_path_factory):
    """The example media, drawn once per test session (about 10 s since 0.1.2's drawn landscapes); each test then
    gets its own copy, so no test sees another's cache."""
    root = tmp_path_factory.mktemp("examples-once")
    if shutil.which("ffmpeg") is None:
        return None
    mp = pytest.MonkeyPatch()
    mp.setenv("NIVEULER_CACHE", str(root))
    mp.setenv("NIVEULER_CONFIG", str(tmp_path_factory.mktemp("examples-config")))
    try:
        import niveuler as nl
        for name in nl.examples.NAMES:
            nl.example(name)
    finally:
        mp.undo()
    return root / "examples"


@pytest.fixture(autouse=True)
def _private_cache(tmp_path_factory, monkeypatch, _examples_once):
    """Every test gets its own cache root, never the user's real ~/.cache/niveuler."""
    cache = tmp_path_factory.mktemp("cache")
    if _examples_once is not None and _examples_once.is_dir():
        def link(src, dst):                    # hard links: ~300 tests x 15 MB of copies filled a disk once
            try:
                os.link(src, dst)
            except OSError:
                shutil.copy2(src, dst)
        shutil.copytree(_examples_once, cache / "examples", copy_function=link)
    monkeypatch.setenv("NIVEULER_CACHE", str(cache))
    monkeypatch.setenv("NIVEULER_CONFIG", str(tmp_path_factory.mktemp("config")))   # never the user's real config
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(tmp_path_factory.getbasetemp()))  # agents may read test folders only
    import niveuler.plan
    niveuler.plan._PROTECTED.clear()  # no test inherits another test's protected folders


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args], check=True)


def jpeg_with_date(path: Path, w=64, h=48, date="2026:11:22 08:37:32", orientation=None, color=(180, 120, 60)):
    im = Image.new("RGB", (w, h), color)
    exif = Image.Exif()
    exif.get_ifd(0x8769)[36867] = date  # DateTimeOriginal
    if orientation:
        exif[274] = orientation
    im.save(path, "JPEG", exif=exif, quality=95)


@pytest.fixture
def media(tmp_path):
    """A small folder: two photos (one rotated), a 2 s video with sound, a 1 s wav, a text file, a hidden file."""
    d = tmp_path / "media"
    (d / "trip").mkdir(parents=True)
    jpeg_with_date(d / "trip" / "fort.jpg")
    jpeg_with_date(d / "portrait.jpg", w=64, h=48, orientation=6, date="2026:06:07 19:45:15")
    Image.fromarray(np.zeros((10, 20, 3), np.uint8)).save(d / "black.png")
    (d / "notes.txt").write_text("hello")
    (d / ".DS_Store").write_bytes(b"\0")
    if shutil.which("ffmpeg"):
        ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=2",
               "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-shortest",
               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(d / "trip" / "clip.mp4"))
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=220:duration=1", "-ar", "48000", str(d / "tone.wav"))
    return d

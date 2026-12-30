# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""A `%` in a folder name, when the name is not a frame pattern (0.1.5): `-pattern_type` belongs to FFmpeg's
numbered-sequence reader, which only takes a name with exactly one `%d` in it; any other is read by the format's own
reader, which refuses the option."""
import pytest
from PIL import Image

import niveuler as nl
from niveuler import _ff

from .conftest import needs_ffmpeg

# "trip%d" and "100%d" are patterns FFmpeg would expand; the others are not
FOLDERS = ["50% off", "100%d %03d", "100%", "a%%d", "trip%d", "n%03d"]


@needs_ffmpeg
@pytest.mark.parametrize("suffix", [".png", ".jpg", ".tga"])
@pytest.mark.parametrize("folder", FOLDERS)
def test_a_photo_in_a_folder_with_a_percent_sign_is_read(tmp_path, folder, suffix):
    photo = tmp_path / folder / f"p{suffix}"
    photo.parent.mkdir()
    Image.new("RGB", (32, 24), (200, 30, 30)).save(photo)
    run = _ff.run(["ffmpeg", "-v", "error", "-i", str(photo), "-frames:v", "1", "-f", "null", "-"],
                  capture_output=True, text=True)
    assert run.returncode == 0, run.stderr


@needs_ffmpeg
@pytest.mark.parametrize("folder", ["50% off", "100%d %03d"])
def test_a_timeline_renders_a_photo_from_such_a_folder(tmp_path, folder):
    photo = tmp_path / folder / "p.png"
    photo.parent.mkdir()
    Image.new("RGB", (32, 24), (200, 30, 30)).save(photo)
    out = tmp_path / "cut.mp4"
    nl.Timeline(size=(160, 90), fps=10).add(photo, seconds=0.3).plan(out).apply()
    assert out.stat().st_size > 0

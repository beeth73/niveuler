# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""A missing input file is a clear FileNotFoundError that names it, from every door a newcomer opens (0.1.4): not
FFmpeg's "file:...: No such file" as a RuntimeError, and a missing folder is not called "not a folder"."""
from __future__ import annotations

import pytest

import niveuler as nl

from .conftest import needs_ffmpeg


@needs_ffmpeg
@pytest.mark.parametrize("call", [
    lambda p: nl.title(p / "gone.mp4", "Hello"),
    lambda p: nl.light(p / "gone.jpg", "glint"),
    lambda p: nl.strip(p / "gone.mp4"),
    lambda p: nl.subtitle(p / "gone.mp4"),
    lambda p: nl.audio.read(p / "gone.wav"),
    lambda p: nl.audio.info(p / "gone.wav"),
    lambda p: nl.picture.info(p / "gone.jpg"),
    lambda p: nl.Timeline.load(p / "gone.json"),
    lambda p: nl.Timeline.from_otio(p / "gone.otio"),
    lambda p: nl.scene.drawing(p / "gone.jpg"),
    lambda p: nl.critique.same(p / "gone.mp4", p / "gone.mp4"),
    lambda p: nl.scan(p / "gone-folder"),
], ids=["title", "light", "strip", "subtitle", "audio.read", "audio.info", "picture.info", "load", "from_otio",
        "drawing", "same", "scan"])
def test_a_missing_input_is_a_file_not_found_error_naming_it(tmp_path, call):
    with pytest.raises(FileNotFoundError, match="gone"):
        call(tmp_path)


def test_a_file_given_as_the_folder_to_scan_is_still_not_a_folder(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    with pytest.raises(NotADirectoryError):
        nl.scan(tmp_path / "a.txt")

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Two faults only Windows showed (CI on Windows, 0.1.4), checked on any system."""
import builtins
import nturl2path  # Windows' rule for file: URLs, importable everywhere
from pathlib import Path, PureWindowsPath
from urllib.parse import unquote

import pytest

from niveuler import _otio, config


def _windows(url, base=None):
    return _otio._media_path(url, base, nt=True, convert=nturl2path.url2pathname)


def _posix(url, base=None):
    return _otio._media_path(url, base, nt=False, convert=unquote)


@pytest.mark.parametrize("url, path", [
    ("file:///C:/Media/a%20b/x.jpg", r"C:\Media\a b\x.jpg"),
    ("file://localhost/C:/Media/x.jpg", r"C:\Media\x.jpg"),
    ("file:///C%3A/Media/x.jpg", r"C:\Media\x.jpg"),
    ("file://C:/Media/x.jpg", r"C:\Media\x.jpg"),
    ("file://server/share/my%20clip.mp4", r"\\server\share\my clip.mp4"),
])
def test_a_windows_file_url_keeps_its_drive_and_is_not_joined_onto_the_folder(tmp_path, url, path):
    assert _windows(url, tmp_path) == path


def test_what_the_export_writes_on_windows_reads_back():
    for path in (r"C:\Media\a b\100% #1 é.jpg", r"\\server\share\x y.mov"):
        assert _windows(PureWindowsPath(path).as_uri()) == path


def test_relative_and_posix_urls(tmp_path):
    for read in (_windows, _posix):
        assert read("media/a%20b.jpg", tmp_path) == str(tmp_path / "media/a b.jpg")
    assert _posix("file:///home/a%20b/x.jpg", tmp_path) == str(Path("/home/a b/x.jpg"))
    assert _windows("file:///C:/a:b.jpg") is None and _windows("https://example.org/x.jpg") is None


@pytest.mark.skipif(config.os.name == "nt", reason="Windows reads another computer's share as a path")
def test_another_computers_share_is_not_taken_for_a_local_file(tmp_path):
    clip = {"media_reference": {"OTIO_SCHEMA": "ExternalReference.1", "target_url": "file://server/share/x.jpg"}}
    assert _otio._url(clip, tmp_path) is None                 # was /share/x.jpg, a different file


def test_text_is_written_byte_for_byte_where_text_mode_would_change_the_line_endings(tmp_path, monkeypatch):
    def windows_open(file, mode="r", *args, **kwargs):
        if "b" not in mode and kwargs.get("newline") is None:
            kwargs["newline"] = "\r\n"                          # what Windows' text mode writes for "\n"
        return builtins.open(file, mode, *args, **kwargs)

    monkeypatch.setattr(config, "open", windows_open, raising=False)
    text = "TITLE: é\r\nFCM: NON-DROP FRAME\r\nplain\n"
    config.write_text_atomic(tmp_path / "cut.edl", text)
    assert (tmp_path / "cut.edl").read_bytes() == text.encode("utf-8")

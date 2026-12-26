# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import os
from pathlib import Path

import pandas as pd
import pytest

import niveuler as nl
from niveuler import catalog

from .conftest import needs_ffmpeg


def listing(folder: Path):
    return sorted((p.relative_to(folder).as_posix(), p.stat().st_size, p.stat().st_mtime_ns)
                  for p in folder.rglob("*"))


def test_scan_never_writes_into_the_folder(media):
    before = listing(media)
    nl.scan(media)
    nl.scan(media)
    assert listing(media) == before


def test_kinds_and_hidden_files(media):
    lib = nl.scan(media, probe=False)
    kinds = dict(zip(lib.path, lib.kind))
    assert kinds["trip/fort.jpg"] == "photo"
    assert kinds["black.png"] == "photo"
    assert kinds["notes.txt"] == "other"
    assert ".DS_Store" not in kinds
    assert list(lib.columns) == catalog.COLUMNS
    assert lib.attrs["root"] == str(media.resolve())


def test_photo_size_rotation_and_date(media):
    lib = nl.scan(media, probe=False).set_index("path")
    assert (lib.at["trip/fort.jpg", "w"], lib.at["trip/fort.jpg", "h"]) == (64, 48)
    assert (lib.at["portrait.jpg", "w"], lib.at["portrait.jpg", "h"]) == (48, 64)  # EXIF 6 = turned 90 degrees
    assert str(lib.at["trip/fort.jpg", "taken_at"]) == "2026-11-22 08:37:32"
    assert lib.at["black.png", "taken_at"] is None or str(lib.at["black.png", "taken_at"]) == "NaT"


@needs_ffmpeg
def test_video_and_audio_fields(media):
    lib = nl.scan(media).set_index("path")
    v = lib.loc["trip/clip.mp4"]
    assert v.kind == "video" and (v.w, v.h) == (320, 180)
    assert v.fps == pytest.approx(25.0)
    assert v.dur_s == pytest.approx(2.0, abs=0.1)
    assert v.vcodec == "h264" and v.acodec == "aac"
    a = lib.loc["tone.wav"]
    assert a.kind == "audio" and a.sample_rate == 48000 and a.dur_s == pytest.approx(1.0, abs=0.05)
    assert pd.isna(a.w)


def test_ids_are_content_hashes_and_survive_a_rename(media):
    first = nl.scan(media, probe=False).set_index("path")
    fid = first.at["trip/fort.jpg", "id"]
    assert fid == catalog.sha256(media / "trip" / "fort.jpg")
    (media / "trip" / "fort.jpg").rename(media / "fort_renamed.jpg")
    second = nl.scan(media, probe=False).set_index("path")
    assert second.at["fort_renamed.jpg", "id"] == fid
    assert "trip/fort.jpg" not in second.index


def test_rescan_reuses_hashes_unless_the_file_changes(media, monkeypatch):
    nl.scan(media, probe=False)
    calls = []
    real = catalog.sha256
    monkeypatch.setattr(catalog, "sha256", lambda p, *a, **k: calls.append(Path(p).name) or real(p, *a, **k))
    nl.scan(media, probe=False)
    assert calls == []
    p = media / "notes.txt"
    p.write_text("changed")
    os.utime(p, ns=(p.stat().st_atime_ns, p.stat().st_mtime_ns + 1_000_000_000))
    lib = nl.scan(media, probe=False).set_index("path")
    assert calls == ["notes.txt"]
    assert lib.at["notes.txt", "id"] == real(p)
    nl.scan(media, probe=False, rehash=True)
    assert len(calls) > 1


def test_a_broken_file_is_recorded_not_raised(media):
    (media / "broken.jpg").write_bytes(b"not a jpeg")
    lib = nl.scan(media, probe=False).set_index("path")
    assert "broken.jpg" in lib.index
    assert lib.at["broken.jpg", "error"].startswith("UnidentifiedImageError")


def test_cache_inside_the_folder_is_refused(media, monkeypatch):
    monkeypatch.setenv("NIVEULER_CACHE", str(media / "cache_here"))
    before = listing(media)
    with pytest.raises(RuntimeError, match="inside the folder"):
        nl.scan(media, probe=False)
    assert listing(media) == before  # refused before anything was created


def test_empty_folder(tmp_path):
    lib = nl.scan(tmp_path, probe=False)
    assert len(lib) == 0 and list(lib.columns) == catalog.COLUMNS

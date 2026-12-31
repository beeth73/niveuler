# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Nasty paths against the promise that originals are never written (0.1.5): odd names, `..`, links and other
Unicode spellings, through scan, the plan write gates and FFmpeg's filter options."""
import os
import subprocess
import unicodedata

import numpy as np
import pytest
from PIL import Image

import niveuler as nl
from niveuler import config
from niveuler._ff import filter_path
from niveuler.grade import cube_text
from niveuler.plan import PlanRefused

from .conftest import needs_ffmpeg

NAMES = ['q"uote', "o'brien", "co:lon", "br[ack]et;,", "100%d %03d", "50% off",
         pytest.param("back\\slash", marks=pytest.mark.skipif(os.name == "nt", reason="a separator on Windows")),
         "new\nline",
         "देवनागरी", " lead", "trail ", "-dash", "eq=ual", "pipe|bar", "$(dollar) `tick`"]


def _make(folder):
    """The folder, or a skip where this file system cannot hold the name (Windows forbids several)."""
    bad = os.name == "nt" and (any(c in folder.name for c in '"<>:|?*\\\n') or folder.name != folder.name.rstrip(" ."))
    if bad:
        pytest.skip(f"Windows has no name like {folder.name!r}")
    folder.mkdir()
    return folder


def _photo(path):
    Image.new("RGB", (32, 24), (200, 30, 30)).save(path, "PNG")
    return path


@pytest.mark.parametrize("name", NAMES)
def test_a_folder_with_a_nasty_name_is_read_and_protected(tmp_path, name):
    originals = _make(tmp_path / name)
    photo = _photo(originals / f"{name}.png")
    record = originals / f"{name}.wav"
    record.write_bytes(b"an original recording")
    before = photo.read_bytes()
    lib = nl.scan(originals)
    assert sorted(lib.path) == sorted([photo.name, record.name])            # listed under their exact names
    (originals / "sub").mkdir()
    (tmp_path / "out").mkdir()
    for target in (originals / "new.json", originals / "sub" / "new.json", originals / "sub" / ".." / "new.json",
                   tmp_path / "out" / ".." / name / "new.json"):
        with pytest.raises(PlanRefused, match="protected"):
            nl.Timeline(size=(320, 180)).save(target, overwrite=True)
    plan = nl.audio.write_plan(np.zeros((480, 2), np.float32), record, overwrite=True)
    with pytest.raises(PlanRefused, match="protected"):
        plan.apply()
    assert photo.read_bytes() == before and record.read_bytes() == b"an original recording"
    assert sorted(p.name for p in originals.iterdir()) == sorted([photo.name, record.name, "sub"])


@pytest.mark.parametrize("made, spelled", [("NFC", "NFD"), ("NFD", "NFC")])
def test_protection_holds_under_the_other_unicode_spelling(tmp_path, made, spelled):
    """On every file system, also those where the two spellings are two folders: the refusal errs on the safe side."""
    originals = tmp_path / unicodedata.normalize(made, "Café")
    originals.mkdir()
    nl.scan(originals)
    other = tmp_path / unicodedata.normalize(spelled, "Café") / "x.json"
    with pytest.raises(PlanRefused, match="protected"):
        nl.Timeline(size=(320, 180)).save(other)
    assert not other.exists()


def test_dotdot_after_a_symlink_is_followed_where_the_system_would(tmp_path):
    originals = tmp_path / "originals"
    (originals / "sub").mkdir(parents=True)
    nl.scan(originals)
    link = tmp_path / "shortcut"
    try:
        link.symlink_to(originals / "sub", target_is_directory=True)
    except OSError:
        pytest.skip("this system does not let us make symbolic links")
    if os.name == "nt":
        pytest.skip("Windows takes `..` off the spelled path, before the link is followed")
    with pytest.raises(PlanRefused, match="protected"):          # spelled beside originals, opens inside it
        nl.Timeline(size=(320, 180)).save(link / ".." / "new.json")
    assert not (originals / "new.json").exists()


@needs_ffmpeg
def test_writers_that_replace_a_file_leave_its_hard_linked_original(tmp_path):
    """A hard link is a second name for an original, outside the protected folder. These writers build a new file
    and move it into place, so the original keeps its bytes. (Not every writer does: not covered here.)"""
    originals = tmp_path / "originals"
    originals.mkdir()
    keep = originals / "keep.json"
    keep.write_text('{"shots": [], "OTIO_SCHEMA": "mine", "format": 1, "outputs": []}', encoding="utf-8")
    before = keep.read_bytes()
    nl.scan(originals)
    tl = nl.Timeline(size=(320, 180), fps=25).add(nl.example("photo"), seconds=0.4)
    silence = np.zeros((4800, 2), np.float32)
    writers = {
        "timeline.json": lambda p: tl.save(p, overwrite=True),
        "cut.otio": lambda p: tl.to_otio(p, overwrite=True),
        "cut.mp4": lambda p: tl.plan(p, overwrite=True).apply(),
        "sound.wav": lambda p: nl.audio.write_plan(silence, p, overwrite=True).apply(),
    }
    for name, write in writers.items():
        link = tmp_path / name
        try:
            os.link(keep, link)
        except OSError:
            pytest.skip("this file system has no hard links")
        write(link)
        assert keep.read_bytes() == before, name
        assert link.read_bytes() != before, name                          # it was written, as a new file


def test_an_agent_cannot_leave_its_folders_with_dotdot(tmp_path, monkeypatch):
    allowed, other = tmp_path / "media", tmp_path / "private"
    allowed.mkdir()
    other.mkdir()
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(allowed))
    assert config.allowed_for_agents(allowed / "a.jpg")[0]
    assert not config.allowed_for_agents(allowed / ".." / "private" / "a.jpg")[0]


@needs_ffmpeg
@pytest.mark.parametrize("name", NAMES)
def test_filter_path_keeps_a_nasty_folder_name_one_path(tmp_path, name):
    folder = _make(tmp_path / name)
    g = np.linspace(0, 1, 2)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")
    (folder / "x.cube").write_text(cube_text(np.stack([r, gg, b], -1), "identity"), encoding="ascii")
    run = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=16x16:d=0.04", "-vf",
                          f"lut3d=file={filter_path(folder / 'x.cube')}", "-frames:v", "1", "-f", "null", "-"],
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stderr

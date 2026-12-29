# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The scene code with a stand-in for Blender (0.1.4, audit finding 16): CI has no Blender, so without this the
cache, the lock, the encode and every way a render fails were tested only on a machine that has it."""
import os
import sys
from pathlib import Path

import pytest

import niveuler as nl
from niveuler import _probe, integrations, scene

from .conftest import needs_ffmpeg

pytestmark = needs_ffmpeg


@pytest.fixture
def fake(tmp_path, monkeypatch):
    """NIVEULER_BLENDER pointed at tests/fake_blender.py, through a launcher this system can run."""
    script = Path(__file__).parent / "fake_blender.py"
    if os.name == "nt":
        exe = tmp_path / "blender.bat"
        exe.write_text(f'@"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
    else:
        exe = tmp_path / "blender"
        exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        exe.chmod(0o755)
    calls = tmp_path / "calls.txt"
    monkeypatch.setenv("NIVEULER_BLENDER", str(exe))
    monkeypatch.setenv("FAKE_BLENDER_CALLS", str(calls))
    monkeypatch.delenv("FAKE_BLENDER_MODE", raising=False)
    assert integrations.blender_path() == str(exe)
    return calls


def _count(calls: Path) -> int:
    return len(calls.read_text(encoding="utf-8").splitlines()) if calls.exists() else 0


def _stream(clip):
    return next(s for s in _probe.ffprobe(clip)["streams"] if s["codec_type"] == "video")


def test_a_title_renders_once_into_a_transparent_clip_then_comes_from_the_cache(fake):
    s = nl.scene.title("Gothic", size=(320, 180), seconds=1, samples=1)
    assert "Blender 9.9.9 found" in str(s)
    clip = s.render()
    v = _stream(clip)
    assert (v["width"], v["height"]) == (320, 180) and v["pix_fmt"].startswith("yuva")
    assert int(v.get("nb_frames") or 25) == 25
    assert s.render() == clip and _count(fake) == 1                   # the same recipe: read from the cache
    nl.scene.title("Gothic", size=(320, 180), seconds=2, samples=1).render()
    assert _count(fake) == 2                                          # a changed recipe renders again


def test_drawings_and_carvings_render_opaque(fake, tmp_path):
    for s in (nl.scene.drawing(nl.example("photo"), seconds=1, draw=0.5, reveal=0.3, size=(320, 180), samples=1),
              nl.scene.carved(["Gothic"], seconds=1, size=(320, 180), samples=1)):
        v = _stream(s.render())
        assert not v["pix_fmt"].startswith("yuva") and v.get("color_primaries") == "bt709"
    assert _count(fake) == 2


@pytest.mark.parametrize("mode, said", [("fail", "could not render the scene (exit 1)"),
                                        ("silent", "could not render the scene (exit 0)"),
                                        ("short", "wrote 24 frames, expected 25")])
def test_a_render_that_goes_wrong_says_how_and_leaves_nothing(fake, monkeypatch, mode, said):
    monkeypatch.setenv("FAKE_BLENDER_MODE", mode)
    s = nl.scene.title("Gothic", size=(320, 180), seconds=1, samples=1)
    with pytest.raises(scene.SceneError, match=said.replace("(", r"\(").replace(")", r"\)")):
        s.render()
    root = nl.cache.root() / "scenes"
    assert not list(root.glob("*.mov")) and not list(root.glob("*.part"))   # no half-made clip, no leftovers
    if mode == "fail":
        with pytest.raises(scene.SceneError, match="told to fail"):    # Blender's own words reach the person
            s.render()


def test_a_too_old_blender_is_refused(fake, tmp_path, monkeypatch):
    old = tmp_path / ("old.bat" if os.name == "nt" else "old")
    old.write_text("@echo Blender 3.6.0\r\n" if os.name == "nt" else "#!/bin/sh\necho Blender 3.6.0\n",
                   encoding="utf-8")
    old.chmod(0o755)
    monkeypatch.setenv("NIVEULER_BLENDER", str(old))
    with pytest.raises(scene.SceneError, match="too old"):
        nl.scene.title("Gothic", size=(320, 180), seconds=1, samples=1).render()


# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The scene code with a stand-in for Blender (0.1.4, audit finding 16): CI has no Blender, so without this the
cache, the lock, the encode and every way a render fails were tested only on a machine that has it."""
import os
import sys
import time
from pathlib import Path

import pytest

import niveuler as nl
from niveuler import _blender_run, _probe, integrations, scene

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



def test_a_slow_but_steady_render_is_never_stopped(fake, monkeypatch):
    """0.1.5: no total time limit by default, so a weak GPU (an Iris Xe at 18 s a frame) or a machine pausing for heat
    finishes; the old budget, guessed from a fast GPU, stopped a healthy render on the Lenovo."""
    monkeypatch.setenv("FAKE_BLENDER_MODE", "slow")
    monkeypatch.setattr(_blender_run, "STALL_S", 1.0)                  # 25 frames take 2.5 s: longer than the window
    clip = nl.scene.title("Gothic", size=(320, 180), seconds=1, samples=1).render()
    assert int(_stream(clip).get("nb_frames") or 25) == 25


def test_a_hung_render_is_stopped_with_the_fix_and_leaves_nothing(fake, monkeypatch):
    monkeypatch.setenv("FAKE_BLENDER_MODE", "stall")
    monkeypatch.setattr(_blender_run, "STALL_S", 1.5)
    t = time.time()
    # the seconds are how long it really waited, more than STALL_S on a busy CI runner
    with pytest.raises(scene.SceneError, match=r"no new frame for \d+ s after frame 2 of 25.*graphics driver"):
        nl.scene.title("Gothic", size=(320, 180), seconds=1, samples=1).render()
    assert time.time() - t < 60                                 # stopped by the watchdog, not by the 3600 s sleep
    root = nl.cache.root() / "scenes"
    assert not list(root.glob("*.mov")) and not list(root.glob("*.part"))


def test_timeout_is_an_opt_in_cap_that_says_how_far_it_got(fake, monkeypatch):
    monkeypatch.setenv("FAKE_BLENDER_MODE", "slow")
    with pytest.raises(scene.SceneError, match=r"timeout=1 .* frame \d+ of 25.*leave timeout out"):
        nl.scene.title("Gothic", size=(320, 180), seconds=1, samples=1).render(timeout=1)


def test_the_gpu_backend_can_be_chosen_for_blender(fake, monkeypatch):
    """0.1.5, from the Lenovo: choosing Blender's backend (Vulkan or OpenGL) needed a hand-made wrapper script."""
    monkeypatch.setenv("NIVEULER_BLENDER_GPU", "vulkan")
    nl.scene.title("Gothic", size=(320, 180), seconds=1, samples=1).render()
    assert "gpu=vulkan" in fake.read_text(encoding="utf-8")
    monkeypatch.setenv("NIVEULER_BLENDER_GPU", "directx")
    with pytest.raises(scene.SceneError, match="NIVEULER_BLENDER_GPU.*vulkan, opengl or metal"):
        nl.scene.title("Gothic 2", size=(320, 180), seconds=1, samples=1).render()


def test_a_long_render_shows_its_frames_and_time_left(fake, monkeypatch, capsys):
    """0.1.5, from the Lenovo: an hour-long carving showed nothing until it ended."""
    monkeypatch.setenv("NIVEULER_PROGRESS", "1")
    monkeypatch.setenv("FAKE_BLENDER_MODE", "slow")
    nl.scene.title("Gothic", size=(320, 180), seconds=1, samples=1).render()
    err = capsys.readouterr().err
    assert "Blender" in err and "frame" in err and "/25" in err

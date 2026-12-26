# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import numpy as np
import pytest

from niveuler import audio, effects, integrations
from niveuler.plan import PlanRefused

from .conftest import needs_ffmpeg

needs_blender = pytest.mark.skipif(integrations.blender_path() is None, reason="Blender not installed")
pytestmark = [needs_ffmpeg, needs_blender]


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    import subprocess
    p = tmp_path_factory.mktemp("fx") / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=192x108:r=12:d=3", "-f", "lavfi",
                    "-i", "sine=f=440:d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(p)],
                   check=True)
    return p


@pytest.fixture(scope="module")
def leak(clip):
    return effects.render("leak", 1.0, like=clip, samples=4)


def test_render_is_light_on_black_and_cached(leak, clip):
    assert len(leak.frames) == 12 and (leak.recipe["w"], leak.recipe["h"]) == (192, 108)
    assert leak.frame(0).mean() < 0.01            # starts dark
    mid = leak.frame(6)
    assert mid.mean() > 0.01 and (mid.max(2) > 0.99).mean() < 0.01  # light, and almost nothing clips



def test_same_recipe_renders_once(clip):
    first = effects.render("glint", 0.5, like=clip, samples=4)   # each test has its own private cache
    again = effects.render("glint", 0.5, like=clip, samples=4)
    assert not first.cached and again.cached and again.folder == first.folder
    other = effects.render("glint", 0.5, like=clip, samples=4, angle=45)
    assert not other.cached and other.folder != first.folder


def test_unknown_effect_and_parameter_are_explained():
    with pytest.raises(ValueError, match="choose from"):
        effects.render("explosion", 1.0, size=(64, 36))
    with pytest.raises(ValueError, match="takes"):
        effects.render("glint", 1.0, size=(64, 36), colour="#fff")


def test_overlay_adds_light_only_where_and_when(leak, clip, tmp_path):
    p = effects.overlay_plan(clip, leak, tmp_path / "out.mov", at_s=1.0)
    assert not (tmp_path / "out.mov").exists()     # a plan writes nothing
    p.apply()
    assert p.check.ok, str(p.check)
    assert all(i["added"] > 0.005 for i in p.check.inside)
    assert audio.read(tmp_path / "out.mov").shape[0] > 0   # the sound came along


def test_overlay_refuses_a_stretched_shape_and_originals(leak, clip, tmp_path):
    from PIL import Image
    sq = tmp_path / "square.png"
    Image.fromarray((np.random.default_rng(0).random((100, 100, 3)) * 255).astype(np.uint8)).save(sq)
    with pytest.raises(ValueError, match="stretched"):
        effects.overlay_plan(sq, leak, tmp_path / "x.png")
    import niveuler as nl
    nl.scan(clip.parent, probe=False)
    with pytest.raises(PlanRefused):
        effects.overlay_plan(clip, leak, clip.parent / "into_originals.mov").apply()


def test_glint_on_a_still_gives_a_still(tmp_path):
    from PIL import Image
    src = tmp_path / "photo.jpg"
    Image.fromarray(np.full((90, 120, 3), 60, np.uint8)).save(src)
    g = effects.render("glint", 0.5, like=src, fps=12, samples=4)
    p = effects.overlay_plan(src, g, tmp_path / "glint.png").apply()
    assert p.check.ok
    from niveuler import _decode
    a = _decode.image(tmp_path / "glint.png")
    assert a.shape[:2] == (90, 120) and a.max() > 0.5   # a bright point on a dark grey photo

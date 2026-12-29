# SPDX-License-Identifier: MPL-2.0
"""3D scenes (0.1.4): the recipe is checked without Blender; one small render when Blender is here."""
import subprocess

import numpy as np
import pytest

import niveuler as nl
from niveuler import integrations, scene

from .conftest import needs_ffmpeg

needs_blender = pytest.mark.skipif(integrations.blender_path() is None, reason="Blender not installed")


def _font():
    face = nl.fonts.cover("Gothic")
    if face is None:
        pytest.skip("no font here covers Latin")
    return face.path


def test_a_title_is_a_readable_recipe():
    s = scene.title("Gothic", font=_font(), stone="basalt", light="noon", seconds=2, size=(320, 180))
    d = s.to_dict()
    assert d["recipe"]["frames"] == 50 and d["recipe"]["stone"] == "basalt"
    assert "Deccan basalt" in str(s) and "camera: 50 mm" in str(s) and "transparent" in str(s)
    assert s.key() == scene.title("Gothic", font=_font(), stone="basalt", light="noon", seconds=2,
                                  size=(320, 180)).key()
    assert s.key() != scene.title("Gothic", font=_font(), stone="marble", light="noon", seconds=2,
                                  size=(320, 180)).key()


@pytest.mark.parametrize("kw, words", [
    ({"stone": "granite"}, "stone is one of"),
    ({"light": "dusk"}, "light is one of"),
    ({"size": (321, 180)}, "even"),
    ({"width": 2.0}, "width must be"),
    ({"seconds": 0}, "seconds must be"),
])
def test_bad_recipes_are_refused(kw, words):
    with pytest.raises(ValueError, match=words):
        scene.title("Gothic", font=_font(), **kw)


def test_scripts_blender_cannot_shape_are_refused_with_the_way_to_set_them():
    with pytest.raises(ValueError, match=r"Devanagari.*tl\.title"):
        scene.title("मुंबई")
    with pytest.raises(ValueError, match="needs words"):
        scene.title("  ")


@needs_ffmpeg
@needs_blender
def test_a_title_renders_with_alpha_and_is_cached():
    s = scene.title("Go", font=_font(), seconds=0.2, size=(160, 90), samples=4)
    clip = s.render()
    assert s.render() == clip                                    # the same recipe is read from the cache
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "rgba", "-"], capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(90, 160, 4)[..., 3]
    assert a.min() == 0 and a.max() > 200                         # transparent round solid letters
    tl = nl.Timeline(size=(160, 90), fps=25).add(nl.example("photo"), seconds=1)
    tl.layer(clip, 0.0, 0.2)
    assert tl.layers[0].seconds == pytest.approx(0.2)

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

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


@needs_blender
@pytest.mark.parametrize("y", [0.3, 0.7])
def test_a_title_stands_where_y_puts_it(y):
    # the camera aimed at the words, so y never moved them: the opening of the Indo-Gothic film sat dead centre
    s = scene.title("Go", font=_font(), seconds=0.08, size=(160, 90), samples=1, y=y, push=0.0, around=0.0)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(s.render()), "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "rgba", "-"], capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(90, 160, 4)[..., 3].astype(float)
    middle = (a.sum(axis=1) * np.arange(90)).sum() / a.sum() / 89
    assert abs(middle - y) < 0.08


# ---------------------------------------------------------------- drawings that become photographs
from PIL import Image, ImageDraw  # noqa: E402

from niveuler import _trace  # noqa: E402


def _city(path, size=(320, 180), sky=True):
    """A sky above a dark block with one tall tower at x = 70%, as a test skyline."""
    im = Image.new("RGB", size, (150, 190, 230) if sky else (30, 30, 30))
    d = ImageDraw.Draw(im)
    w, h = size
    d.rectangle([0, int(h * 0.6), w, h], fill=(60, 50, 40))
    d.rectangle([int(w * 0.66), int(h * 0.15), int(w * 0.74), h], fill=(80, 60, 40))
    d.rectangle([int(w * 0.2), int(h * 0.45), int(w * 0.35), h], fill=(90, 70, 50))
    im.save(path)
    return path


def test_the_skyline_rises_at_the_tower(tmp_path):
    sky = _trace.skyline(_city(tmp_path / "c.png"))
    assert sky is not None
    top = min(sky, key=lambda p: p[1])
    assert 0.64 <= top[0] <= 0.76 and top[1] < 0.25                  # the highest point is the tower's top
    xs, ys = zip(*sky)
    assert 0.55 <= np.interp(0.5, xs, ys) <= 0.66                   # the roofline between, at 60%
    assert _trace.skyline(_city(tmp_path / "n.png", sky=False)) is None   # no sky along the top: none


def test_strokes_trace_outlines_and_one_line_never_lifts(tmp_path):
    st = _trace.strokes(_city(tmp_path / "c.png"), detail=0.5)
    assert st and all(len(s) >= 2 for s in st)
    assert all(0 <= x <= 1 and 0 <= y <= 1 for s in st for x, y in s)
    lengths = [sum(np.hypot(*(np.diff(np.array(s), axis=0) * [319, 179]).T)) for s in st]   # in pixels
    assert lengths == sorted(lengths, reverse=True)                  # the longest outlines first
    one = _trace.one_line(st)
    assert sum(1 for *_, w in one if w == 1.0) == sum(len(s) for s in st[:90])   # every stroke point, in one line
    thin = [p for p in one if p[2] < 1]
    assert len(thin) % 2 == 0 and all(p[2] == 0.25 for p in thin)  # long joins drawn thin, each as a pair
    assert _trace.one_line([]) == []


def test_a_drawing_is_a_readable_recipe(tmp_path):
    p = _city(tmp_path / "c.png")
    s = scene.drawing(p, style="silhouette", seconds=10, size=(320, 180))
    d = s.to_dict()["recipe"]
    assert d["kind"] == "drawing" and d["fit"] == "cover" and d["fill"] and d["frames"] == 250
    assert "silhouette" in str(s) and "the photograph through it" in str(s) and "opaque" in str(s)
    assert s.key() != scene.drawing(p, style="lines", seconds=10, size=(320, 180)).key()
    tall = Image.new("RGB", (120, 300), (150, 190, 230))
    ImageDraw.Draw(tall).rectangle([30, 100, 90, 300], fill=(60, 50, 40))
    tall.save(tmp_path / "tall.png")
    t = scene.drawing(tmp_path / "tall.png", style="lines", size=(320, 180))
    r = t.recipe
    assert r["fit"] == "contain"                                     # a portrait picture sits on the sheet
    xs = [x for g in r["groups"] for s in g["lines"] for x, _ in s]
    assert xs and min(xs) > 0.3 and max(xs) < 0.7                    # its lines stay on the picture, not the paper


@pytest.mark.parametrize("kw, words", [
    ({"style": "watercolour"}, "style is one of"),
    ({"fit": "stretch"}, "fit is"),
    ({"seconds": 4, "draw": 5}, "more than the"),
    ({"ink": "black"}, "'#rrggbb'"),
    ({"detail": 2}, "detail must be"),
])
def test_bad_drawings_are_refused(tmp_path, kw, words):
    with pytest.raises(ValueError, match=words):
        scene.drawing(_city(tmp_path / "c.png"), **kw)


def test_a_silhouette_needs_a_sky_and_a_drawing_a_picture(tmp_path):
    with pytest.raises(ValueError, match="no sky along the top"):
        scene.drawing(_city(tmp_path / "n.png", sky=False), style="silhouette")
    with pytest.raises(FileNotFoundError):
        scene.drawing(tmp_path / "missing.jpg")


@needs_blender
@needs_ffmpeg
def test_a_drawing_renders_paper_first_and_the_photograph_last(tmp_path):
    p = _city(tmp_path / "c.png", size=(320, 180))
    s = scene.drawing(p, style="silhouette", seconds=2.4, draw=0.8, reveal=0.6, size=(64, 36), fps=10,
                      push=0.0, samples=1)
    clip = s.render()
    assert clip.exists() and s.render() == clip                     # cached

    def frame(t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(clip), "-frames:v", "1", "-f",
                              "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        return np.frombuffer(raw, np.uint8).reshape(36, 64, 3).astype(float)
    first, last = frame(0.0), frame(2.2)
    assert np.abs(first - np.array([238, 229, 211])).mean() < 12      # plain paper before anything is drawn
    photo = np.asarray(Image.open(p).convert("RGB").resize((64, 36)), float)
    assert np.abs(last - photo).mean() < 18                          # the photograph at the end


@needs_blender
@needs_ffmpeg
def test_a_drawn_photograph_keeps_its_tones_in_a_cut(tmp_path):
    # tagged with the sRGB curve, the clip was converted on its way into the film: 14 levels lighter, 13% flatter
    steps = np.repeat(np.repeat(np.arange(8, dtype=np.uint8)[None, :] * 36, 90, 0), 40, 1)
    p = tmp_path / "steps.png"
    Image.fromarray(np.stack([steps] * 3, -1)).save(p)
    s = scene.drawing(p, style="lines", size=(320, 90), fps=10, seconds=1.6, draw=0.4, reveal=0.2, push=0.0,
                      samples=1, fit="cover")
    out = tmp_path / "cut.mp4"
    nl.Timeline(size=(320, 90), fps=10).add(s.render(), seconds=1.6, sound=False).plan(out).apply()
    raw = subprocess.run(["ffmpeg", "-v", "error", "-sseof", "-0.2", "-i", str(out), "-frames:v", "1", "-f",
                          "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    got = np.frombuffer(raw, np.uint8).reshape(90, 320)[45, 20::40].astype(float)
    assert np.abs(got - np.arange(8) * 36).max() < 6

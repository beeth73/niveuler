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

from .conftest import needs_ffmpeg, needs_shaping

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


def _clear_frame_with_words(path, box, size=(320, 180), seconds=2.0):
    """A clip like a 3D title from Blender: clear everywhere but a box of opaque 'lettering'."""
    import subprocess

    from PIL import Image
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    im.paste((200, 180, 150, 255), box)
    png = path.with_suffix(".png")
    im.save(png)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(png), "-t", str(seconds), "-c:v", "prores_ks",
                    "-profile:v", "4444", "-pix_fmt", "yuva444p10le", str(path)], check=True)
    return path


@needs_ffmpeg
@needs_shaping
def test_a_title_across_a_3d_titles_lettering_is_a_problem(tmp_path):
    # Indo-Gothic film, 0.1.4: the Marathi line was printed across the stone title, and the review said only
    # "check it still reads", since a Blender clip's box is the whole frame
    words = _clear_frame_with_words(tmp_path / "stone.mov", (40, 70, 280, 110))
    tl = nl.Timeline(size=(320, 180), fps=25).add(nl.example("photo"), seconds=4)
    tl.layer(words, 0.0, 2.0, name="the stone title")
    tl.title("इंडो-गॉथिक मुंबई", at=0.5, seconds=1.0, position="center")
    r = tl.review()
    assert any(r.issues.kind == "title over lettering"), r.issues
    high = _clear_frame_with_words(tmp_path / "high.mov", (40, 4, 280, 30))
    tl.layers[0].source = str(high)                             # words along the top, clear of the title: nothing
    tl.titles[0].options["position"] = "lower-third"
    assert not any(tl.review().issues.kind == "title over lettering")
    assert not any(getattr(n, "kind", "") == "layer.over_title" for n in nl._layers.placement_notes(tl, (320, 180)))


def _deva():
    face = nl.fonts.cover("मुंबई")
    if face is None:
        pytest.skip("no font here covers Devanagari")
    return face.path


@needs_shaping
def test_a_carved_title_is_a_readable_recipe_and_carves_every_script():
    # the 3D title could not set Marathi (Blender does not shape it); carving sets it in niveuler first
    s = scene.carved(["Gothic", "मुंबई"], font=[_font(), _deva()], seconds=2, size=(320, 180))
    d = s.to_dict()
    assert d["recipe"]["kind"] == "carved" and d["recipe"]["frames"] == 50 and "relief" not in str(d["key"])
    assert "carved in sandstone" in str(s) and "'मुंबई'" in str(s) and "opaque" in str(s)
    from PIL import Image
    h = np.asarray(Image.open(s.recipe["relief"]), np.float32) / 65535
    assert h.shape == (216, 384)                                       # past the frame, for the camera's push
    rows = np.nonzero((h < 0.6).any(axis=1))[0]                        # the cut: two lines of words, a gap between
    gaps = np.nonzero(np.diff(rows) > 3)[0]
    assert len(gaps) >= 1 and h.min() < 0.35 and np.median(h) > 0.99   # cut deep in places, the face left whole
    # (0.35: the deepest cut is 0.22 on Linux's faces, 0.31 on Windows' fallback fonts; an uncut face stays at 1.0)
    same = scene.carved(["Gothic", "मुंबई"], font=[_font(), _deva()], seconds=2, size=(320, 180))
    assert same.key("5.3") == s.key("5.3") != scene.carved("Gothic", font=_font(), size=(320, 180)).key("5.3")


@pytest.mark.parametrize("kw", [{"lines": []}, {"lines": ["a"] * 5}, {"lines": "  "}, {"stone": "gilt"},
                                {"light": "dusk"}, {"depth": 0.5}, {"second": 0}, {"size": (321, 180)},
                                {"font": ["x.ttf", "y.ttf"]}])
def test_bad_carvings_are_refused(kw):
    kw = dict(kw)
    lines = kw.pop("lines", "Gothic")
    kw.setdefault("font", _font())
    with pytest.raises(ValueError):
        scene.carved(lines, **kw)


@needs_blender
@needs_ffmpeg
def test_a_carving_renders_opaque_with_the_words_darker_than_the_face():
    s = scene.carved("Gothic", font=_font(), seconds=0.12, size=(320, 180), samples=4)
    out = s.render()
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt",
                          "gray", "pipe:1"], capture_output=True).stdout
    g = np.frombuffer(raw, np.uint8).reshape(180, 320).astype(float)
    assert "yuv422p10le" in subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=pix_fmt", "-of",
                                            "csv=p=0", str(out)], capture_output=True, text=True).stdout
    middle, edge = g[70:110, 60:260], np.concatenate([g[:30].ravel(), g[-30:].ravel()])
    assert middle.min() < np.median(edge) - 40 and np.median(edge) > 60   # the cut in shadow, the stone lit


def _lettering_notes(tl):
    return [n for n in nl._layers.placement_notes(tl, (320, 180)) if getattr(n, "kind", "") == "layer.under_title"]


@needs_ffmpeg
def test_the_lettering_check_reads_the_frame_that_is_shown(tmp_path):
    # found in review: the check read the clip at the layer's own time, not `offset` seconds into it. Here the
    # words are only in the clip's second half, and the layer starts 2 s into it
    import subprocess
    first = _clear_frame_with_words(tmp_path / "a.mov", (0, 0, 1, 1), seconds=2.0)
    second = _clear_frame_with_words(tmp_path / "b.mov", (40, 70, 280, 110), seconds=2.0)
    both = tmp_path / "both.mov"
    lst = tmp_path / "list.txt"
    lst.write_text(f"file '{first}'\nfile '{second}'\n")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                    str(both)], check=True)
    tl = nl.Timeline(size=(320, 180), fps=25).add(nl.example("photo"), seconds=4)
    tl.layer(both, 0.0, 2.0, offset=2.0, name="words late")
    tl.title("Indo-Gothic Bombay", at=0.5, seconds=1.0, position="center")
    assert _lettering_notes(tl)


@needs_ffmpeg
def test_the_lettering_check_follows_the_crop_and_ignores_a_clear_layer(tmp_path):
    # found in review: the alpha of the whole picture was spread over the cropped box, and a layer with nothing
    # drawn counted as drawn at its corner
    from PIL import Image
    left = tmp_path / "left.png"                                 # words in the left half only
    im = Image.new("RGBA", (320, 180), (0, 0, 0, 0))
    im.paste((200, 180, 150, 255), (10, 70, 150, 110))
    im.save(left)
    tl = nl.Timeline(size=(320, 180), fps=25).add(nl.example("photo"), seconds=4)
    tl.layer(left, 0.0, 2.0, crop=[0.5, 0, 0, 0], name="cropped away")   # the words are cropped off
    tl.title("Indo-Gothic Bombay", at=0.5, seconds=1.0, position="center")
    assert not _lettering_notes(tl)
    clear = tmp_path / "clear.png"
    Image.new("RGBA", (320, 180), (0, 0, 0, 0)).save(clear)
    tl.layers[0].source, tl.layers[0].crop = str(clear), [0, 0, 0, 0]
    tl.layers[0].scale, tl.layers[0].x, tl.layers[0].y = 0.2, 0.45, 0.45   # its corner inside the title's box
    assert not _lettering_notes(tl)


def test_a_small_turned_photo_is_measured_upright(tmp_path):
    # found in review: a photo small enough to pass through untouched was measured before its EXIF turn, so a
    # portrait (stored on its side) was taken for a landscape and cropped to cover the frame
    import numpy as np
    from PIL import Image, ImageDraw
    a = (np.random.default_rng(1).random((100, 200, 3)) * 80 + 100).astype(np.uint8)
    im = Image.fromarray(a)
    d = ImageDraw.Draw(im)
    for i in range(6):
        d.line((i * 40, 0, i * 40, 100), fill=(10, 10, 10), width=4)
    ex = im.getexif()
    ex[274] = 6                                                  # turn 90 degrees: shown 100 wide, 200 high
    im.save(tmp_path / "turned.jpg", exif=ex, quality=95)
    assert scene.drawing(tmp_path / "turned.jpg", seconds=12, size=(320, 180)).to_dict()["recipe"]["fit"] == "contain"
    from niveuler import _render
    with Image.open(_render._fitted_still(tmp_path / "turned.jpg", 400, 224, "contain")) as f:
        assert f.size == (100, 200)


def test_a_title_in_one_face_of_a_collection_gives_blender_that_face():
    # found in review: Blender loads the first face of a .ttc, so title(bold=True) in a collection rendered the
    # regular face. The chosen face is now given to Blender as a font of its own
    from pathlib import Path

    from fontTools.ttLib import TTFont
    ttc = Path("/System/Library/Fonts/Helvetica.ttc")
    if not ttc.is_file():
        pytest.skip("no Helvetica collection here")
    bold, plain = (scene.title("Bombay", font=str(ttc), bold=b, seconds=1, size=(320, 180)) for b in (True, False))
    rb, rp = bold.to_dict()["recipe"], plain.to_dict()["recipe"]
    assert Path(rb["font"]).suffix == ".ttf" and rb["font"] != rp["font"]
    assert "Bold" in TTFont(rb["font"])["name"].getDebugName(2)
    assert bold.to_dict()["key"] != plain.to_dict()["key"]


@pytest.mark.parametrize("light", ["morning", "noon"])
def test_a_still_light_on_carved_stone_stays_still(light):
    # found in review: the carving's sinking sun was applied to every light, so "noon" moved from 16 to 60 degrees
    s = scene.carved(["Gothic"], font=[_font()], seconds=2, size=(320, 180), light=light)
    li = s.to_dict()["recipe"]["light"]
    assert li["from"] == li["to"] == list(scene.LIGHTS[light]["from"])


def _big_photo(path):
    from PIL import Image
    rng = np.random.default_rng(3)
    Image.fromarray(rng.integers(0, 255, (900, 1600, 3), dtype=np.uint8)).save(path, quality=90)
    return path


def test_many_renders_shrinking_one_photo_at_once_all_get_the_shrunk_one(tmp_path):
    # they shared one temporary name, so one render's rename took another's file from under it and that render
    # quietly used the full-size original instead: the same film could come out a shade different (0.1.5.1)
    from concurrent.futures import ThreadPoolExecutor

    from niveuler import _render
    src = _big_photo(tmp_path / "big.jpg")
    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(lambda _: _render._fitted_still(src, 320, 180, "contain"), range(16)))
    assert all(g != src for g in got)
    assert len({g.read_bytes() for g in got}) == 1
    assert not list(got[0].parent.glob("*.part*"))


def test_a_photo_whose_rename_fails_is_still_shrunk(tmp_path, monkeypatch):
    # Windows: a virus scanner or the indexer holding the new file made the rename fail, and the film then used the
    # full-size original, scaled by FFmpeg instead of Pillow (0.1.5.1)
    from PIL import Image

    from niveuler import _render, config
    src = _big_photo(tmp_path / "big.jpg")
    def busy(a, b):
        raise PermissionError(13, "in use")
    monkeypatch.setattr(config.os, "replace", busy)
    monkeypatch.setattr("time.sleep", lambda s: None)
    got = _render._fitted_still(src, 320, 180, "contain")
    assert got != src
    with Image.open(got) as f:
        assert f.size == (320, 180)


def test_a_cache_file_another_render_put_in_place_is_used(tmp_path, monkeypatch):
    from niveuler import config
    out, tmp = tmp_path / "a.png", tmp_path / ".a.x.part.png"
    out.write_bytes(b"theirs")
    tmp.write_bytes(b"mine")
    def busy(a, b):
        raise PermissionError(13, "in use")
    monkeypatch.setattr(config.os, "replace", busy)
    monkeypatch.setattr("time.sleep", lambda s: None)
    assert config.settle(tmp, out) == out and not tmp.exists() and out.read_bytes() == b"theirs"

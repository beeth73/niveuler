# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Stages (0.1.5, experimental): the recipe is plain data, built and checked in Python without Blender."""
import ast
import math
import re
from pathlib import Path

import pytest

import niveuler as nl
from niveuler import _stage, scene
from niveuler._stage import Stage, StageError, describe


def _st(**kw):
    kw.setdefault("seconds", 2)
    kw.setdefault("size", (320, 180))
    return nl.scene.stage(**kw)


def _with_camera(**kw):
    st = _st(**kw)
    st.camera([(0, (0, 0, 30)), (40, (0, -18, 4))])
    return st


def _ops(st, name):
    return [op for op in st.recipe["ops"] if op["op"] == name]


# --- exposure and the stage itself ---

def test_stage_is_exposed_on_nl_scene():
    assert nl.scene.stage is _stage.stage
    assert nl.scene.Stage is Stage and nl.scene.StageError is StageError
    assert issubclass(StageError, ValueError)
    assert scene.SCRIPTS["stage"].name == "_blender_stage.py"


def test_a_new_stage_is_a_recipe_with_defaults():
    st = _st(background="#16222e")
    r = st.recipe
    assert r["kind"] == "stage" and (r["w"], r["h"]) == (320, 180)
    assert r["fps"] == 24.0 and r["frames"] == 48
    assert r["background"] == "#16222E"                   # colours are kept upper case
    assert r["look"] == "flat" and r["ease"] == "bezier" and r["motion_blur"] == 0.5
    assert r["samples"] == 16 and r["font"] is None and r["ops"] == []


def test_lit_stage_samples_more_and_samples_can_be_set():
    assert _st(look="lit").recipe["samples"] == 48
    assert _st(samples=7).recipe["samples"] == 7


def test_frames_round_and_never_fall_below_one():
    assert _st(seconds=1.7, fps=24).recipe["frames"] == 41
    assert _st(seconds=0.01, fps=24).recipe["frames"] == 1


# --- builders ---

def test_poly_recipe():
    st = _st()
    n = st.poly([(0, 0), (1, 0), (0, 1)], "#aabbcc", z=-3, alpha=0.5)
    assert n.kind == "poly" and n.id == 1 and repr(n) == "<stage poly 1>"
    assert st.recipe["ops"] == [{"op": "poly", "id": 1, "pts": [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]],
                                 "color": "#AABBCC", "z": -3.0, "alpha": 0.5, "parent": None}]


def test_rect_is_a_four_point_poly():
    st = _st()
    n = st.rect(-2, 0, 2, 6, "#1C3A2E", z=1)
    op = st.recipe["ops"][0]
    assert n.kind == "poly" and op["op"] == "poly"
    assert op["pts"] == [[-2.0, 0.0], [2.0, 0.0], [2.0, 6.0], [-2.0, 6.0]] and op["z"] == 1.0


def test_disc_is_a_circle_of_points_and_can_be_an_ellipse():
    st = _st()
    st.disc(1, 2, 3, "#F3E7C8", points=12)
    pts = st.recipe["ops"][0]["pts"]
    assert len(pts) == 12
    assert all(math.isclose(math.hypot(x - 1, y - 2), 3) for x, y in pts)
    st.disc(0, 0, 4, "#F3E7C8", ry=2, points=4)
    e = st.recipe["ops"][1]["pts"]
    assert e[0] == pytest.approx([4, 0]) and e[1] == pytest.approx([0, 2], abs=1e-9)
    assert len(_st().disc(0, 0, 1, "#FFFFFF").stage.recipe["ops"][0]["pts"]) == 48


def test_ring_recipe():
    st = _st()
    n = st.ring(1, 2, 3, 4, "#ffffff", z=-1, alpha=0.8)
    assert n.kind == "ring"
    assert st.recipe["ops"] == [{"op": "ring", "id": 1, "c": [1.0, 2.0], "r": [3.0, 4.0], "color": "#FFFFFF",
                                 "z": -1.0, "alpha": 0.8, "parent": None}]


def test_glow_recipe():
    st = _st()
    n = st.glow(-11, 19, 9, "#F3E7C8", z=-58.5, alpha=0.22)
    assert n.kind == "glow"
    assert st.recipe["ops"] == [{"op": "glow", "id": 1, "c": [-11.0, 19.0], "r": 9.0, "color": "#F3E7C8",
                                 "z": -58.5, "alpha": 0.22, "parent": None}]


def test_text_recipe_takes_the_stage_font_unless_given_one():
    st = _st(font="Stage.ttf")
    st.text("LONDON", 0, -1.2, -17.5, size=4.6, color="#EADBB8")
    st.text("PARIS", 1, 2, 3, size=2, color="#000000", alpha=0.5, spacing=1.2, align="left", font="Own.ttf")
    a, b = st.recipe["ops"]
    assert a == {"op": "text", "id": 1, "words": "LONDON", "at": [0.0, -1.2, -17.5], "size": 4.6,
                 "color": "#EADBB8", "alpha": 1.0, "spacing": 1.0, "align": "center", "font": "Stage.ttf",
                 "parent": None}
    assert b["font"] == "Own.ttf" and b["align"] == "left" and b["spacing"] == 1.2 and b["alpha"] == 0.5


def test_lamp_recipe():
    st = _st()
    n = st.lamp(1, 2, 3)
    assert n.kind == "lamp"
    assert st.recipe["ops"] == [{"op": "lamp", "id": 1, "at": [1.0, 2.0, 3.0], "color": "#FFE6B0", "watts": 300.0,
                                 "radius": 0.5, "parent": None}]


def test_group_recipe_and_parenting():
    st = _st()
    door = st.group(at=(0, -20, -12))
    inner = st.group(parent=door)
    st.rect(-2, 0, 2, 6, "#1C3A2E", parent=inner)
    st.lamp(0, 0, 1, parent=door)
    ops = st.recipe["ops"]
    assert ops[0] == {"op": "group", "id": 1, "at": [0.0, -20.0, -12.0], "parent": None}
    assert ops[1] == {"op": "group", "id": 2, "at": [0.0, 0.0, 0.0], "parent": 1}
    assert ops[2]["parent"] == 2 and ops[3]["parent"] == 1


def test_ids_count_up_across_kinds():
    st = _st()
    ids = [st.group().id, st.rect(0, 0, 1, 1, "#000000").id, st.glow(0, 0, 1, "#000000").id,
           st.text("A", 0, 0, 0, size=1, color="#000000").id]
    assert ids == [1, 2, 3, 4]


def test_camera_recipe():
    st = _st()
    cam = st.camera([(0, (0, 0, 30)), (40, (0, -18, 4))], lens=50)
    assert cam.kind == "camera"
    assert st.recipe["ops"] == [{"op": "camera", "id": 1, "lens": 50.0,
                                 "keys": [[0, [0.0, 0.0, 30.0]], [40, [0.0, -18.0, 4.0]]]}]


def test_shake_recipe():
    st = _with_camera()
    assert st.shake([24, 30], amount=0.5, length=6) is None
    assert _ops(st, "shake") == [{"op": "shake", "frames": [24, 30], "amount": 0.5, "length": 6}]


def test_key_recipe_and_chaining():
    st = _st()
    g = st.group()
    assert g.key("location", [(0, (0, 0, 0)), (10, (1, 2, 3))]) is g
    g.key("rotation", [(5, (0, 0, 90))]).key("scale", [(5, (2, 2, 2))])
    keys = _ops(st, "key")
    assert keys[0] == {"op": "key", "id": 1, "path": "location", "keys": [[0, [0.0, 0.0, 0.0]], [10, [1.0, 2.0, 3.0]]]}
    assert [k["path"] for k in keys] == ["location", "rotation", "scale"]


def test_fade_recipe():
    st = _st()
    n = st.rect(0, 0, 1, 1, "#000000")
    assert n.fade([(0, 0), (12, 1.0)]) is n
    assert _ops(st, "fade") == [{"op": "fade", "id": 1, "keys": [[0, 0.0], [12, 1.0]]}]
    for shape in (st.glow(0, 0, 1, "#000000"), st.ring(0, 0, 1, 2, "#000000"),
                  st.text("A", 0, 0, 0, size=1, color="#000000")):
        shape.fade([(0, 0.5)])
    assert len(_ops(st, "fade")) == 4


def test_lamps_can_be_keyed():
    st = _st()
    st.lamp(0, 0, 1).key("location", [(0, (0, 0, 1)), (10, (1, 0, 1))])
    assert _ops(st, "key")[0]["id"] == 1


# --- validation ---

@pytest.mark.parametrize("bad", ["16222E", "#16222", "#GGGGGG", "red", 0x16222E, None, "#16222E0"])
def test_bad_colours_are_refused(bad):
    with pytest.raises(StageError, match="colour like"):
        _st().rect(0, 0, 1, 1, bad)
    with pytest.raises(StageError, match="background must be a colour"):
        _st(background=bad)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
def test_non_finite_numbers_are_refused(bad):
    st = _st()
    with pytest.raises(StageError, match="z must be a finite number"):
        st.rect(0, 0, 1, 1, "#000000", z=bad)
    with pytest.raises(StageError, match="point must be a finite number"):
        st.poly([(0, 0), (bad, 0), (0, 1)], "#000000")
    with pytest.raises(StageError, match="r must be a finite number"):
        st.glow(0, 0, bad, "#000000")
    with pytest.raises(StageError, match="seconds must be a finite number"):
        _st(seconds=bad)


@pytest.mark.parametrize("bad", [True, False])
def test_a_bool_is_not_a_number(bad):
    st = _st()
    with pytest.raises(StageError, match="finite number"):
        st.rect(0, 0, 1, 1, "#000000", z=bad)
    with pytest.raises(StageError, match="finite number"):
        st.lamp(0, 0, 0, watts=bad)
    with pytest.raises(StageError, match="fps must be a finite number"):
        _st(fps=bad)


def test_strings_are_not_numbers():
    with pytest.raises(StageError, match="z must be a finite number, not '1'"):
        _st().rect(0, 0, 1, 1, "#000000", z="1")


@pytest.mark.parametrize("bad", [-0.01, 1.01, 2])
def test_alpha_out_of_range_is_refused(bad):
    st = _st()
    with pytest.raises(StageError, match="alpha must be between 0 and 1"):
        st.rect(0, 0, 1, 1, "#000000", alpha=bad)
    n = st.rect(0, 0, 1, 1, "#000000")
    with pytest.raises(StageError, match="alpha must be between 0 and 1"):
        n.fade([(0, bad)])


@pytest.mark.parametrize("bad", [1.0, 2.5, "3", True, None])
def test_frames_must_be_whole_numbers(bad):
    st = _st()
    g = st.group()
    with pytest.raises(StageError, match="frames are whole numbers"):
        g.key("location", [(bad, (0, 0, 0))])
    with pytest.raises(StageError, match="frames are whole numbers"):
        st.rect(0, 0, 1, 1, "#000000").fade([(bad, 1)])
    with pytest.raises(StageError, match="frames are whole numbers"):
        st.camera([(bad, (0, 0, 30))])


def test_frames_far_outside_the_stage_are_refused():
    st = _st()                                               # 48 frames: -48 to 96 allowed
    g = st.group()
    g.key("location", [(-48, (0, 0, 0)), (96, (0, 0, 0))])
    for bad in (-49, 97, 10_000):
        with pytest.raises(StageError, match=f"frame {bad} is far outside the stage's 48 frames"):
            g.key("location", [(bad, (0, 0, 0))])
    st.camera([(0, (0, 0, 30))])
    with pytest.raises(StageError, match="far outside"):
        st.shake([500])


def test_key_values_need_three_numbers_and_one_keyframe():
    g = _st().group()
    with pytest.raises(StageError, match="key value must be 3 numbers"):
        g.key("location", [(0, (0, 0))])
    with pytest.raises(StageError, match="at least one keyframe"):
        g.key("location", [])
    with pytest.raises(StageError, match="path must be one of location, rotation, scale"):
        g.key("position", [(0, (0, 0, 0))])


def test_parents_are_groups_shapes_or_the_camera():
    """Shapes may hang from shapes, and overlays from the camera (a slash that rides the lens); lamps parent nothing."""
    st = _st()
    shape = st.rect(0, 0, 1, 1, "#000000")
    cam = st.camera([(0, (0, 0, 30))])
    assert st.rect(0, 0, 1, 1, "#000000", parent=shape).stage is st
    assert st.rect(0, 0, 1, 1, "#000000", parent=cam).stage is st
    assert st.group(parent=shape).kind == "group"
    for bad in (1, "group", st.lamp(0, 0, 0), _st().group()):
        with pytest.raises(StageError, match=r"parent must be a group, shape or the camera of this stage"):
            st.rect(0, 0, 1, 1, "#000000", parent=bad)


def test_place_recolour_attach_and_haze():
    st = _st()
    g, r = st.group(), st.rect(0, 0, 1, 1, "#000000")
    r.place(location=(1, 2, 3), rotation=(0, 0, 90), scale=(2, 2, 1)).recolour("#ffffff").attach(g)
    op = st._op(r.id)
    assert op["color"] == "#FFFFFF" and op["parent"] == g.id
    assert st.recipe["ops"][-1] == {"op": "place", "id": r.id, "location": [1.0, 2.0, 3.0],
                                    "rotation": [0.0, 0.0, 90.0], "scale": [2.0, 2.0, 1.0]}
    with pytest.raises(StageError, match="place needs"):
        r.place()
    with pytest.raises(StageError, match="a group has no colour"):
        g.recolour("#000000")
    with pytest.raises(StageError, match="a group cannot hang from itself"):
        g.attach(g)
    h = st.haze(0, 0, 4, 2, "#DCE6EB", z=-3, alpha=0.3)
    assert st._op(h.id)["box"] == [0.0, 0.0, 4.0, 2.0]


def test_grain_and_vignette_reach_the_encode():
    st = _stage.Stage(seconds=1, grain=6, vignette=True)
    st.camera([(0, (0, 0, 10))])
    vf = st.scene()._encode()[1]
    assert vf.startswith("noise=alls=6:allf=t,vignette=PI/5.5,")
    with pytest.raises(StageError, match="grain is film grain strength"):
        _stage.Stage(seconds=1, grain=99)


@pytest.mark.parametrize("kind", ["group", "lamp", "camera"])
def test_groups_lamps_and_cameras_have_no_opacity(kind):
    st = _st()
    node = {"group": lambda: st.group(), "lamp": lambda: st.lamp(0, 0, 0),
            "camera": lambda: st.camera([(0, (0, 0, 30))])}[kind]()
    with pytest.raises(StageError, match=f"a {kind} has no opacity"):
        node.fade([(0, 1)])
    assert _ops(st, "fade") == []


def test_one_camera_per_stage():
    st = _with_camera()
    with pytest.raises(StageError, match="one camera"):
        st.camera([(0, (0, 0, 10))])
    assert len(_ops(st, "camera")) == 1


def test_shake_needs_the_camera_first():
    st = _st()
    with pytest.raises(StageError, match="add the camera before its shakes"):
        st.shake([10])
    assert st.recipe["ops"] == []


def test_scene_needs_a_camera():
    st = _st()
    st.rect(0, 0, 1, 1, "#000000")
    with pytest.raises(StageError, match=r"a stage needs a camera: st\.camera"):
        st.scene()
    with pytest.raises(StageError, match="needs a camera"):
        st.render()


@pytest.mark.parametrize("size", [(1919, 1080), (8, 8), (10000, 1080), (1920,), "1920x1080", None, (0, 0)])
def test_bad_sizes_are_refused(size):
    with pytest.raises(StageError, match="size must be two even numbers from 16 to 8192"):
        _st(size=size)


@pytest.mark.parametrize("fps", [0, 0.5, 121])
def test_bad_fps_is_refused(fps):
    with pytest.raises(StageError, match="fps must be between 1 and 120"):
        _st(fps=fps)


@pytest.mark.parametrize("seconds", [0, -1, 601])
def test_bad_seconds_are_refused(seconds):
    with pytest.raises(StageError, match="seconds must be above 0 and at most 600"):
        _st(seconds=seconds)


def test_bad_look_ease_and_motion_blur_are_refused():
    with pytest.raises(StageError, match="look must be one of flat, lit, lit-fast, not 'toon'"):
        _st(look="toon")
    with pytest.raises(StageError, match="ease must be one of bezier, linear, constant, not 'smooth'"):
        _st(ease="smooth")
    for mb in (-0.1, 1.5):
        with pytest.raises(StageError, match="motion_blur is the shutter"):
            _st(motion_blur=mb)
    with pytest.raises(StageError, match="motion_blur must be a finite number"):
        _st(motion_blur=float("nan"))


def test_shapes_need_three_points():
    st = _st()
    with pytest.raises(StageError, match="a shape needs 3 to 4096 points, not 2"):
        st.poly([(0, 0), (1, 1)], "#000000")
    with pytest.raises(StageError, match="not 0"):
        st.poly([], "#000000")
    with pytest.raises(StageError, match="points must be a whole number, 3 or more"):
        st.disc(0, 0, 1, "#000000", points=2)
    with pytest.raises(StageError, match=f"not {_stage.MAX_POINTS + 1}"):
        st.poly([(i, i % 2) for i in range(_stage.MAX_POINTS + 1)], "#000000")
    with pytest.raises(StageError, match="point must be 2 numbers"):
        st.poly([(0, 0, 0), (1, 0, 0), (0, 1, 0)], "#000000")


def test_ring_needs_its_inner_radius_inside_the_outer():
    st = _st()
    for r_in, r_out in ((2, 1), (1, 1), (-1, 2)):
        with pytest.raises(StageError, match="ring needs 0 <= r_in < r_out"):
            st.ring(0, 0, r_in, r_out, "#000000")


def test_text_needs_words_and_a_known_alignment():
    st = _st()
    for words in ("", "   ", None):
        with pytest.raises(StageError, match="text needs words"):
            st.text(words, 0, 0, 0, size=1, color="#000000")
    with pytest.raises(StageError, match="align is left, center or right"):
        st.text("A", 0, 0, 0, size=1, color="#000000", align="justify")


def test_group_position_needs_three_numbers():
    with pytest.raises(StageError, match="at must be 3 numbers"):
        _st().group(at=(0, 0))


def test_a_refused_call_adds_nothing():
    st = _st()
    with pytest.raises(StageError):
        st.rect(0, 0, 1, 1, "#000000", alpha=3)
    with pytest.raises(StageError):
        st.glow(0, 0, 1, "nope")
    assert st.recipe["ops"] == []


# --- maths and description ---

def test_frame_size_is_the_frame_at_a_distance():
    st = _st(size=(1920, 1080))
    w, h = st.frame_size(30)
    assert w == pytest.approx(36 * 30 / 35) and h == pytest.approx(w * 1080 / 1920)
    w50, h50 = st.frame_size(50, lens=50)
    assert w50 == pytest.approx(36.0) and h50 == pytest.approx(20.25)
    assert _st(size=(1080, 1920)).frame_size(10)[1] > _st(size=(1080, 1920)).frame_size(10)[0]
    with pytest.raises(StageError, match="distance must be a finite number"):
        st.frame_size(float("nan"))


def test_describe_counts_what_will_be_rendered():
    st = _with_camera(look="lit", motion_blur=0.25, background="#101010")
    st.rect(0, 0, 1, 1, "#000000")
    st.disc(0, 0, 1, "#000000")
    g = st.group()
    g.key("location", [(0, (0, 0, 0))])
    st.glow(0, 0, 1, "#000000")
    st.shake([10])
    lines = st.describe()
    assert lines[0] == "stage: 1 camera, 1 glow, 1 group, 1 key, 2 poly, 1 shake"
    assert lines[1].startswith("look: lit (ray-traced") and "background #101010" in lines[1]
    assert lines[1].endswith("motion blur 0.25")
    assert lines[2] == "film: opaque, 320x180 at 24 fps, 48 frames"
    assert str(st) == "\n".join(lines)
    assert describe(st.recipe) == lines


def test_an_empty_stage_says_so():
    assert _st().describe()[0] == "stage: empty"


# --- the Scene ---

def _built(color="#F3E7C8"):
    st = _with_camera()
    st.disc(-11, 19, 2.4, color, z=-58)
    st.text("LONDON", 0, -1.2, -17.5, size=4.6, color="#EADBB8")
    return st


def test_scene_is_a_niveuler_scene_with_a_stable_key():
    s = _built().scene()
    assert isinstance(s, scene.Scene) and s.recipe["kind"] == "stage"
    assert s.seconds == pytest.approx(2.0)
    k = s.key(blender_version="test")
    assert re.fullmatch(r"[0-9a-f]{32}", k)
    assert _built().scene().key(blender_version="test") == k
    assert s._describe() == _built().describe()


def test_scene_key_changes_with_the_recipe_and_the_blender():
    k = _built().scene().key(blender_version="test")
    assert _built("#F3E7C9").scene().key(blender_version="test") != k
    st = _built()
    st.shake([12])
    assert st.scene().key(blender_version="test") != k
    assert _built().scene().key(blender_version="other") != k


def test_stage_film_is_opaque_prores_422():
    enc = _built().scene()._encode()
    assert enc[enc.index("-c:v") + 1] == "prores_ks"
    assert enc[enc.index("-profile:v") + 1] == "3"
    assert enc[enc.index("-pix_fmt") + 1] == "yuv422p10le"
    assert "4444" not in enc and "yuva444p10le" not in enc


# --- the Blender side ---

_BLENDER = Path(scene.__file__).with_name("_blender_stage.py")
_BUILDER = Path(_stage.__file__)


def _emitted_ops() -> set[str]:
    """Every op name _stage.py can put in a recipe: {"op": "<name>"} literals and self._new("<name>", ...)."""
    tree = ast.parse(_BUILDER.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                if isinstance(k, ast.Constant) and k.value == "op" and isinstance(v, ast.Constant):
                    names.add(v.value)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("_new", "_shape")
                and node.args and isinstance(node.args[0], ast.Constant)):
            names.add(node.args[0].value)
    return names


def _handled_ops() -> set[str]:
    """Every op name _blender_stage.py compares against (k == "<name>")."""
    tree = ast.parse(_BLENDER.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == "k"
                and len(node.comparators) == 1 and isinstance(node.comparators[0], ast.Constant)):
            names.add(node.comparators[0].value)
    return names


def test_blender_script_compiles():
    compile(_BLENDER.read_text(encoding="utf-8"), str(_BLENDER), "exec")


def test_blender_script_handles_every_op_the_builder_emits():
    emitted = _emitted_ops()
    assert {"group", "poly", "ring", "glow", "text", "lamp", "camera", "key", "fade", "shake"} <= emitted
    assert emitted - _handled_ops() == set()


def test_a_full_stage_emits_only_handled_ops():
    st = _with_camera()
    g = st.group()
    st.rect(0, 0, 1, 1, "#000000", parent=g).fade([(0, 1)])
    st.disc(0, 0, 1, "#000000"); st.ring(0, 0, 1, 2, "#000000"); st.glow(0, 0, 1, "#000000")
    st.text("A", 0, 0, 0, size=1, color="#000000"); st.lamp(0, 0, 1)
    g.key("scale", [(0, (1, 1, 1))])
    st.shake([5])
    assert {op["op"] for op in st.recipe["ops"]} <= _handled_ops()


def test_review_fixes_refuse_bad_values():
    """Found in review (1 Jan 2027): each of these once slipped through to Blender."""
    st, other = _st(), _st()
    with pytest.raises(StageError, match="parent must be a group, shape or the camera of this stage"):
        st.rect(0, 0, 1, 1, "#000000", parent=other.group())
    with pytest.raises(StageError, match="alpha must be between 0 and 1"):
        st.glow(0, 0, 1, "#FFFFFF", alpha=3)
    with pytest.raises(StageError, match="r must be above zero"):
        st.glow(0, 0, 0, "#FFFFFF")
    with pytest.raises(StageError, match="size must be above zero"):
        st.text("A", 0, 0, 0, size=-1, color="#FFFFFF")
    with pytest.raises(StageError, match="points must be a whole number"):
        st.disc(0, 0, 1, "#000000", points=0)
    with pytest.raises(StageError, match="samples must be a whole number"):
        _st(samples=True)
    with pytest.raises(StageError, match="size must be two even numbers"):
        _st(size=(640.5, 360))
    with pytest.raises(StageError, match="a keyframe is"):
        st.group().key("location", [(0,)])
    with pytest.raises(StageError, match="give at least one keyframe"):
        st.rect(0, 0, 1, 1, "#000000").fade([])
    st.camera([(0, (0, 0, 10))])
    with pytest.raises(StageError, match="length is the kick's frames"):
        st.shake([3], length=0)
    with pytest.raises(StageError, match="amount must be zero or more"):
        st.shake([3], amount=-1)


def test_lit_fast_is_the_diorama_on_eevee():
    st = _stage.Stage(seconds=1, look="lit-fast")
    assert st.recipe["samples"] == 32
    assert "Eevee" in st.describe()[1]
    st.lamp(0, 0, 3, "#FFC56E")
    assert st.recipe["ops"][-1]["op"] == "lamp"

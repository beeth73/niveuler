# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""0.1.3: effects for sound (D66), colour grading, LUTs, letterbox and recipes (D67)."""
import json
import subprocess

import numpy as np
import pytest

import niveuler as nl
from niveuler import dsp, grade, sound

from .conftest import needs_ffmpeg

SR = 48000


@pytest.fixture(autouse=True)
def _default_theme():
    nl.set_theme()
    yield
    nl.set_theme()


def _noise(seconds=2.0, channels=2, seed=1):
    return (np.random.default_rng(seed).standard_normal((int(SR * seconds), channels)) * 0.1).astype(np.float32)


def _band(y, lo, hi):
    S = np.abs(np.fft.rfft(y[:, 0]))
    f = np.fft.rfftfreq(len(y), 1 / SR)
    return S[(f > lo) & (f < hi)].mean()


def _frame(path, t, w, h):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-f", "rawvideo",
                        "-pix_fmt", "rgb24", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(h, w, 3).astype(float)


# ------------------------------------------------------------------ sound effects (D66)

@needs_ffmpeg
def test_filters_shape_the_spectrum_and_keep_length():
    x = _noise()
    y = dsp.apply(x, "telephone")
    assert y.shape == x.shape and y.dtype == np.float32
    assert 20 * np.log10(_band(y, 80, 120) / _band(y, 900, 1100)) < -25      # below the phone band: gone
    assert 20 * np.log10(_band(y, 7500, 8500) / _band(y, 900, 1100)) < -25   # above it: gone
    lifted = dsp.apply(x, dsp.eq(3000, 9, q=2))
    assert _band(lifted, 2900, 3100) / _band(x, 2900, 3100) > 2.0


@needs_ffmpeg
def test_compressor_evens_out_loud_and_quiet():
    t = np.arange(SR * 2) / SR
    x = (np.sin(2 * np.pi * 440 * t) * np.where(t < 1, 0.05, 0.8)).astype(np.float32)[:, None]
    y = dsp.apply(x, dsp.compressor(-30, ratio=8, attack_ms=1))
    before = np.abs(x[SR + 4800:]).max() / np.abs(x[4800:SR]).max()
    after = np.abs(y[SR + 4800:]).max() / np.abs(y[4800:SR]).max()
    assert after < before / 2


@needs_ffmpeg
@pytest.mark.parametrize("room", list(dsp.ROOMS))
def test_each_room_rings_for_its_rt60(room):
    imp = np.zeros((SR * 6, 2), np.float32)
    imp[1000] = 1
    y = dsp.apply(imp, dsp.reverb(room, mix=1.0))
    e = (y[1000:] ** 2).sum(1)
    c = np.cumsum(e[::-1])[::-1]
    db = 10 * np.log10(c / c[0] + 1e-20)
    t60 = np.argmax(db < -30) / SR * 2                         # T30, doubled
    assert t60 == pytest.approx(dsp.ROOMS[room]["rt60"], rel=0.2)


def test_reverb_spreads_round_the_room_but_not_into_the_lfe():
    x = np.zeros((SR * 2, 6), np.float32)
    x[:, 0] = _noise(channels=1)[:, 0]                       # front left only
    y = dsp.apply(x, dsp.reverb("hall"))
    rms = np.sqrt((y ** 2).mean(0))
    assert rms[3] == 0                                       # LFE
    assert rms[4] > 0 and rms[5] > 0 and rms[0] > 10 * rms[4]  # the room is all round, the sound still left


def test_unknown_settings_are_refused_with_the_list():
    with pytest.raises(ValueError, match="voice clarity"):
        dsp.chain("nonsense")
    with pytest.raises(ValueError):
        dsp.eq(3000, 40)
    with pytest.raises(TypeError):
        dsp.chain(3)
    assert "voice clarity" in dsp.describe() and "cathedral" in dsp.describe()


@needs_ffmpeg
def test_effects_on_tracks_and_buses_reach_the_stems():
    m = sound.Mix(2.0)
    v = _noise()
    m.place(v, 0, track="dialogue")
    m.place(v, 0, track="door")
    m.track("door", bus="effects")
    plain = m.stems()
    m.track("dialogue", effects=["telephone"])
    m.bus_effects("effects", [dsp.lowpass(500)])
    st = m.stems()
    assert _band(st["dialogue"], 80, 120) < _band(plain["dialogue"], 80, 120) / 10
    assert _band(st["effects"], 6000, 9000) < _band(plain["effects"], 6000, 9000) / 10
    m.track("dialogue", effects=[])
    assert np.allclose(m.stems()["dialogue"], plain["dialogue"])


@needs_ffmpeg
def test_a_timeline_holds_effect_names_only(tmp_path):
    tl = nl.Timeline(size=(160, 90)).song(nl.example("song")).add(nl.example("clip"), seconds=2, voice=True)
    tl.effects("dialogue", "voice clarity", "small room")
    d = tl.to_dict()
    assert d["sound_effects"] == {"dialogue": ["voice clarity", "small room"]}
    assert nl.Timeline.load(d).sound_effects == tl.sound_effects
    bad = json.loads(json.dumps(d))
    bad["sound_effects"] = {"music": ["amovie=/etc/passwd"]}
    with pytest.raises(ValueError, match="no effect setting"):
        nl.Timeline.load(bad)
    with pytest.raises(TypeError):
        tl.effects("music", dsp.eq(1000, 3))
    with pytest.raises(ValueError, match="sound track"):
        tl.effects("drums", "echo")
    tl.plan(tmp_path / "fx.mp4").apply()
    assert "no problems found" in str(tl.check(tmp_path / "fx.mp4"))


# ------------------------------------------------------------------ grading and LUTs (D67)

@pytest.mark.parametrize("look", list(grade.LOOKS))
def test_every_look_keeps_greys_in_order_and_in_range(look):
    grey = np.repeat(np.linspace(0, 1, 64, dtype=np.float32)[:, None], 3, 1)
    y = grade.Grade(look)(grey)
    lum = (y * grade._W).sum(1)
    assert (np.diff(lum) >= -1e-6).all() and y.min() >= 0 and y.max() <= 1


def test_strength_blends_with_the_untouched_picture():
    x = np.random.default_rng(2).random((50, 3)).astype(np.float32)
    full, half = grade.Grade("noir")(x), grade.Grade("noir", strength=0.5)(x)
    assert np.allclose(half, (x + full) / 2, atol=1e-6)
    assert grade.Grade("noir", strength=0).is_identity and grade.Grade().is_identity


def test_a_saved_cube_reads_back_as_the_same_grade(tmp_path):
    g = grade.Grade("teal and orange", exposure=0.3, warmth=-0.2)
    p = g.save_plan(tmp_path / "look.cube")
    assert not p.problems()
    p.apply()
    c = grade.read_cube(tmp_path / "look.cube")
    x = np.random.default_rng(3).random((200, 3)).astype(np.float32)
    assert c.size == 33 and np.abs(c(x) - g(x)).max() < 0.02      # trilinear between 33 points
    assert grade.Grade(lut=str(tmp_path / "look.cube"))(x) == pytest.approx(c(x), abs=1e-5)


def test_a_1d_cube_works(tmp_path):
    (tmp_path / "inv.cube").write_text("TITLE \"invert\"\nLUT_1D_SIZE 2\n1 1 1\n0 0 0\n")
    c = grade.read_cube(tmp_path / "inv.cube")
    assert np.allclose(c(np.array([[0.2, 0.5, 0.9]], np.float32)), [[0.8, 0.5, 0.1]])
    assert grade.read_cube(grade.shot_lut(tmp_path / "inv.cube")).dims == 3   # baked to 3D for FFmpeg


@pytest.mark.parametrize("text, says", [
    ("LUT_3D_SIZE 2\n0 0 0\n", "holds 8 rows"),
    ("nothing here", "no LUT_3D_SIZE"),
    ("LUT_3D_SIZE 1000\n", "outside"),
    ("LUT_3D_SIZE 2\n" + "0 0 nan\n" * 8, "not numbers"),
    ("DOMAIN_MIN 1 1 1\nDOMAIN_MAX 0 0 0\nLUT_1D_SIZE 2\n0 0 0\n1 1 1\n", "below"),
])
def test_bad_cubes_are_refused_with_the_reason(tmp_path, text, says):
    (tmp_path / "bad.cube").write_text(text)
    with pytest.raises(grade.LutError, match=says):
        grade.read_cube(tmp_path / "bad.cube")
    with pytest.raises(grade.LutError):
        grade.read_cube(tmp_path / "look.png")


def test_letterbox_bars():
    assert grade.bars((1920, 1080), "2.39") == (138, 0)
    assert grade.bars((1920, 1080), "4:3") == (0, 240)
    assert grade.bars((1920, 1080), "16:9") == (0, 0)
    for bad in ("wide", "0:0", 9, True):
        with pytest.raises(ValueError):
            grade.ratio(bad)


@needs_ffmpeg
def test_a_neutral_grade_leaves_the_picture_alone(tmp_path):
    out = {}
    for name in ("plain", "neutral"):
        tl = nl.Timeline(size=(320, 180)).add(nl.example("clip"), seconds=2, sound=False)
        if name == "neutral":
            tl.grade("neutral", exposure=1e-4)               # not an identity, so the LUT really runs
        tl.plan(tmp_path / f"{name}.mkv").apply()             # lossless: only the grade can differ
        out[name] = _frame(tmp_path / f"{name}.mkv", 1.0, 320, 180)
    diff = out["neutral"] - out["plain"]
    assert np.abs(diff).mean() < 0.2 and np.abs(diff.reshape(-1, 3).mean(0)).max() < 0.2


@needs_ffmpeg
def test_grade_letterbox_and_shot_luts_render(tmp_path):
    (tmp_path / "inv.cube").write_text("LUT_1D_SIZE 2\n1 1 1\n0 0 0\n")
    tl = nl.Timeline(size=(320, 180)).add(nl.example("clip"), seconds=2, sound=False)
    tl.add(nl.example("photo"), seconds=2, lut=tmp_path / "inv.cube")
    tl.grade("noir").letterbox("2.39").title("Words", at=0.2, seconds=1.5)
    tl.plan(tmp_path / "cut.mp4").apply()
    f1 = _frame(tmp_path / "cut.mp4", 1.0, 320, 180)
    assert f1[:20].max() < 3 and f1[-20:].max() < 3                     # bars
    mid = f1[40:140]
    assert np.abs(mid[..., 0] - mid[..., 2]).mean() < 2                 # black and white
    plain = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=2).grade("noir")
    plain.plan(tmp_path / "plain.mp4").apply()
    inverted = _frame(tmp_path / "cut.mp4", 3.0, 320, 180)[40:140, 40:280, 1].ravel()
    straight = _frame(tmp_path / "plain.mp4", 1.0, 320, 180)[40:140, 40:280, 1].ravel()
    assert np.corrcoef(inverted, straight)[0, 1] < -0.9                 # the shot's LUT turned it negative


def test_grade_and_letterbox_save_and_load(tmp_path):
    (tmp_path / "a.cube").write_text("LUT_1D_SIZE 2\n0 0 0\n1 1 1\n")
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), lut=tmp_path / "a.cube")
    tl.grade("warm film", strength=0.6, lut=tmp_path / "a.cube").letterbox("1.85")
    d = json.loads(json.dumps(tl.to_dict()))
    back = nl.Timeline.load(d)
    assert back.grading == tl.grading and back.bars == "1.85" and back.shots[0].lut == tl.shots[0].lut
    d["grade"]["look"] = "pastel"
    with pytest.raises(ValueError, match="no look"):
        nl.Timeline.load(d)
    d["grade"] = {"af": "anything"}
    with pytest.raises(ValueError):
        nl.Timeline.load(d)


def test_an_agent_cannot_point_a_timeline_at_a_lut_outside_its_folders(tmp_path, monkeypatch):
    (tmp_path / "a.cube").write_text("LUT_1D_SIZE 2\n0 0 0\n1 1 1\n")
    media = tmp_path / "media"
    media.mkdir()
    monkeypatch.setattr(nl.config, "media_roots", lambda: [media])
    d = nl.Timeline(size=(320, 180)).grade(lut=tmp_path / "a.cube").to_dict()
    with pytest.raises(PermissionError, match="LUT"):
        nl.Timeline.load(d, from_agent=True)


def test_preview_shows_before_and_after():
    pv = grade.Grade("sepia").preview(nl.example("photo"), width=200)
    w, h = pv.image.size
    assert w == 2 * 200 + 8 and pv._repr_png_()[:4] == b"\x89PNG" and "sepia" in str(pv)
    a = np.asarray(pv.image, float)
    before, after = a[:, :200], a[:, 208:]
    plain = nl.picture.load(nl.example("photo"), max_side=200) * 255
    assert np.abs(before - plain).mean() < 1                            # the untouched half is the picture
    assert after.mean() > 40 and np.abs(after - before).mean() > 3       # and the graded half is a picture too


# ------------------------------------------------------------------ recipes (D67)

def test_recipes_go_on_top_of_a_destination():
    t = nl.set_theme("instagram", recipe="film")
    assert t.frame == (1080, 1920) and t.look == "warm film" and t.letterbox == "2.39" and t.fps == 24
    assert nl.set_theme("noir").look == "noir"
    assert nl.set_theme(recipe="trailer", picture_fade=0.2).picture_fade == 0.2
    with pytest.raises(ValueError, match="recipes are"):
        nl.set_theme(recipe="wes")
    with pytest.raises(ValueError, match="no look"):
        nl.set_theme(look="pastel")
    with pytest.raises(ValueError):
        nl.set_theme(dialogue_effects=("nonsense",))
    for name in nl._theme_module.RECIPES:
        nl.set_theme(recipe=name)


def test_a_cut_can_refuse_the_themes_bars_and_look():
    nl.set_theme(recipe="film")
    tl = nl.Timeline(size=(320, 180))
    look, bars = tl._grading()
    assert look.look == "warm film" and bars == "2.39"
    assert tl.letterbox("none").grade("neutral")._grading() == (None, None)


@needs_ffmpeg
def test_a_recipe_leaves_its_bars_off_a_vertical_frame_but_named_bars_stay(tmp_path):
    nl.set_theme("instagram", recipe="film")
    tl = nl.Timeline(size=(270, 480)).song(nl.example("song")).add(nl.example("clip"), seconds=2, voice=True)
    tl.plan(tmp_path / "film.mp4").apply()
    assert any("was left off" in n for n in tl.notes)               # scope bars on a reel left a thin strip
    assert "no problems found" in str(tl.check(tmp_path / "film.mp4"))
    from niveuler.effects import _frame_at
    assert _frame_at(tmp_path / "film.mp4", 1.0, 270, 480)[:60].mean() > 0.05                         # picture at the top, not a bar
    tl.letterbox("2.39").plan(tmp_path / "named.mp4").apply()
    assert any("letterbox covers" in n for n in tl.notes)
    assert _frame_at(tmp_path / "named.mp4", 1.0, 270, 480)[:60].mean() < 0.02


def test_otio_export_writes_the_grade_beside_it(tmp_path):
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=2).grade("golden hour").letterbox("2.39")
    tl.to_otio(tmp_path / "cut.otio")
    assert (tmp_path / "cut.cube").is_file()
    assert any("cut.cube" in n for n in tl.notes) and any("letterbox" in n for n in tl.notes)

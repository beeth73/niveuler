# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Layers (0.1.4): any number of sound tracks, several songs, picture layers and blend modes."""
import numpy as np
import pytest

import niveuler as nl
from niveuler import _render, audio

from .conftest import needs_ffmpeg, stored

pytestmark = needs_ffmpeg
SR = audio.SR


def _tone(path, hz, seconds=1.0):
    t = np.arange(int(seconds * SR)) / SR
    audio.write_plan((0.2 * np.sin(2 * np.pi * hz * t)).astype(np.float32)[:, None], path).apply()
    return path


def _cut():
    return nl.Timeline(size=(320, 180), fps=25).add(nl.example("photo"), seconds=4)


def test_any_number_of_named_tracks_with_their_settings(tmp_path):
    a, b = _tone(tmp_path / "a.wav", 220), _tone(tmp_path / "b.wav", 880)
    tl = _cut().track("ambience", gain_db=-6, bus="beds").track("crowd", pan="rear left")
    tl.sound(a, 0.5, align="start", track="ambience").sound(b, 1.5, align="start")
    tl.sound(a, 2.0, align="start", track="crowd").sound(b, 2.5, align="start", track="audience")
    stems = _render.build_bus(tl).stems()
    assert {"beds", "effects", "crowd", "audience"} <= set(stems)
    tl.track("effects", mute=True)
    assert "effects" not in _render.build_bus(tl).stems()
    tl.track("ambience", solo=True)
    assert set(_render.build_bus(tl).stems()) == {"beds"}
    back = nl.Timeline.load(tl.to_dict())
    assert back.tracks == tl.tracks and [c.track for c in back.cues] == ["ambience", "effects", "crowd", "audience"]


def test_track_names_and_unknown_tracks_are_refused(tmp_path):
    a = _tone(tmp_path / "a.wav", 220)
    tl = _cut()
    for bad in ("Room", "room", "", "1st", "x" * 33, 5):
        with pytest.raises(ValueError):
            tl.track(bad)
    with pytest.raises(ValueError, match="tl.track"):
        tl.sound(a, 0.5, track="nowhere")
    with pytest.raises(ValueError, match="true or false"):
        tl.track("pads", mute="yes")
    tl.track("pads").volume("pads", [0, 1], [0, -6]).effects("pads", "small room")
    d = tl.to_dict()
    d["sounds"] = [{"source": str(a), "at": 0.5, "track": "ghost"}]
    with pytest.raises(ValueError, match="ghost"):
        nl.Timeline.load(d)


def test_a_track_pan_places_sounds_that_have_none(tmp_path):
    a = _tone(tmp_path / "a.wav", 440)
    tl = _cut().track("left side", pan="left")
    tl.sound(a, 0.5, align="start", track="left side")
    x = _render.build_bus(tl).stems()["left side"]
    assert np.abs(x[:, 0]).max() > 10 * np.abs(x[:, 1]).max()


def _level(x, hz, a, b):
    seg = x[int(a * SR):int(b * SR)].mean(1)
    spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
    f = np.fft.rfftfreq(len(seg), 1 / SR)
    return float(spec[(f > hz - 15) & (f < hz + 15)].max())


def _chords(path, changes, seconds):
    """Chords struck again and again, changing at `changes`: harmony with no beat, as a slow piano piece has."""
    t = np.arange(int(seconds * SR)) / SR
    roots = [261.6, 349.2, 392.0, 293.7, 261.6]
    x = np.zeros_like(t)
    edges = [0.0, *changes, seconds]
    for k, (a, b) in enumerate(zip(edges, edges[1:])):
        for s in np.arange(a, b, 1.25):
            m = (t >= s) & (t < b)
            for ratio in (1.0, 1.26, 1.5):
                x[m] += np.sin(2 * np.pi * roots[k % 5] * ratio * t[m]) * np.exp(-2.5 * (t[m] - s))
    audio.write_plan((0.1 * x).astype(np.float32)[:, None], path).apply()
    return path


def test_several_songs_crossfade_one_into_the_next(tmp_path):
    a, b = _tone(tmp_path / "a.wav", 220, 10), _tone(tmp_path / "b.wav", 330, 10)
    tl = nl.Timeline(size=(320, 180), fps=25).add(nl.example("photo"), seconds=4).add(nl.example("photo"), seconds=4)
    tl.song(a).song(b, at=4.0, crossfade=1.0)
    x = _render.build_bus(tl).stems()["music"]
    assert _level(x, 220, 1, 3) > 20 * _level(x, 330, 1, 3)           # the first song alone
    assert _level(x, 330, 5.5, 7) > 20 * _level(x, 220, 5.5, 7)       # the second alone, after the fade
    assert _level(x, 220, 4.3, 4.7) > 0 and _level(x, 330, 4.3, 4.7) > 0   # both, crossfading
    back = nl.Timeline.load(tl.to_dict())
    assert [(s.at, s.fade) for s in back.songs] == [(4.0, 1.0)]
    tl.trim(1, tail=1.0)                                               # the second song moves with its picture
    assert tl.songs[0].at == pytest.approx(3.0)
    with pytest.raises(ValueError, match="first one"):
        nl.Timeline(size=(320, 180)).song(b, at=2.0)
    with pytest.raises(ValueError, match="give at"):
        tl.song(b, crossfade=2.0)
    with pytest.raises(ValueError, match="already"):
        tl.song(b, at=3.0)


def test_a_song_comes_in_on_the_harmony(tmp_path):
    first = _chords(tmp_path / "first.wav", [5.0, 10.0, 15.0], 20.0)
    second = _tone(tmp_path / "second.wav", 330, 12)
    tl = nl.Timeline(size=(320, 180), fps=25).add(nl.example("photo"), seconds=16)
    tl.song(first).song(second, at=8.0, crossfade=2.0, on="harmony")
    said = [n for n in tl.notes if n.kind == "song.entry"]
    assert said and "centred" in said[0], said
    assert abs(tl.songs[0].at + 1.0 - 10.0) < 0.3                      # its crossfade centred on the change at 10 s
    with pytest.raises(ValueError, match="on is one of"):
        tl.song(second, at=12.0, on="moon")


def test_further_songs_are_gated_for_agents(tmp_path, monkeypatch):
    a, b = _tone(tmp_path / "a.wav", 220, 3), _tone(tmp_path / "b.wav", 330, 3)
    d = _cut().song(a).song(b, at=2.0).to_dict()
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(nl.example("folder")))
    with pytest.raises(nl.config.Refused, match="song 2"):
        nl.Timeline.load(d, from_agent=True)


# ------------------------------------------------------------------ picture layers

import subprocess  # noqa: E402

from PIL import Image  # noqa: E402

W, H = 320, 180


def _png(path, rgb, size=(64, 64), alpha=None):
    a = np.zeros((size[1], size[0], 4), np.uint8)
    a[..., :3] = rgb
    a[..., 3] = 255 if alpha is None else alpha
    Image.fromarray(a, "RGBA").save(path)
    return path


def _frame(path, t):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-f", "rawvideo",
                        "-pix_fmt", "rgb24", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(H, W, 3).astype(float)


def _grey_cut(tmp_path, seconds=3.0, grey=128):
    bg = Image.new("RGB", (W, H), (grey, grey, grey))
    bg.save(tmp_path / "grey.png")
    return nl.Timeline(size=(W, H), fps=25).add(tmp_path / "grey.png", seconds=seconds)


def _make(tl, tmp_path, name="out.mp4"):
    out = tmp_path / name
    tl.plan(out, overwrite=True).apply()
    return out


def test_a_layer_is_placed_scaled_and_timed(tmp_path):
    red = _png(tmp_path / "red.png", (220, 30, 30))
    tl = _grey_cut(tmp_path).layer(red, 1.0, 1.0, x=0.25, y=0.5, scale=0.2)
    out = _make(tl, tmp_path)
    f = _frame(out, 1.5)
    assert np.abs(f[90, 80] - [220, 30, 30]).max() < 12                   # the layer's centre, a quarter across
    assert np.abs(f[90, 240] - 128).max() < 6 and np.abs(f[20, 80] - 128).max() < 6   # the cut around it
    red_cols = np.where(np.abs(f[90] - [220, 30, 30]).max(1) < 30)[0]
    assert abs(len(red_cols) - 64) <= 4                                    # 0.2 of 320 wide
    for t in (0.5, 2.5):                                                   # before and after its second
        assert np.abs(_frame(out, t)[90, 80] - 128).max() < 6


def test_opacity_alpha_and_keyframes(tmp_path):
    white = _png(tmp_path / "white.png", (255, 255, 255))
    soft = _png(tmp_path / "soft.png", (0, 0, 0), alpha=np.full((64, 64), 128, np.uint8))
    tl = _grey_cut(tmp_path, grey=100)
    tl.layer(white, 0.0, 3.0, x=0.25, scale=0.2, opacity=0.5)
    tl.layer(soft, 0.0, 3.0, x=0.75, scale=0.2)
    tl.layer(white, 0.0, 3.0, x=([0, 2], [0.1, 0.9]), y=0.15, scale=0.1)    # slides across the top
    out = _make(tl, tmp_path)
    f = _frame(out, 1.0)
    assert abs(f[90, 80].mean() - (100 + 255) / 2) < 6                     # half of white over grey
    assert abs(f[90, 240].mean() - 100 * (1 - 128 / 255)) < 6              # half-transparent black
    for t, xs in ((0.0, 0.1), (1.0, 0.5), (2.0, 0.9)):
        row = _frame(out, t)[27]
        cols = np.where(row.mean(1) > 200)[0]
        assert abs(cols.mean() / W - xs) < 0.03, (t, cols.mean() / W)


def _reference(mode, b, s):
    return {"normal": s, "screen": 1 - (1 - b) * (1 - s), "add": np.minimum(1, b + s), "multiply": b * s,
            "lighten": np.maximum(b, s), "darken": np.minimum(b, s), "difference": np.abs(b - s),
            "overlay": np.where(b < 0.5, 2 * b * s, 1 - 2 * (1 - b) * (1 - s)),
            "soft light": (1 - 2 * s) * b * b + 2 * s * b}[mode]


@pytest.mark.parametrize("mode", ["screen", "add", "multiply", "lighten", "darken", "overlay", "soft light",
                                  "difference"])
def test_blend_modes_match_their_formulas(tmp_path, mode):
    layer = np.array([60, 150, 230]) / 255
    base = 90 / 255
    p = _png(tmp_path / "c.png", (60, 150, 230), size=(W, H))
    tl = _grey_cut(tmp_path, 1.0, grey=90).layer(p, 0.0, 1.0, blend=mode)
    got = _frame(_make(tl, tmp_path), 0.5)[90, 160] / 255
    want = _reference(mode, base, layer)
    assert np.abs(got - want).max() < 0.035, (mode, got, want)


def test_layers_save_load_edit_and_refuse(tmp_path):
    red = _png(tmp_path / "red.png", (220, 30, 30))
    tl = _grey_cut(tmp_path, 4.0).add(tmp_path / "grey.png", seconds=2.0)
    tl.layer(red, 4.5, 1.0, x=([0, 1], [0.2, 0.8]), rotation=15, blend="screen", steps=2, ease="in out", name="dot")
    back = nl.Timeline.load(tl.to_dict())
    assert back.layers == tl.layers
    tl.trim(1, tail=1.0)
    assert tl.layers[0].at == pytest.approx(3.5)                           # it stays on the shot it began on
    tl.remove(2)
    assert not tl.layers and any("layer" in n for n in nl.notes.of(tl.notes, "edit.dropped"))
    for bad in (dict(blend="glow"), dict(opacity=2), dict(scale=0), dict(steps=4), dict(ease="bounce"),
                dict(x=([1, 0], [0.1, 0.2])), dict(crop=(0.5, 0, 0.5, 0)), dict(x=([0, 9], [0.1, 0.2]))):
        with pytest.raises(ValueError):
            tl.layer(red, 0.0, 1.0, **bad)
    d = tl.to_dict()
    d["layers"] = [{"source": str(red), "at": 0, "seconds": 1, "blend": "glow"}]
    with pytest.raises(ValueError, match="blend"):
        nl.Timeline.load(d)


def test_rotation_growing_scale_fading_opacity_twos_crop_and_a_clip(tmp_path):
    bar = _png(tmp_path / "bar.png", (255, 255, 255), size=(64, 16))
    half = Image.new("RGBA", (64, 64), (255, 255, 255, 255))
    half.paste((0, 0, 0, 255), (32, 0, 64, 64))                             # white left half, black right half
    half.save(tmp_path / "half.png")
    tl = _grey_cut(tmp_path, 2.0, grey=100)
    tl.layer(bar, 0.0, 2.0, x=0.2, scale=0.3, rotation=90)                           # stands upright
    tl.layer(bar, 0.0, 2.0, x=0.5, y=0.2, scale=([0, 2], [0.1, 0.3]))                # grows
    tl.layer(bar, 0.0, 2.0, x=0.8, scale=0.2, opacity=([0, 2], [0, 1]))               # fades in
    tl.layer(bar, 0.0, 2.0, x=([0, 2], [0.1, 0.9]), y=0.9, scale=0.1, steps=2)       # moves on twos
    tl.layer(tmp_path / "half.png", 0.0, 2.0, x=0.5, y=0.6, scale=0.1, crop=(0, 0, 0.5, 0))  # the white half only
    tl.layer(nl.example("clip"), 0.0, 2.0, x=0.9, y=0.9, scale=0.1, offset=1.0)
    out = _make(tl, tmp_path)
    f = _frame(out, 1.0)
    col = np.where(f[:, 64].mean(1) > 200)[0]
    row = np.where(f[90, 30:100].mean(1) > 200)[0]
    assert len(col) > 3 * len(row)                                                  # taller than wide: turned
    w = [len(np.where(_frame(out, t)[36, 100:220].mean(1) > 200)[0]) for t in (0.2, 1.8)]
    assert w[1] > 2 * w[0]
    assert _frame(out, 0.1)[90, 256].mean() < 120 < _frame(out, 1.9)[90, 256].mean()
    xs = [np.where(_frame(out, t)[162].mean(1) > 200)[0].mean() for t in (0.40, 0.44, 0.48)]
    assert xs[0] == pytest.approx(xs[1], abs=1) and xs[2] > xs[1] + 3 or \
        xs[1] == pytest.approx(xs[2], abs=1) and xs[1] > xs[0] + 3                     # two frames alike, then a step
    cropped = f[108, 140:180]
    assert cropped.max() > 200 and (np.abs(cropped - 100) < 8).sum() > 0 and cropped.min() > 60   # no black half


def test_every_layer_and_song_is_in_the_manifest(tmp_path):
    red = _png(tmp_path / "red.png", (220, 30, 30))
    a, b = _tone(tmp_path / "a.wav", 220, 5), _tone(tmp_path / "b.wav", 330, 5)
    tl = _grey_cut(tmp_path, 4.0).song(a).song(b, at=2.0, crossfade=1.0)
    tl.layer(red, 1.0, 2.0, blend="screen", opacity=0.5, name="flare")
    m = tl.manifest()
    rows = {s.track: s for s in m.shots}
    assert rows["layer"].recipe["blend"] == "screen" and "flare" in rows["layer"].note
    assert sum(s.track == "sound" for s in m.shots) == 2
    back = nl.Manifest.from_dict(m.to_dict()) if hasattr(nl.Manifest, "from_dict") else None
    assert back is None or [s.track for s in back.shots] == [s.track for s in m.shots]


def test_the_critic_names_a_hiding_a_lost_and_a_soft_layer(tmp_path):
    big = Image.new("RGB", (W, H), (10, 200, 10))
    big.save(tmp_path / "big.png")
    tiny = _png(tmp_path / "tiny.png", (200, 10, 10), size=(16, 16))
    tl = _grey_cut(tmp_path, 4.0)
    tl.layer(tmp_path / "big.png", 0.0, 3.0)                        # hides the shot
    tl.layer(tiny, 0.0, 1.0, x=2.5, scale=0.1)                      # never in frame
    tl.layer(tiny, 1.0, 1.0, scale=0.5)                             # 160 px from 16
    _make(tl, tmp_path)
    kinds = [n.kind for n in tl.notes if hasattr(n, "kind")]
    assert {"layer.covers", "layer.off_frame", "layer.soft"} <= set(kinds), tl.notes
    tl.to_edl(tmp_path / "cut.edl")
    assert any("picture layer" in n for n in tl.notes)


def test_the_critic_names_a_layer_behind_a_title_past_safe_and_a_clipping_blend(tmp_path):
    bright = _png(tmp_path / "bright.png", (250, 250, 250), size=(64, 64))
    tl = _grey_cut(tmp_path, 3.0, grey=200)
    tl.title("Hello there", at=0.5, seconds=2.0, position="center")
    tl.layer(bright, 0.0, 3.0, x=0.5, y=0.5, scale=0.3, blend="add", name="glow")     # behind the title, clips
    tl.layer(bright, 0.0, 3.0, x=0.94, y=0.12, scale=0.1, name="logo")                # past action safe
    out = _make(tl, tmp_path)
    kinds = {n.kind for n in tl.notes if hasattr(n, "kind")}
    assert {"layer.over_title", "layer.safe"} <= kinds, tl.notes
    r = tl.check(out)
    assert any(row.kind == "layer" and "clips" in row.detail for row in r.issues.itertuples()), r.issues


def test_otio_carries_layers_and_songs_as_tracks(tmp_path):
    import json
    red = _png(tmp_path / "red.png", (220, 30, 30))
    a, b = _tone(tmp_path / "a.wav", 220, 5), _tone(tmp_path / "b.wav", 330, 5)
    tl = _grey_cut(tmp_path, 4.0).song(a).song(b, at=2.0, crossfade=1.0)
    tl.layer(red, 1.0, 2.0, blend="screen", x=([0, 2], [0.2, 0.8]), name="flare")
    tl.title("Hi", at=0.5, seconds=1.0)
    out = tl.to_otio(tmp_path / "cut.otio")
    doc = json.loads(out.read_text())
    tracks = doc["tracks"]["children"]
    assert [x["name"] for x in tracks] == ["V1", "V2 layer", "V3 titles", "A1 song", "A2 song"]
    lay = tracks[1]["children"]
    assert lay[0]["OTIO_SCHEMA"] == "Gap.1" and lay[0]["source_range"]["duration"]["value"] == 25
    assert lay[1]["metadata"]["niveuler_layer"]["blend"] == "screen"
    assert tracks[4]["children"][0]["source_range"]["duration"]["value"] == 50
    assert any("metadata" in n for n in tl.notes)
    back = nl.Timeline.from_otio(out)
    assert back.layers == tl.layers and [s.at for s in back.songs] == [2.0]


@needs_ffmpeg
def test_snap_follows_whichever_song_is_heard(tmp_path):
    from niveuler import sound
    a, b = nl.example("song", seconds=30), nl.example("song", seconds=24)
    tl = nl.Timeline(size=(160, 90), fps=25)
    for _ in range(12):
        tl.add(nl.example("photo"), seconds=3.3)
    tl.song(a).song(b, at=18.0, crossfade=2.0, on="beat")
    tl.snap("beat")
    second = tl.songs[0]
    beats_b = np.array(sound.analyze(b).beats) - second.start + second.at
    beats_a = np.array(sound.analyze(a).beats) - tl.music.start
    for c in tl.cuts():
        if c > second.at + second.fade:
            assert np.min(np.abs(beats_b - c)) < 1e-6
        elif c < second.at:
            assert np.min(np.abs(beats_a - c)) < 1e-6


@needs_ffmpeg
def test_layer_draws_no_lines(tmp_path):
    """FFmpeg 9 drew thin lines at slice edges when the layer's 16-bit alpha was dropped; a smooth gradient shows it."""
    from PIL import Image
    g = np.tile(np.linspace(40, 220, 1600, dtype=np.uint8)[:, None, None], (1, 2400, 3))
    Image.fromarray(g).save(tmp_path / "grad.jpg", quality=95)
    tl = nl.Timeline(size=(1280, 720), fps=25)
    tl.add(nl.example("photo"), seconds=1.0)
    tl.layer(tmp_path / "grad.jpg", 0.0, 1.0)
    out = tmp_path / "o.mp4"
    tl.plan(out, overwrite=True).apply()
    import subprocess
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "0.5", "-i", str(out), "-frames:v", "1",
                    str(tmp_path / "f.png")], check=True)
    a = np.asarray(Image.open(tmp_path / "f.png").convert("L")).astype(float)
    rows = a[:, a.shape[1] // 2:].mean(1)
    assert np.abs(np.diff(rows)).max() < 6


def test_export_to_an_editor_format_points_at_to_otio(tmp_path):
    tl = nl.Timeline(size=(160, 90), fps=25).add(nl.example("photo"), seconds=2)
    with pytest.raises(ValueError, match=r"tl\.to_otio"):
        tl.export(tmp_path / "cut.otio")
    with pytest.raises(ValueError, match=r"tl\.to_edl"):
        tl.plan(tmp_path / "cut.edl")


def test_timeline_review_honours_accepted_issues():
    p, q = nl.example("photo"), nl.example("clip")
    tl = nl.Timeline(size=(160, 90), fps=25).add(p, seconds=2).add(q, seconds=2).add(p, seconds=2)
    assert "repeat" in str(tl.review())
    tl.accept("review.repeat", "it opens and closes on the same picture on purpose")
    r = tl.review()
    assert r.issues.empty and r.accepted[0]["why"].startswith("it opens")
    assert "accepted repeat" in str(r)


def test_disclosure_names_each_layer_once_in_one_line():
    tl = nl.Timeline(size=(160, 90), fps=25).add(nl.example("photo"), seconds=4)
    tl.layer(nl.example("portrait"), 0.0, 2.0, name="the station, about 1905")
    tl.layer(nl.example("portrait"), 1.0, 2.0)
    assert tl._not_filmed() == ["laid over the picture: the station, about 1905", "and 1 more picture layer"]
    tl.layer(nl.example("portrait"), 2.0, 1.0, name="the stone titles")
    tl.layer(nl.example("portrait"), 3.0, 1.0, name="the stone titles")        # the same name: said once
    assert tl._not_filmed()[0] == "laid over the picture: the station, about 1905; the stone titles"


@needs_ffmpeg
def test_snap_that_moves_nothing_says_so():
    tl = nl.Timeline(size=(160, 90), fps=25).song(nl.example("song", seconds=30))
    tl.add(nl.example("photo"), seconds=2.0).add(nl.example("clip"), seconds=2.0)
    from niveuler import sound
    assert sound.analyze(tl.music.source).phrases                 # the example song has phrase changes
    tl.snapped = None
    tl.shots[0].seconds = tl.shots[1].seconds = 0.6        # too short to reach any phrase change
    import niveuler.timeline as T
    real = T.Timeline._room
    T.Timeline._room = lambda self, s: 0.0
    try:
        tl.snap("phrase")
    finally:
        T.Timeline._room = real
    assert tl.snapped is None and "no phrase point is within reach" in tl.notes[-1]


def test_two_titles_in_one_place_at_once_are_a_problem():
    # found making the Indo-Gothic film: a credit and a label shared the lower third for three seconds, unnoticed
    tl = nl.Timeline(size=(320, 180), fps=25).add(nl.example("photo"), seconds=6)
    tl.title("Watson's Hotel", shot=1, at=1.0, seconds=3, position="lower-third")
    tl.title("Imdad Khan, 1904", shot=1, at=2.0, seconds=3, position="lower-third")
    tl.title("Bombay", shot=1, at=2.0, seconds=3, position="top")              # elsewhere: fine
    r = tl.review()
    hits = r.issues[r.issues["kind"] == "titles collide"]
    assert len(hits) == 1 and "lower-third" in hits.iloc[0]["detail"] and "position=" in hits.iloc[0]["detail"]


def test_a_further_song_comes_in_at_the_first_ones_loudness(tmp_path):
    # Gene measured the tenor 9 LU over the sitar in the Indo-Gothic film: records are made at any level
    from niveuler import audio
    x = audio.read(nl.example("song"))
    quiet = tmp_path / "quiet.wav"
    audio.write_plan(x * 10 ** (-12 / 20), quiet).apply()
    tl = nl.Timeline(size=(160, 90), fps=25).song(nl.example("song"))
    tl.add(nl.example("photo"), seconds=4).add(nl.example("photo"), seconds=4)
    tl.song(quiet, at=4.0, crossfade=1.0)
    out = tmp_path / "two.mp4"
    tl.plan(out).apply()
    assert any("brought up 1" in n and "match=False" in n for n in tl.notes)
    y = audio.read(out)
    first, second = audio.loudness(y[: 3 * audio.SR]), audio.loudness(y[5 * audio.SR: 7 * audio.SR])
    assert abs(first["integrated_lufs"] - second["integrated_lufs"]) < 2.5
    kept = nl.Timeline(size=(160, 90), fps=25).song(nl.example("song")).add(nl.example("photo"), seconds=4)
    kept.song(quiet, at=2.0, match=False)
    assert kept.songs[0].match is False and nl.Timeline.load(kept.save(tmp_path / "t.json")).songs[0].match is False


@needs_ffmpeg
def test_a_song_that_ends_under_the_next_one_is_not_said_to_run_out():
    # the Indo-Gothic review said the song ended before the film, about the sitar, long after Caruso came in
    song = nl.example("song", seconds=30)
    tl = nl.Timeline(size=(160, 90), fps=25).song(nl.example("song", seconds=8))
    for _ in range(4):
        tl.add(nl.example("photo"), seconds=5)
    assert tl._song_runs_out() is not None                         # one short song under a 20 s cut: it runs out
    tl.song(song, at=6.0, crossfade=1.0)
    assert tl._song_runs_out() is None                             # the second carries the cut to its end


@needs_ffmpeg
@pytest.mark.parametrize("n", [2, 3, 7, 200])
def test_keyframes_up_to_the_limit_parse_and_match_python(n, tmp_path):
    # audit, 0.1.4: one nested if() per key stopped FFmpeg's parser at 96 keys while 200 were allowed
    import subprocess
    ts = [i * 0.1 for i in range(n)]
    vs = [((i * 37) % 11) / 10 for i in range(n)]
    from niveuler import _layers
    assert _layers.MAX_KEYS == 200
    e = _layers.expr([ts, vs], "UU", "in out")
    times = [-0.05, 0.0, 0.03, 0.1, ts[-1] / 2 + 0.013, ts[-1], ts[-1] + 1]
    for u in times:
        r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "nullsrc=s=16x16:d=0.04", "-vf",
                            f"format=gray,geq=lum='clip(128+100*({e.replace('UU', f'({u})')}),0,255)'", "-frames:v", "1", "-f",
                            "rawvideo", "-pix_fmt", "gray", "pipe:1"], capture_output=True)
        assert r.returncode == 0, r.stderr[-300:]
        want = min(255, max(0, 128 + 100 * _layers.value_at([ts, vs], u, "in out")))
        assert abs(r.stdout[0] - want) <= 1, (n, u)


@pytest.mark.parametrize("name", [stored(n) for n in ("sample.heic", "sample.avif", "sample.exr")])
def test_a_photo_layer_in_any_still_format_is_shown(tmp_path, name):
    # audit, finding 3: a photograph as a layer skipped the still path that shots use, so formats FFmpeg reads
    # as a looped image stopped the render (HEIC, AVIF: 'Option loop not found'); a layer shows it as a shot does
    import subprocess
    from pathlib import Path

    from PIL import Image
    src = Path(__file__).parent / "data" / name
    grey = tmp_path / "grey.png"
    Image.new("RGB", (320, 180), (128, 128, 128)).save(grey)
    shot = nl.Timeline(size=(320, 180), fps=25).add(src, seconds=1)
    layered = nl.Timeline(size=(320, 180), fps=25).add(grey, seconds=1).layer(src, 0, 1)
    frames = []
    for k, tl in enumerate((shot, layered)):
        out = tmp_path / f"{k}.mp4"
        tl.plan(out).apply()
        frames.append(np.frombuffer(subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", "0.5", "-i", str(out), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt",
             "rgb24", "pipe:1"], capture_output=True).stdout, np.uint8).reshape(180, 320, 3).astype(int))
    a, b = frames
    inside = np.abs(b - 128).max(axis=2) > 6                       # where the layer covers the grey
    assert inside.mean() > 0.3
    # framed differently (a shot fills the frame, a layer fits whole): the colour on average, not pixel by pixel
    picture = a.max(axis=2) > 16                                    # the shot's picture, not its side bars
    assert np.abs(a[picture].mean(axis=0) - b[inside].mean(axis=0)).max() < 12


def test_snap_never_drags_a_cut_far_from_where_it_was():
    # found making the Indo-Gothic film: the sitar had no harmony change for 12 s, so a 6 s still was stretched to
    # 18 s to reach one. A cut moves at most half its shot (and at least 2 s); farther, it stays, with a note
    import numpy as np
    tl = nl.Timeline(size=(160, 90), fps=25).song(nl.example("song", seconds=30))
    for _ in range(3):
        tl.add(nl.example("photo"), seconds=6.0)
    tl._heard = lambda kind, follow=None: (np.array([4.0, 18.0]), True)
    tl.snap("phrase")
    assert [round(s.seconds, 2) for s in tl.shots] == [4.0, 6.0, 8.0]   # moved 2 s, stayed (18 is 8 s off), moved 2 s
    assert tl.snapped == "phrase"
    assert "1 cut was left where it was" in tl.notes[-1] and "10.0" in tl.notes[-1]

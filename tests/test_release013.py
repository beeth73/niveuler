# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""0.1.3, the sound release: channel layouts from mono to 7.1 (D63)."""
import json
import re
import subprocess

import numpy as np
import pandas as pd
import pytest

import niveuler as nl
from niveuler import audio, layouts, sound

from .conftest import needs_ffmpeg

SR = 48000


def _noise(seconds=4.0, seed=1):
    return (np.random.default_rng(seed).standard_normal(int(SR * seconds)) * 0.05).astype(np.float32)


def _probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                          "stream=codec_name,channels,channel_layout", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)["streams"][0]


def test_layouts_are_named_by_name_or_channel_count():
    assert layouts.get("5.1").speakers == ("FL", "FR", "FC", "LFE", "BL", "BR")
    assert layouts.get(8).name == "7.1" and layouts.get("Stereo").n == 2
    with pytest.raises(ValueError, match="layouts are mono, stereo, quad, 5.1, 7.1"):
        layouts.get("9.1")
    with pytest.raises(ValueError, match="no layout has 3 channels"):
        layouts.get(3)


def test_fold_down_is_the_itu_one():
    m = layouts.matrix("5.1", "stereo")
    h = np.float32(0.7071)
    expect = np.array([[1, 0], [0, 1], [h, h], [0, 0], [h, 0], [0, h]], np.float32)
    assert np.allclose(m, expect, atol=1e-4)                        # centre and surrounds -3 dB, LFE left out
    assert np.allclose(layouts.matrix("7.1", "stereo")[6:], [[h, 0], [0, h]], atol=1e-4)   # sides -3 dB too


def test_going_up_invents_nothing():
    x = np.stack([_noise(1), _noise(1, 2)], 1)
    up = layouts.convert(x, "5.1")
    assert np.array_equal(up[:, :2], x) and not up[:, 2:].any()     # stereo stays in the front pair
    mono = layouts.convert(_noise(1), "5.1")
    assert mono[:, 2].any() and not np.delete(mono, 2, axis=1).any()   # mono to the centre speaker
    side = layouts.matrix("5.1", "7.1")
    assert side[4, 6] == 1 and side[5, 7] == 1                      # 5.1 surrounds (110 degrees) to the 7.1 sides
    assert np.array_equal(layouts.convert(_noise(1), "stereo")[:, 0], _noise(1))   # mono in stereo as before


def test_wrong_channel_count_is_refused():
    with pytest.raises(ValueError, match="5.1 has 6 channels, the audio has 2"):
        layouts.convert(np.zeros((10, 2)), "stereo", src="5.1")


@needs_ffmpeg
def test_surround_loudness_uses_bs1770_weights():
    n = _noise()
    front, rear, lfe = (np.zeros((len(n), 6), np.float32) for _ in range(3))
    front[:, 0], rear[:, 4], lfe[:, 3] = n, n, n
    f, r = audio.loudness(front)["integrated_lufs"], audio.loudness(rear)["integrated_lufs"]
    assert r - f == pytest.approx(1.5, abs=0.15)                    # surrounds count 1.5 dB more
    assert audio.loudness(lfe)["integrated_lufs"] is None           # the LFE does not count at all


@needs_ffmpeg
@pytest.mark.parametrize("name", ["mix.wav", "mix.flac"])
def test_surround_files_keep_their_speakers(tmp_path, name):
    x = np.zeros((SR * 2, 6), np.float32)
    x[:, 2], x[:, 4] = _noise(2), _noise(2, 3) * 0.5
    audio.write_plan(x, tmp_path / name).apply()
    info = _probe(tmp_path / name)
    assert info["channels"] == 6 and info["channel_layout"] == "5.1"
    back = audio.read(tmp_path / name, layout="5.1")
    assert np.abs(back - x).max() < 1e-5                            # 24-bit round trip
    tv = audio.read(tmp_path / name, layout="stereo")               # FFmpeg's own downmix...
    assert np.abs(tv - layouts.fold_down(x)).max() < 1e-4           # ...is the one niveuler predicts


def test_flac_refuses_float():
    with pytest.raises(ValueError, match="FLAC holds whole numbers"):
        audio.write_plan(np.zeros((10, 2), np.float32), "x.flac", bits=32)


def test_the_mix_follows_the_theme_layout():
    with nl.theme(channels="5.1"):
        m = sound.Mix(2.0)
    assert m.layout.name == "5.1" and m.bus.shape[1] == 6
    m.place(np.stack([_noise(1), _noise(1, 2)], 1), 0.5, label="stereo clip")
    m.place(_noise(0.5, 4), 0.0, label="mono voice")
    assert m.bus[:, :3].any() and not m.bus[:, 3:].any()            # front three only: nothing in LFE or surrounds
    assert m.events[0]["layout"] == "5.1"
    assert sound.Mix(1.0).layout.name == "stereo"                   # the default is unchanged


def test_theme_channels_are_checked_and_cinema_is_51():
    with pytest.raises(ValueError, match="channels must be one of mono, stereo, quad, 5.1, 7.1"):
        nl.set_theme(channels="6.1")
    try:
        t = nl.set_theme("cinema")
        assert (t.channels, t.loudness, t.ceiling_db, t.fps, t.master) == ("5.1", -24.0, -2.0, 24.0, ".mov")
        assert nl.set_theme(channels="QUAD").channels == "quad"
    finally:
        nl.set_theme()


@needs_ffmpeg
def test_a_cinema_cut_is_51_and_judged_by_its_own_target(tmp_path):
    try:
        nl.set_theme("cinema")
        tl = nl.Timeline(size=(320, 180)).song(nl.example("song"))
        tl.add(nl.example("photo"), seconds=3)
        tl.plan(tmp_path / "cut.mov").apply()
        info = _probe(tmp_path / "cut.mov")
        assert info["channels"] == 6 and info["channel_layout"] == "5.1"
        r = tl.check(tmp_path / "cut.mov")
        assert r.loudness["integrated_lufs"] == pytest.approx(-24.0, abs=1.0)
        assert not any("loudness" in p for p in r.problems.kind)    # judged at -24 LUFS, not -14
    finally:
        nl.set_theme()


@needs_ffmpeg
def test_critic_follows_the_theme_or_the_rules(tmp_path):
    x = np.stack([_noise(6), _noise(6, 2)], 1) * np.float32(10 ** (-9 / 20))
    audio.write_plan(x, tmp_path / "quiet.wav").apply()
    lufs = nl.critique.review(tmp_path / "quiet.wav").loudness["integrated_lufs"]
    with nl.theme(loudness=round(lufs)):
        assert not any(nl.critique.review(tmp_path / "quiet.wav").problems.kind == "loudness")
    with nl.theme(loudness=None):                                   # level left alone: nothing to judge
        assert not any(nl.critique.review(tmp_path / "quiet.wav").problems.kind == "loudness")
    rules = nl.critique.Rules(target_lufs=lufs + 10)
    assert any(nl.critique.review(tmp_path / "quiet.wav", rules).problems.kind == "loudness")


@needs_ffmpeg
def test_a_voice_goes_to_the_centre_speaker_in_51(tmp_path):
    try:
        nl.set_theme("cinema")
        tl = nl.Timeline(size=(320, 180)).add(nl.example("clip"), seconds=3, voice=True)
        tl.plan(tmp_path / "talk.mov").apply()
        y = audio.read(tmp_path / "talk.mov", layout="5.1")
        rms = np.sqrt((y ** 2).mean(0))
        assert rms[2] > 0.01 and rms[0] < rms[2] / 100 and rms[1] < rms[2] / 100   # all of it in FC
    finally:
        nl.set_theme()


@needs_ffmpeg
def test_a_51_mp4_carries_six_aac_channels(tmp_path):
    try:
        nl.set_theme("youtube", channels="5.1")
        tl = nl.Timeline(size=(320, 180)).song(nl.example("song")).add(nl.example("photo"), seconds=3)
        tl.plan(tmp_path / "cut.mp4").apply()
        info = _probe(tmp_path / "cut.mp4")
        assert (info["codec_name"], info["channels"], info["channel_layout"]) == ("aac", 6, "5.1")
        assert tl.check(tmp_path / "cut.mp4").ok
    finally:
        nl.set_theme()


# Panning, tracks, buses and stems (D64)

def test_pan_keeps_power_everywhere_and_skips_the_lfe():
    angles = np.linspace(-180, 180, 73)
    for lay in ("stereo", "quad", "5.1", "7.1"):
        g = layouts.pan_gains(lay, angles)
        assert np.allclose((g ** 2).sum(1), 1.0, atol=1e-5), lay   # a sound going round stays as loud
        if layouts.get(lay).index("LFE") is not None:
            assert not g[:, layouts.get(lay).index("LFE")].any()
    assert layouts.pan_gains("5.1", [layouts.direction("rear right")])[0][[4, 5]].sum() > 0.9
    assert layouts.pan_gains("5.1", [0])[0][2] == pytest.approx(1.0)              # straight ahead: the centre
    assert np.allclose(layouts.pan_gains("stereo", [180, 0]), 0.7071, atol=1e-4)  # behind folds to the front in stereo
    with pytest.raises(ValueError, match="no direction called 'up'"):
        layouts.direction("up")


def test_a_sound_can_be_placed_and_moved():
    with nl.theme(channels="5.1"):
        m = sound.Mix(4.0)
    m.place(_noise(1), 0.0, pan="rear left", track="fx")
    first = m.bus[:SR]
    assert np.sqrt((first[:, 4] ** 2).mean()) > 5 * np.sqrt((first[:, :4] ** 2).mean())   # it sits behind, left
    m2 = sound.Mix(3.0, layout="5.1")
    m2.place(_noise(3), 0.0, pan=([0, 3], [-90, 90]), track="car")                     # drives past, left to right
    y = m2.bus
    early, late = y[: SR // 2], y[-SR // 2:]
    assert (early[:, [0, 4]] ** 2).sum() > 10 * (early[:, [1, 5]] ** 2).sum()
    assert (late[:, [1, 5]] ** 2).sum() > 10 * (late[:, [0, 4]] ** 2).sum()
    assert m2.events[0]["pan"] == [[0, 3], [-90, 90]] and m2.events[0]["track"] == "car"


def test_tracks_mute_solo_volume_and_automation():
    m = sound.Mix(2.0, layout="stereo")
    one = np.ones((SR * 2, 2), np.float32) * 0.1
    m.place(one, 0, track="music")
    m.place(one, 0, track="dialogue")
    assert np.allclose(m.bus[0], 0.2)
    m.track("music", gain_db=-6.0206)
    assert np.allclose(m.bus[0], 0.15, atol=1e-4)
    m.track("dialogue", solo=True)
    assert np.allclose(m.bus[0], 0.1)                                   # solo: only the soloed track plays
    m.track("dialogue", solo=False, mute=True)
    assert np.allclose(m.bus[0], 0.05, atol=1e-4)
    m.track("dialogue", mute=False)
    m.track("music", gain_db=0, automation=([0, 1], [0, -120]))        # music fades out over the first second
    assert np.allclose(m.bus[0], 0.2) and np.allclose(m.bus[-1], 0.1, atol=1e-4)
    with pytest.raises(ValueError, match="times in order"):
        m.track("music", automation=([1, 0], [0, 0]))


@needs_ffmpeg
def test_buses_come_out_as_stems_that_add_up(tmp_path):
    m = sound.Mix(3.0, layout="5.1")
    m.track("door", bus="effects")
    m.track("rain", bus="effects")
    m.place(_noise(1, 2), 0.5, track="door", pan="left")
    m.place(_noise(3, 3), 0.0, track="rain", gain_db=-12)
    m.place(_noise(2, 4), 1.0, track="dialogue")
    st = m.stems()
    assert set(st) == {"effects", "dialogue"}
    assert np.allclose(st["effects"] + st["dialogue"], m.bus, atol=1e-6)
    r = m.render(target_lufs=-24, ceiling_db=-2)
    k = np.float32(10 ** (r.gain_db / 20))
    assert np.allclose(sum(r.stems.values()), m.bus * k, atol=1e-5)    # stems at the mix's gain, before its limiter
    r.stems_plan(tmp_path, bits=32).apply()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["dialogue.wav", "effects.wav"]
    assert _probe(tmp_path / "effects.wav")["channel_layout"] == "5.1"


def test_stems_need_tracks():
    r = sound.MixResult(np.zeros((10, 2), np.float32), SR, {"integrated_lufs": None}, 0.0, [], pd.DataFrame())
    with pytest.raises(ValueError, match="no stems"):
        r.stems_plan("x")


@needs_ffmpeg
def test_a_rendered_cut_gives_its_stems(tmp_path):
    tl = nl.Timeline(size=(320, 180)).song(nl.example("song")).add(nl.example("clip"), seconds=3, voice=True)
    with pytest.raises(ValueError, match="render the cut first"):
        tl.stems_plan(tmp_path)
    tl.plan(tmp_path / "cut.mp4").apply()
    tl.stems_plan(tmp_path / "stems").apply()
    assert sorted(p.name for p in (tmp_path / "stems").iterdir()) == ["dialogue.wav", "music.wav"]


@pytest.mark.parametrize("cmd", ["mcp", "doctor", "tools", "protected"])
def test_every_command_answers_help_without_running(cmd, capsys):
    from niveuler.__main__ import main
    assert main([cmd, "--help"]) == 0
    assert capsys.readouterr().out.startswith(f"usage: niveuler {cmd}")


@pytest.mark.parametrize("change, says", [
    ({"title_position": "middle"}, "title_position must be one of center, lower-third, top"),
    ({"title_color": "notacolour"}, "title_color must be a colour"),
    ({"fps": -3}, "fps must be a number above 0"),
    ({"frame": (0, 10)}, "frame must be (width, height)"),
    ({"master": ".avi"}, "master must be one of .mov"),
    ({"fade": -1}, "fade must be a number of 0 or more"),
    ({"loudness": "loud"}, "loudness must be a number from -70 to 0 or None"),
])
def test_a_bad_theme_is_refused_when_set(change, says):
    with pytest.raises(ValueError, match=re.escape(says)):
        nl.set_theme(**change)
    assert nl.set_theme().fps == 25.0                               # nothing half-applied

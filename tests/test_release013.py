# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""0.1.3, the sound release: channel layouts from mono to 7.1 (D63)."""
import json
import subprocess

import numpy as np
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

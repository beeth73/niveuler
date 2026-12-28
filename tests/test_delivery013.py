# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""0.1.3: AC-3 and E-AC-3 delivery, and the fold-down for destinations that play fewer channels (D69)."""
import json
import subprocess

import numpy as np
import pytest

import niveuler as nl
from niveuler import _render, audio, layouts, sound

from .conftest import needs_ffmpeg

SR = 48000


def tones(seconds=3.0, layout="5.1"):
    """A different tone in every channel (silence in the LFE), so where each channel lands can be heard."""
    lay = layouts.get(layout)
    t = np.arange(int(seconds * SR)) / SR
    x = np.stack([0.15 * np.sin(2 * np.pi * (300 + 200 * i) * t) for i in range(lay.n)], 1).astype(np.float32)
    if lay.index("LFE") is not None:
        x[:, lay.index("LFE")] = 0
    return x


@pytest.fixture(autouse=True)
def _theme():
    nl.set_theme()
    yield
    nl.set_theme()


def test_delivered_layout_folds_down_and_never_spreads():
    assert layouts.delivered("5.1").name == "5.1"
    assert layouts.delivered("5.1", "stereo").name == "stereo"
    assert layouts.delivered("stereo", "5.1").name == "stereo"           # nothing invented
    assert layouts.delivered("7.1", None, "ac3").name == "5.1"
    assert layouts.delivered("7.1", "stereo", "ac3").name == "stereo"    # the narrower cap wins
    assert layouts.delivered("5.1", None, "aac").name == "5.1"


def test_theme_settings_are_checked():
    nl.set_theme(max_channels="Stereo", audio_codec="ac3")
    from niveuler.theme import get
    assert get().max_channels == "stereo" and get().audio_codec == "ac3"
    with pytest.raises(ValueError, match="max_channels"):
        nl.set_theme(max_channels="9.1")
    with pytest.raises(ValueError, match="audio_codec"):
        nl.set_theme(audio_codec="dts")
    nl.set_theme("instagram")
    assert get().max_channels == "stereo"
    nl.set_theme("cinema")
    assert get().max_channels is None


def test_mix_folds_down_before_loudness():
    m = sound.Mix(3.0, layout="5.1")
    m.place(tones(), 0.0, track="music")
    r = m.render(target_lufs=-14.0, deliver="stereo")
    assert r.layout == "stereo" and r.audio.shape[1] == 2
    assert abs(r.loudness["integrated_lufs"] + 14.0) < 0.6                # set on what is delivered
    assert any("delivered in stereo" in n and "ITU" in n for n in r.notes)
    assert all(st.shape[1] == 2 for st in r.stems.values())
    assert np.allclose(sum(r.stems.values()), r.audio, atol=0.02)
    same = m.render(target_lufs=-14.0, deliver=None)
    assert same.layout == "5.1" and not any("delivered" in n for n in same.notes)


def test_mix_follows_the_theme_cap_and_the_codec():
    nl.set_theme("instagram", channels="5.1")
    m = sound.Mix(2.0)
    m.place(tones(2.0), 0.0)
    assert m.render().layout == "stereo"
    nl.set_theme()                                  # back to the defaults: no cap from the destination
    nl.set_theme(channels="7.1")
    m = sound.Mix(2.0)
    m.place(tones(2.0, "7.1"), 0.0)
    r = m.render(codec="ac3")
    assert r.layout == "5.1" and any("AC-3 carries at most 5.1" in n for n in r.notes)


def test_codec_choice_and_containers(tmp_path):
    assert _render.audio_codec(tmp_path / "a.mp4") == "aac"
    assert _render.audio_codec(tmp_path / "a.mov") == "pcm"
    nl.set_theme(audio_codec="ac3")
    assert _render.audio_codec(tmp_path / "a.mov") == "ac3"
    nl.set_theme(audio_codec="pcm")
    with pytest.raises(ValueError, match="cannot carry pcm"):
        _render.audio_codec(tmp_path / "a.mp4")


def test_ac3_metadata_matches_the_mix():
    nl.set_theme("cinema")
    a = _render.audio_args("ac3", "5.1")
    assert a[:4] == ["-c:a", "ac3", "-b:a", "640k"]
    assert a[a.index("-dialnorm") + 1] == "-24"
    for k in ("-center_mixlev", "-surround_mixlev", "-loro_cmixlev", "-loro_surmixlev"):
        assert a[a.index(k) + 1] == "0.707"
    stereo = _render.audio_args("eac3", "stereo")
    assert "-center_mixlev" not in stereo and stereo[3] == "224k"
    nl.set_theme(loudness=-40.0)
    assert _render.audio_args("ac3", "stereo")[5] == "-31"                # held to AC-3's range
    nl.set_theme(loudness=None)
    assert "-dialnorm" not in _render.audio_args("ac3", "stereo")
    with pytest.raises(ValueError, match="at most 5.1"):
        _render.audio_args("ac3", "7.1")


def _probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                        "stream=codec_name,channels", "-of", "json", str(path)], capture_output=True, text=True)
    return [(s["codec_name"], s["channels"]) for s in json.loads(r.stdout)["streams"]]


def _decode(path, ch, *extra):
    r = subprocess.run(["ffmpeg", "-v", "error", *extra, "-i", str(path), "-f", "f32le", "-ar", str(SR), "-ac",
                        str(ch), "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, ch)


@needs_ffmpeg
def test_ac3_file_folds_down_on_a_tv_as_niveuler_does(tmp_path):
    """A decoder's own stereo of the AC-3 file (from the mix levels in it) has the ITU shape niveuler uses;
    with the encoder's default levels it does not (the centre lands 1.5 dB lower, the surrounds 3 dB lower)."""
    f = tmp_path / "mix.ac3"
    audio.write_plan(tones(), f).apply()
    assert _probe(f) == [("ac3", 6)]
    six, tv = _decode(f, 6), _decode(f, 2, "-downmix", "stereo")
    ours = layouts.fold_down(six, "5.1")
    n = min(len(tv), len(ours))
    a, b = tv[:n].ravel(), ours[:n].ravel()
    resid = a - (a @ b) / (b @ b) * b                     # the decoder also lowers the whole fold to avoid clipping
    assert 20 * np.log10(np.linalg.norm(resid) / np.linalg.norm(a)) < -40
    with pytest.raises(ValueError, match="at most 5.1"):
        audio.write_plan(tones(1.0, "7.1"), tmp_path / "x.ac3")


@needs_ffmpeg
def test_cinema_film_in_ac3_lands_on_its_level(tmp_path):
    out = tmp_path / "film.mp4"
    nl.set_theme("cinema", master=".mp4", audio_codec="ac3")
    tl = nl.Timeline(size=(320, 180)).song(nl.example("song"))
    tl.add(nl.example("photo"), seconds=2).add(nl.example("clip"), seconds=2, voice=True)
    p = tl.plan(out, overwrite=True)
    p.apply()
    assert _probe(out) == [("ac3", 6)]
    lo = audio.loudness(_decode(out, 6), SR)
    assert abs(lo["integrated_lufs"] + 24.0) < 1.0
    assert "no problems found" in str(p.check)


@needs_ffmpeg
def test_instagram_takes_a_51_mix_as_stereo(tmp_path):
    nl.set_theme("instagram", channels="5.1")
    tl = nl.Timeline(size=(180, 320)).song(nl.example("song"))
    tl.add(nl.example("photo"), seconds=2).add(nl.example("clip"), seconds=2, voice=True)
    out = tmp_path / "reel.mp4"
    p = tl.plan(out, overwrite=True)
    p.apply()
    assert _probe(out) == [("aac", 2)]
    assert any("delivered in stereo" in n for n in tl.notes)
    assert tl.mixed.layout == "stereo"
    assert "no problems found" in str(p.check)


@needs_ffmpeg
def test_71_in_eac3_is_delivered_in_51_with_a_note(tmp_path):
    nl.set_theme("cinema", channels="7.1", audio_codec="eac3")
    tl = nl.Timeline(size=(320, 180)).song(nl.example("song"))
    tl.add(nl.example("clip"), seconds=2)
    out = tmp_path / "film.mkv"
    tl.plan(out, overwrite=True).apply()
    assert _probe(out) == [("eac3", 6)]
    assert any("E-AC-3 carries at most 5.1" in n for n in tl.notes)

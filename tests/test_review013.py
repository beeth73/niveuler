# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""0.1.3 review round (D74): each test is one finding of the code review or of Pompo and Gene, failing before."""
import json

import numpy as np
import pandas as pd
import pytest

import niveuler as nl
from niveuler import audio, layouts, sfx, sound, spatial

from .conftest import needs_ffmpeg

SR = 48000


def three_thuds(sr=SR):
    x = np.zeros(int(1.2 * sr), np.float32)
    for at, amp, sharp in ((0.25, 0.6, 38), (0.55, 0.8, 300), (0.85, 0.7, 60)):   # the middle one rises fastest
        t = np.arange(int(0.12 * sr)) / sr
        i = int(at * sr)
        x[i:i + len(t)] += amp * np.sin(2 * np.pi * 95 * t) * np.exp(-t * sharp) * np.minimum(1, t * 2000)
    return x


def test_attack_is_the_first_hit_not_the_steepest():
    attack, peak = sfx.hit_points(three_thuds(sfx.HSR), sfx.HSR)
    assert abs(attack - 0.25) < 0.01


def test_a_named_place_snaps_to_the_rooms_own_speaker():
    assert layouts.place("5.1", "rear left") == -110 and layouts.place("7.1", "rear left") == -150
    assert layouts.place("5.1", -135) == -135 and layouts.place("7.1", "behind") == 180
    m = sound.Mix(1.0, layout="5.1")
    m.place(np.ones((SR // 2, 1), np.float32) * 0.1, 0.0, pan="rear left")
    rms = np.sqrt((m.bus ** 2).mean(0))
    assert rms[5] < 1e-6 and rms[4] > 0                                  # nothing in the rear right


def test_credits_mix_pack_made_and_own_sounds(tmp_path):
    pack = tmp_path / "pack"
    pack.mkdir()
    audio.write_plan(three_thuds(), pack / "door.wav").apply()
    (pack / "LICENCES.txt").write_text("door.wav: CC-BY 4.0, by A. Foley\n")
    lib = nl.sfx.register(pack)
    ev = pd.DataFrame([{"source": "door.wav", "licence": "CC-BY 4.0"},
                       {"source": sfx.GENERATED + "model x: a door", "licence": "CC0"},
                       {"source": str((pack / "door.wav").resolve()), "licence": "CC-BY 4.0"},
                       {"source": "/elsewhere/rain.wav", "licence": "CC0"}])
    got = nl.sfx.credits(ev, lib)                                          # crashed with AttributeError before
    assert any(g.startswith("door.wav") and "CC-BY" in g for g in got)
    assert "model x: a door (CC0)" in got and "rain.wav: CC0" in got
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=2)
    tl.sound(lib.table.iloc[0], 0.5, pack=lib)
    assert tl.cues[0].licence and "CC-BY" in tl.cues[0].licence


def test_place_does_not_sum_the_mix_and_automation_with_bus_effects_works():
    m = sound.Mix(2.0)
    calls = []
    real = m.stems
    m.stems = lambda: calls.append(1) or real()                         # type: ignore[method-assign]
    for k in range(5):
        m.place(np.zeros((100, 2), np.float32), k * 0.1)
    assert not calls
    m = sound.Mix(2.0)
    m.place(np.random.default_rng(0).standard_normal((SR, 2)).astype(np.float32) * 0.1, 0.0, track="music")
    m.track("music", automation=([0.5, 1.0], [0, -12]))
    m.bus_effects("music", ["hall"])
    assert m.render(target_lufs=None).audio.shape == (2 * SR, 2)        # TypeError: unhashable before


def test_a_long_prompt_saves_and_loads(tmp_path):
    f = tmp_path / "s.wav"
    audio.write_plan(three_thuds(), f).apply()

    class Made:
        path, note, licence = f, {"prompt": "x"}, "CC0"
        source = sfx.GENERATED + "m: " + "door " * 120
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=2).sound(Made(), 0.5)
    back = nl.Timeline.load(json.loads(json.dumps(tl.to_dict(), default=str)))
    assert len(back.cues[0].credit) <= 500


def test_bad_timeline_values_are_value_errors(tmp_path):
    f = tmp_path / "s.wav"
    audio.write_plan(three_thuds(), f).apply()
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=2).sound(f, 0.5, pan=np.float32(30))
    assert tl.cues[0].pan == 30.0
    d = tl.to_dict()
    for bad in ({"sounds": [{**d["sounds"][0], "pan": [[0, 1], [None, 2]]}]}, {"grade": {"look": 5}},
                {"grade": {"strength": "a lot"}}):
        with pytest.raises(ValueError):
            nl.Timeline.load({**d, **bad})


def test_an_agent_lut_is_refused_before_it_is_read(tmp_path, monkeypatch):
    opened = []
    from niveuler import grade
    monkeypatch.setattr(grade, "read_cube", lambda p: opened.append(p))
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(nl.example("folder")))
    d = nl.Timeline(size=(320, 180)).to_dict()
    d["shots"] = [{"source": str(nl.example("photo")), "start": 0, "seconds": 2, "still": True, "sound": False,
                   "voice": False, "lut": str(tmp_path / "secret.cube")}]
    with pytest.raises(PermissionError):
        nl.Timeline.load(d, from_agent=True)
    assert not opened


def test_mono_ambix_decode_is_the_omni_part():
    n = np.random.default_rng(1).standard_normal(SR).astype(np.float32) * 0.1
    for ang in (0, 180):
        m = spatial.decode(spatial.encode(n, ang), "mono")[:, 0]
        assert np.allclose(m, n, atol=1e-5)


@needs_ffmpeg
def test_cut_off_effects_are_said_and_mono_cues_keep_their_level(tmp_path):
    f = tmp_path / "tone.wav"
    audio.write_plan((0.1 * np.sin(2 * np.pi * 440 * np.arange(2 * SR) / SR)).astype(np.float32)[:, None], f).apply()
    assert audio.read(f, channels=1).shape[1] == 1
    nl.set_theme(loudness=None)
    try:
        tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=3).sound(f, 2.0, align="start",
                                                                                     gain_db=0, pan=0)
        tl.plan(tmp_path / "a.mov", overwrite=True).apply()
    finally:
        nl.set_theme()
    assert any("past the end of the cut" in n for n in tl.notes)
    x = audio.read(tmp_path / "a.mov", channels=2)
    held = x[int(2.2 * SR):int(2.8 * SR)]
    assert abs(20 * np.log10(np.abs(held).max() / 0.1) - 20 * np.log10(np.sqrt(0.5))) < 0.5   # -3 dB each side


def test_google_fonts_second_call_is_offline_when_a_weight_is_missing(tmp_path, monkeypatch):
    from niveuler import fonts
    monkeypatch.setattr(fonts, "_own", lambda: tmp_path)
    folder = tmp_path / "google" / fonts._slug("Only Regular")
    folder.mkdir(parents=True)
    (folder / "source.json").write_text(json.dumps({"family": "Only Regular", "weights": [400],
                                                    "asked_weights": [400, 700], "italic": False}))
    monkeypatch.setattr(fonts, "_get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network")))
    assert fonts.google("Only Regular") == "Only Regular"

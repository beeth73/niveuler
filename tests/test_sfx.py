# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import json

import numpy as np
import pytest

from niveuler import audio, sfx, sound
from niveuler.plan import PlanRefused

from .conftest import needs_ffmpeg

pytestmark = needs_ffmpeg
SR = audio.SR


def click_after(silence_s, length_s=0.6):
    n = int(length_s * SR)
    x = np.zeros(n, np.float32)
    i = int(silence_s * SR)
    k = np.arange(int(0.02 * SR))
    x[i:i + len(k)] = 0.8 * np.sin(2 * np.pi * 2000 * k / SR) * np.exp(-k / 150)
    return x


def whoosh(peak_s=0.4, length_s=0.8, seed=1):
    t = np.arange(int(length_s * SR)) / SR
    shape = np.exp(-0.5 * ((t - peak_s) / 0.12) ** 2)
    return (0.5 * shape * np.random.default_rng(seed).standard_normal(len(t))).astype(np.float32)


@pytest.fixture
def pack(tmp_path):
    d = tmp_path / "sfx"
    d.mkdir()
    audio.write_plan(click_after(0.2), d / "shutter_click.wav").apply()
    audio.write_plan(whoosh(), d / "whoosh-soft.wav").apply()
    (d / "LICENCES.txt").write_text("shutter_click.wav  \"Shutter\", test maker  example.org/shutter  CC0 1.0\n")
    return d


def test_register_reads_licences_tags_and_hit_points(pack):
    lib = sfx.register(pack)
    t = lib.table.set_index("path")
    assert t.at["shutter_click.wav", "licence"] == "CC0 1.0"
    assert "example.org/shutter" in t.at["shutter_click.wav", "credit"]
    assert t.at["shutter_click.wav", "attack_s"] == pytest.approx(0.2, abs=0.006)
    assert t.at["whoosh-soft.wav", "peak_s"] == pytest.approx(0.4, abs=0.04)
    assert t.at["whoosh-soft.wav", "tags"] == ["whoosh", "soft"]
    assert list(lib.unlicensed().path) == ["whoosh-soft.wav"]
    assert "NO LICENCE" in str(lib)
    json.dumps(lib.to_dict())


def test_find(pack):
    lib = sfx.register(pack)
    assert list(lib.find("shutter").path) == ["shutter_click.wav"]
    assert list(lib.find("WHOOSH", "soft").path) == ["whoosh-soft.wav"]
    assert lib.find("thunder").empty


def test_place_lands_the_hit_on_the_time(pack):
    lib = sfx.register(pack)
    mix = sound.Mix(3.0)
    click = lib.find("shutter").iloc[0]
    ev = sfx.place(mix, lib, click, 1.0, gain_db=0)
    assert ev["licence"] == "CC0 1.0" and ev["at_s"] == pytest.approx(0.8, abs=0.006)
    mono = np.abs(mix.bus[:, 0])
    first = np.argmax(mono > 0.05) / SR
    assert first == pytest.approx(1.0, abs=0.005)  # the click is at 1.0 s, not 0.8 s


def test_whoosh_aligns_on_its_peak(pack):
    lib = sfx.register(pack)
    mix = sound.Mix(3.0)
    sfx.place(mix, lib, lib.find("whoosh").iloc[0], 1.5, align="peak", gain_db=0, fade_out=0)
    e = np.convolve(np.abs(mix.bus[:, 0]), np.ones(960) / 960, mode="same")
    assert np.argmax(e) / SR == pytest.approx(1.5, abs=0.05)


def test_on_times_and_credits(pack):
    lib = sfx.register(pack)
    mix = sound.Mix(5.0)
    evs = sfx.on_times(mix, lib, lib.find("shutter").iloc[0], [1.0, 2.0, 3.0], gain_db=-12)
    assert len(evs) == 3
    out = mix.render()
    lines = sfx.credits(out.events, lib)
    assert lines == ['shutter_click.wav: "Shutter", test maker  example.org/shutter (CC0 1.0)']


def test_place_by_short_id_and_max_length(pack):
    lib = sfx.register(pack)
    mix = sound.Mix(2.0)
    sid = lib.find("whoosh").iloc[0].short_id
    ev = sfx.place(mix, lib, sid, 1.0, align="peak", max_s=0.1)
    assert ev["length_s"] == pytest.approx(lib.find("whoosh").iloc[0].peak_s + 0.1, abs=0.01)
    with pytest.raises(KeyError):
        sfx.place(mix, lib, "zzzzzz", 1.0)


def test_the_pack_is_protected_after_register(pack):
    sfx.register(pack)
    with pytest.raises(PlanRefused, match="holds originals"):
        audio.write_plan(np.zeros((10, 2), np.float32), pack / "new.wav").apply()


def test_parse_licences_handles_tabs_and_noise():
    got = sfx.parse_licences("a.wav\tMe\tCC-BY 4.0\nnot a line\n\nb.ogg   Someone   example.org   Public domain\n")
    assert got == {"a.wav": {"licence": "CC-BY 4.0", "credit": "Me"},
                   "b.ogg": {"licence": "Public domain", "credit": "Someone  example.org"}}

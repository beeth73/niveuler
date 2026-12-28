# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""0.1.3: the critic for surround sound (D70). Each file is built with one fault on purpose."""
import numpy as np

import niveuler as nl
from niveuler import audio, critique, layouts

from .conftest import needs_ffmpeg

SR = 48000
pytestmark = needs_ffmpeg


def noise(seconds=4.0, seed=0, level=0.1):
    return (np.random.default_rng(seed).standard_normal(int(seconds * SR)) * level).astype(np.float32)


def tone(hz, seconds=4.0, level=0.2):
    t = np.arange(int(seconds * SR)) / SR
    return (level * np.sin(2 * np.pi * hz * t)).astype(np.float32)


def five_one(**ch):
    """A 5.1 array: every speaker gets its own noise unless given (None = silence)."""
    lay = layouts.get("5.1")
    x = np.zeros((int(4.0 * SR), 6), np.float32)
    for k, name in enumerate(lay.speakers):
        v = ch.get(name, "noise")
        if isinstance(v, str):
            v = noise(seed=k) if name != "LFE" else np.zeros(len(x), np.float32)
        if v is not None:
            x[:, k] = v
    return x


def review(tmp_path, x, name="mix.flac", **rules):
    f = tmp_path / name
    audio.write_plan(x, f).apply()
    nl.set_theme(loudness=None)
    try:
        return critique.review(f, critique.Rules(**rules))
    finally:
        nl.set_theme()


def kinds(r):
    return set(r.issues.kind)


def test_a_clean_51_mix_passes_and_reports_each_speaker(tmp_path):
    r = review(tmp_path, five_one())
    assert r.ok and kinds(r) == set(), r
    assert list(r.channels.speaker) == ["FL", "FR", "FC", "LFE", "BL", "BR"]
    assert (r.channels[r.channels.speaker != "LFE"].rms_db > -30).all()
    assert r.loudness["layout"] == "5.1" and r.loudness["stereo_lufs"] is not None
    assert "folded to stereo" in str(r)


def test_front_only_mix_is_a_look_not_a_problem(tmp_path):
    r = review(tmp_path, five_one(BL=None, BR=None))
    assert r.ok
    row = r.issues[r.issues.kind == "silent channel"].iloc[0]
    assert row.severity == "look" and "BL, BR" in row.detail and "front only" in row.detail
    assert "LFE" not in row.detail                                       # an empty LFE is normal


def test_a_pair_out_of_phase_is_a_problem(tmp_path):
    n = noise(seed=9)
    r = review(tmp_path, five_one(FL=n, FR=-n))
    assert not r.ok and "phase" in kinds(r)
    assert "FL/FR" in r.issues[r.issues.kind == "phase"].iloc[0].detail


def test_centre_against_the_fronts_cancels_in_the_fold_down(tmp_path):
    n = noise(seed=3)
    r = review(tmp_path, five_one(FL=n * 0.707, FR=n * 0.707, FC=-n, BL=None, BR=None))
    assert "fold-down" in kinds(r) and not r.ok
    assert r.loudness["stereo_lufs"] is None or r.loudness["stereo_lufs"] < -40


def test_lfe_above_the_crossover_and_bass_only_in_the_lfe(tmp_path):
    r = review(tmp_path, five_one(LFE=tone(1000)))
    assert any("above 120 Hz" in d for d in r.issues[r.issues.kind == "lfe"].detail)
    quiet = {k: noise(seed=i, level=0.01) for i, k in enumerate(("FL", "FR", "FC", "BL", "BR"))}
    r = review(tmp_path, five_one(LFE=tone(50, level=0.5), **quiet), name="bass.flac")
    assert any("stereo fold-down leaves out" in d for d in r.issues[r.issues.kind == "lfe"].detail)
    assert r.issues[r.issues.kind == "lfe"].severity.eq("look").all()


def test_fold_down_that_clips_is_a_problem(tmp_path):
    t = tone(440, level=0.7)
    r = review(tmp_path, five_one(FL=t, FR=t, FC=t, BL=t, BR=t))
    assert "fold-down clip" in kinds(r) and not r.ok
    assert r.loudness["stereo_true_peak_db"] > 0


def test_quad_and_71_are_checked_too(tmp_path):
    for name in ("quad", "7.1"):
        lay = layouts.get(name)
        x = np.stack([noise(seed=k) for k in range(lay.n)], 1)
        if lay.index("LFE") is not None:
            x[:, lay.index("LFE")] = 0
        r = review(tmp_path, x, name=f"{name}.flac")
        assert r.channels is not None and len(r.channels) == lay.n and r.ok, r


def test_stereo_files_are_untouched(tmp_path):
    r = review(tmp_path, np.stack([noise(), noise(seed=1)], 1), name="st.flac")
    assert r.channels is None and "layout" not in r.loudness
    assert "channels" not in r.to_dict()


def test_render_keeps_the_fold_down_under_the_ceiling(tmp_path):
    """A loud mix in every speaker met its own ceiling but folded to stereo at +1.3 dBTP (found 2026-12-28)."""
    from niveuler import sound
    song = audio.read(nl.example("song"), dur=6)

    def room(**theme):
        nl.set_theme(**theme)
        m = sound.Mix(6.0, layout="5.1")
        for ang in (-30, 30, 0, -110, 110):
            m.place(song, 0, pan=ang, track="music")
        return m.render()
    try:
        bare = room(protect_fold_down=False)
        guarded = room()
    finally:
        nl.set_theme()
    tv = lambda r: audio.loudness(layouts.fold_down(r.audio))["true_peak_db"]   # noqa: E731
    assert tv(bare) > 0.0
    assert tv(guarded) <= -1.0 + 0.15
    assert any("stereo fold-down" in n for n in guarded.notes)
    assert abs(guarded.loudness["integrated_lufs"] - bare.loudness["integrated_lufs"]) < 1.0
    stereo = sound.Mix(2.0, layout="stereo")
    stereo.place(song[: 2 * SR], 0)
    assert not any("fold-down" in n for n in stereo.render().notes)

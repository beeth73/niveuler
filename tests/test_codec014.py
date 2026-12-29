# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""One codec table for a film's sound and a sound file alike (0.1.4): the same options as the two copies it
replaced, and the old names still read the same."""
import pytest

import niveuler as nl
from niveuler import _codec, _render, audio, sound


def test_the_old_names_read_the_same():
    assert {".m4a", ".aac", ".mp3", ".opus", ".ac3", ".eac3"} == audio.LOSSY
    assert audio.FORMAT_MAX == {".mp3": "stereo", ".ac3": "5.1", ".eac3": "5.1"}
    assert audio.OUT_FORMATS[".m4a"] == "AAC in M4A" and len(audio.OUT_FORMATS) == 10
    assert audio.OPUS_RATES == {1: "96k", 2: "160k", 4: "256k", 6: "384k", 8: "512k"}
    assert _render.AC3_RATES["ac3"][6] == "640k" and _render.AC3_RATES["eac3"][2] == "224k"
    assert _render.CODEC_CONTAINERS["pcm"] == (".mov", ".mkv") and ".webm" in _render.CODEC_CONTAINERS["opus"]
    assert sound.CODEC_NAMES["alac"] == "Apple Lossless" and _codec.name("libopus") == "Opus"
    assert _codec.name("nothing") == "AAC" and _render.aac_rate("5.1") == "512k"


@pytest.mark.parametrize("codec,suffix,bits,film,want", [
    ("pcm", ".wav", 24, False, ["-c:a", "pcm_s24le"]),
    ("pcm", ".aif", 16, False, ["-c:a", "pcm_s16be"]),
    ("pcm", ".wav", 32, False, ["-c:a", "pcm_f32le"]),
    ("pcm", "", 16, True, ["-c:a", "pcm_s24le"]),                     # a film's PCM is always 24-bit
    ("flac", ".flac", 24, False, ["-c:a", "flac", "-sample_fmt", "s32", "-bits_per_raw_sample", "24"]),
    ("alac", ".m4a", 16, False, ["-c:a", "alac", "-sample_fmt", "s16p"]),
    ("aac", ".m4a", 24, False, ["-c:a", "aac", "-b:a", "320k"]),
    ("mp3", ".mp3", 24, False, ["-c:a", "libmp3lame", "-b:a", "320k"]),
    ("opus", ".opus", 24, False, ["-c:a", "libopus", "-b:a", "160k"]),
    ("opus", "", 24, True, ["-c:a", "libopus", "-b:a", "160k", "-ar", "48000"]),
])
def test_options_match_what_each_copy_gave(codec, suffix, bits, film, want):
    assert _codec.sound_args(codec, "stereo", bits=bits, suffix=suffix, film=film) == want


def test_surround_and_limits():
    assert _codec.sound_args("opus", "5.1")[4:6] == ["-mapping_family", "1"]
    with nl.theme("broadcast"):
        assert _render.audio_args("ac3", "5.1") == _codec.sound_args("ac3", "5.1", film=True, loudness=-23)
    for codec, layout in (("ac3", "7.1"), ("mp3", "5.1")):
        with pytest.raises(ValueError, match="at most"):
            _codec.sound_args(codec, layout)
    for codec in ("flac", "alac"):
        with pytest.raises(ValueError, match="whole numbers"):
            _codec.sound_args(codec, "stereo", bits=32)
    assert all(c in _codec.SOUND for c, _ in _codec.FILES.values())


def test_critic_dissolve_thresholds_are_rules():
    from niveuler.critique import Rules
    r = Rules()
    assert (r.dissolve_min_s, r.dissolve_max_s, r.dissolve_change, r.dissolve_hold, r.title_area) == \
        (0.5, 3.0, 0.2, 0.3, 0.3)                        # Moonlight's numbers, now named and changeable
    Rules(dissolve_min_s=1.0, dissolve_max_s=6.0, dissolve_change=0.35)
    for bad in ({"dissolve_min_s": 4.0, "dissolve_max_s": 2.0}, {"dissolve_change": 0}, {"title_area": True}):
        with pytest.raises(ValueError):
            Rules(**bad)


def test_each_source_is_probed_once_until_it_changes(tmp_path, monkeypatch):
    import os
    import shutil

    from niveuler import _ff, _probe
    clip = tmp_path / "clip.mp4"
    shutil.copy(nl.example("clip"), clip)
    runs = []
    real = _ff.run
    monkeypatch.setattr(_ff, "run", lambda cmd, **kw: (runs.append(cmd[0]), real(cmd, **kw))[1])
    a = _probe.ffprobe(clip)
    a["format"]["duration"] = "changed by a caller"
    b = _probe.ffprobe(clip)
    assert runs.count("ffprobe") == 1 and b["format"]["duration"] != "changed by a caller"
    os.utime(clip, ns=(1, 1))                            # the file changed
    _probe.ffprobe(clip)
    assert runs.count("ffprobe") == 2


def test_a_peak_correction_limits_the_same_bus_again(tmp_path, monkeypatch):
    """Rendering a bus leaves it as it was, so a correction re-limits it lower without reading any sound twice."""
    import numpy as np

    from niveuler import _render, audio
    tl = nl.scan(nl.example("folder")).nl.timeline(song=nl.example("song"), seconds=2)
    bus = _render.build_bus(tl)
    reads = []
    real = audio.read
    monkeypatch.setattr(audio, "read", lambda *a, **k: (reads.append(a), real(*a, **k))[1])
    _render.render_bus(tl, bus, tmp_path / "a.wav", -1.0)
    first = tl.mixed.audio.copy()
    _render.render_bus(tl, bus, tmp_path / "b.wav", -1.0)
    assert np.array_equal(first, tl.mixed.audio) and not reads
    _render.render_bus(tl, bus, tmp_path / "c.wav", -6.0)
    peak = 20 * np.log10(np.abs(tl.mixed.audio).max())
    assert peak <= -6.0 + 0.05

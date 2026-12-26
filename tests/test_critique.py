# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import pytest

from niveuler import critique

from .conftest import ffmpeg, needs_ffmpeg

pytestmark = needs_ffmpeg


def colour_film(path, segments, volume_db=-20.0):
    """A film of solid-colour shots, e.g. [("red", 1.5), ("black", 0.8)], with a tone under it."""
    inputs, labels = [], []
    for i, (c, d) in enumerate(segments):
        inputs += ["-f", "lavfi", "-i", f"color=c={c}:size=320x180:rate=25:duration={d}"]
        labels.append(f"[{i}:v]")
    total = sum(d for _, d in segments)
    n = len(segments)
    inputs += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={total}:sample_rate=48000"]
    fc = "".join(labels) + f"concat=n={n}:v=1:a=0[v];[{n}:a]volume={volume_db}dB[a]"
    ffmpeg(*inputs, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(path))
    return path


@pytest.fixture
def film(tmp_path):
    # red 1.5 | black 0.8 | blue 0.24 (a flash) | green 1.5 | white 1.0
    return colour_film(tmp_path / "film.mp4", [("red", 1.5), ("black", 0.8), ("blue", 0.24),
                                               ("green", 1.5), ("white", 1.0)])


def test_finds_cuts_black_and_flash(film):
    r = critique.review(film)
    assert r.duration_s == pytest.approx(5.04, abs=0.1)
    assert len(r.cuts) == 4
    kinds = list(r.issues.kind)
    assert "black" in kinds and "flash" in kinds
    black = r.issues[r.issues.kind == "black"].iloc[0]
    assert black.start_s == pytest.approx(1.5, abs=0.08) and black.end_s == pytest.approx(2.3, abs=0.08)
    flash = r.issues[r.issues.kind == "flash"]
    assert len(flash) == 1  # the black shot is 0.8 s and black anyway; only the blue one is a flash
    assert flash.iloc[0].start_s == pytest.approx(2.3, abs=0.08)
    assert black.severity == "look" and flash.iloc[0].severity == "problem"


def test_a_dip_to_black_alone_is_not_a_problem(tmp_path):
    f = colour_film(tmp_path / "dip.mp4", [("red", 1.5), ("black", 0.4), ("green", 1.5)], volume_db=-14)
    r = critique.review(f, critique.Rules(target_lufs=-30, lufs_tolerance=40))
    assert list(r.issues.kind) == ["black"] and r.ok
    assert "possibly intended" in str(r)


def test_black_at_the_edges_is_a_fade_not_a_problem(tmp_path):
    f = colour_film(tmp_path / "fade.mp4", [("black", 0.5), ("red", 2.0), ("black", 0.5)], volume_db=-14)
    r = critique.review(f, critique.Rules(target_lufs=-30, lufs_tolerance=40))
    assert "black" not in set(r.issues.kind)


def test_loudness_is_measured_and_judged(film):
    r = critique.review(film)
    assert r.loudness["integrated_lufs"] is not None
    assert "loudness" in set(r.issues.kind)  # a -20 dB tone is far from -14 LUFS
    lenient = critique.review(film, critique.Rules(target_lufs=r.loudness["integrated_lufs"]))
    assert "loudness" not in set(lenient.issues.kind)


def test_long_freeze_is_flagged_only_past_the_limit(film):
    assert "freeze" not in set(critique.review(film).issues.kind)  # nothing near 8 s
    strict = critique.review(film, critique.Rules(max_freeze_s=1.0))
    assert "freeze" in set(strict.issues.kind)  # the 1.5 s solid shots are frozen pictures


def test_written_verdict_and_shots(film):
    r = critique.review(film)
    text = str(r)
    assert "film.mp4" in text and "LUFS" in text and "flash" in text
    s = r.shots
    assert len(s) == 5 and s.length_s.sum() == pytest.approx(r.duration_s, abs=0.01)


def test_silent_film(tmp_path):
    out = tmp_path / "silent.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=c=red:size=160x90:rate=25:duration=1", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", str(out))
    r = critique.review(out)
    assert r.loudness["integrated_lufs"] is None and r.ok and r.issues.empty

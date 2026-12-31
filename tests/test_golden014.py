# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Golden outputs (0.1.4): what niveuler makes, compared with what it made when a person last looked and approved.

Unit tests check rules; these check results, so a change that keeps every rule but makes a worse picture or sound
is caught. Each golden is a small number set or picture in tests/golden. They are measured, not hashed, with a
tolerance for the differences between FFmpeg builds and machines. After a deliberate change, look at the new
output, then write the goldens again with NIVEULER_UPDATE_GOLDEN=1 and commit them with the change."""
import json
import os
import subprocess
from pathlib import Path

import numpy as np
import pytest

import niveuler as nl
from niveuler import audio, integrations

from .conftest import needs_ffmpeg, needs_shaping

pytestmark = needs_ffmpeg
GOLDEN = Path(__file__).parent / "golden"
UPDATE = os.environ.get("NIVEULER_UPDATE_GOLDEN") == "1"
SR = audio.SR
needs_blender = pytest.mark.skipif(integrations.blender_path() is None, reason="Blender not installed")


def _golden_numbers(name, got: dict, tol: dict):
    """Compare measured numbers with the golden ones, each within its tolerance; write them when updating."""
    path = GOLDEN / f"{name}.json"
    if UPDATE or not path.exists():
        if not UPDATE:
            pytest.fail(f"no golden {path.name}: look at the output, then run with NIVEULER_UPDATE_GOLDEN=1")
        GOLDEN.mkdir(exist_ok=True)
        path.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        return
    want = json.loads(path.read_text(encoding="utf-8"))
    for k, v in want.items():
        assert got[k] == pytest.approx(v, abs=tol[k]), f"{name}: {k} is {got[k]}, the golden {v} (within {tol[k]})"


def _golden_picture(name, frame: np.ndarray, *, mean=6.0, worst=0.02):
    """Compare a frame with the golden picture: the mean difference in levels, and the share of pixels more than
    40 levels off (a moved edge or a missing stroke shows there, where a mean can hide it)."""
    from PIL import Image
    path = GOLDEN / f"{name}.png"
    if UPDATE or not path.exists():
        if not UPDATE:
            pytest.fail(f"no golden {path.name}: look at the output, then run with NIVEULER_UPDATE_GOLDEN=1")
        GOLDEN.mkdir(exist_ok=True)
        Image.fromarray(frame).save(path, optimize=True)
        return
    want = np.asarray(Image.open(path).convert("RGB"), np.int16)
    assert want.shape == frame.shape, f"{name}: the frame is {frame.shape}, the golden {want.shape}"
    d = np.abs(want - frame.astype(np.int16))
    assert d.mean() <= mean, f"{name}: on average {d.mean():.1f} levels from the golden (at most {mean})"
    off = float((d.max(axis=2) > 40).mean())
    assert off <= worst, f"{name}: {off:.1%} of the picture far from the golden (at most {worst:.0%})"


def _frame(path, t: float) -> np.ndarray:
    """One frame of a film as RGB, read by FFmpeg."""
    w, h = (int(v) for v in subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0",
         str(path)], capture_output=True, text=True, check=True).stdout.strip().split(","))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(h, w, 3)


def _record(seconds=8.0):
    """A stand-in for an old record, the same on every run: a held chord with breaks, hiss and clicks."""
    rng = np.random.default_rng(1904)
    t = np.arange(int(seconds * SR)) / SR
    music = sum(0.12 * np.sin(2 * np.pi * f * t) for f in (220, 277.2, 329.6)) * (np.sin(np.pi * t / 2) ** 2)
    hiss = 0.01 * rng.standard_normal(t.size)
    clicks = np.zeros(t.size)
    clicks[rng.integers(0, t.size, 60)] = rng.choice([-0.6, 0.6], 60)
    x = (music + hiss + clicks).astype(np.float32)
    return np.stack([x, x], axis=1)


def test_a_record_is_cleaned_as_it_was():
    c = audio.clean(_record(), amount=0.5)
    got = {"hiss_before": round(c.floor[0], 1), "hiss_after": round(c.floor[1], 1),
           "clicks_before": c.clicks[0], "clicks_after": c.clicks[1], "music_taken": round(c.tonal, 3)}
    _golden_numbers("clean", got, {"hiss_before": 0.5, "hiss_after": 2.0, "clicks_before": 3, "clicks_after": 3,
                                   "music_taken": 0.02})


def _tone(path, hz, db, seconds):
    t = np.arange(int(seconds * SR)) / SR
    x = (10 ** (db / 20) * np.sin(2 * np.pi * hz * t)).astype(np.float32)
    audio.write_plan(np.stack([x, x], axis=1), path).apply()
    return path


def test_a_second_song_comes_in_at_the_first_ones_loudness(tmp_path):
    quiet, loud = _tone(tmp_path / "q.wav", 220, -26, 12), _tone(tmp_path / "l.wav", 330, -14, 12)
    tl = nl.Timeline(size=(320, 180), fps=25).add(nl.example("photo"), seconds=10).song(quiet)
    tl.song(loud, at=5.0, crossfade=1.0)
    out = tmp_path / "songs.mp4"
    tl.plan(out).apply()
    x = audio.read(out)
    before, after = audio.loudness(x[int(2 * SR):int(4 * SR)]), audio.loudness(x[int(6.5 * SR):int(8.5 * SR)])
    step = after["integrated_lufs"] - before["integrated_lufs"]
    assert abs(step) <= 1.0                                         # the rule: no jump at the handover
    _golden_numbers("songs", {"film_lufs": round(audio.loudness(x)["integrated_lufs"], 1), "step_lu": round(step, 1)},
                    {"film_lufs": 1.0, "step_lu": 0.7})


def test_a_layer_moves_along_its_keyframes(tmp_path):
    from PIL import Image
    grey, dot = tmp_path / "grey.png", tmp_path / "dot.png"
    Image.new("RGB", (320, 180), (128, 128, 128)).save(grey)
    Image.new("RGB", (320, 180), (230, 20, 20)).save(dot)
    tl = nl.Timeline(size=(320, 180), fps=25).add(grey, seconds=4)
    tl.layer(dot, 0.0, 4.0, x=([0, 1, 3], [0.2, 0.5, 0.8]), y=([0, 3], [0.3, 0.7]), scale=0.1,
             ease="in out")
    out = tmp_path / "layer.mp4"
    tl.plan(out).apply()
    got = {}
    for t in (0.5, 1.0, 2.0, 3.5):
        f = _frame(out, t).astype(int)
        ys, xs = np.nonzero((f[..., 0] > 180) & (f[..., 1] < 90))
        got[f"x_at_{t}"], got[f"y_at_{t}"] = round(float(xs.mean()) / 320, 3), round(float(ys.mean()) / 180, 3)
    _golden_numbers("layer", got, dict.fromkeys(got, 0.01))


@needs_blender
def test_a_drawing_draws_as_it_did(tmp_path):
    s = nl.scene.drawing(nl.example("photo"), style="lines", seconds=4, draw=2.0, reveal=1.0, size=(320, 180),
                         samples=4)
    clip = s.render(timeout=600)          # a cap for CI's slow runners (0.1.5: renders have no limit by default)
    for t in (1.0, 3.5):                                            # half drawn, then the photograph
        _golden_picture(f"drawing-{t}", _frame(clip, t))


@needs_blender
@needs_shaping                    # the second line is Devanagari: without FriBiDi it is refused, not carved
def test_a_carving_cuts_as_it_did():
    s = nl.scene.carved(["Golden", "मुंबई"], size=(320, 180), seconds=1, samples=4)
    clip = s.render()
    _golden_picture("carved", _frame(clip, 0.5))


def test_a_step_in_loudness_at_a_cut_is_heard_by_the_critic(tmp_path):
    # Indo-Gothic round 1: a second record 9 LU louder than the first jumped out of the film, and no check said so
    quiet, loud = _tone(tmp_path / "q.wav", 220, -24, 12), _tone(tmp_path / "l.wav", 330, -14, 12)

    def jumps(match):
        tl = nl.Timeline(size=(320, 180), fps=25).add(nl.example("photo"), seconds=5)
        tl.add(nl.example("portrait"), seconds=5).song(quiet).song(loud, at=5.0, crossfade=0.1, match=match)
        out = tmp_path / f"jump-{match}.mp4"
        tl.plan(out).apply()
        r = nl.critique.review(out)
        return r.issues[r.issues.kind == "jump"]

    found = jumps(False)
    assert len(found) == 1 and "up" in found.detail.iloc[0] and 4.0 < found.start_s.iloc[0] + 3 < 6.0
    assert jumps(True).empty                                        # matched, as niveuler does by default

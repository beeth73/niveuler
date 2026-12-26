# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Example media, made on this machine, so every example and tutorial runs without anyone's own footage
(decision D29, after seaborn's load_dataset).

    >>> clip = nl.example("clip")      # 6 s, 1280x720, 25 fps, with sound
    >>> song = nl.example("song")      # 16 s at 120 BPM, quiet first half, a drop at 8 s
    >>> photo = nl.example("photo")    # a 3:2 still
    >>> lib = nl.scan(nl.example("folder"))

Nothing is downloaded: FFmpeg draws the pictures and numpy writes the sound, so the files are the same
on every system, free of anyone's rights, and safe to put in bug reports.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np

from . import _ff, config
from . import audio, cache

NAMES = ("clip", "song", "photo", "portrait", "folder")
VERSION = 5


def _dir() -> Path:
    d = cache.root() / "examples" / f"v{VERSION}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _ffmpeg(*args: str) -> None:
    _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *args], check=True)


def _song(path: Path, sr: int = 48000, seconds: float = 16.0, bpm: float = 120.0) -> None:
    n = int(sr * seconds)
    t = np.arange(n) / sr
    x = np.zeros(n, np.float32)
    beat = 60 / bpm
    rng = np.random.default_rng(7)
    for k in range(int(seconds / beat)):
        at = int(k * beat * sr)
        loud = 1.0 if k * beat >= seconds / 2 else 0.35          # the drop: second half is louder
        m = min(n - at, int(0.25 * sr))
        tt = np.arange(m) / sr
        # a kick: a falling low tone plus a 4 ms broadband click at its start, decaying smoothly to silence
        # (a pure sine has no attack, and a cut-off tail clicks: both mislead beat tracking, as in real mixes)
        kick = np.sin(2 * np.pi * (55 + 90 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 18)
        click = rng.standard_normal(m) * np.exp(-tt / 0.004)
        x[at:at + m] += (loud * (0.8 * kick + 0.25 * click)).astype(np.float32)
        if k % 2 == 1:                                          # a snare-ish hit on the off beats
            s = min(n - at, int(0.12 * sr))
            x[at:at + s] += (0.25 * loud * rng.standard_normal(s) * np.exp(-np.arange(s) / sr * 30)).astype(np.float32)
        # a bass note under every beat, so the song has body between the hits like a real mix: without it the
        # peaks sat 24 dB above the loudness and the first example ended 5.5 dB short of -14 LUFS (0.1.1)
        b = min(n - at, int(beat * sr))
        tb = np.arange(b) / sr
        f = (55.0, 55.0, 65.4, 49.0)[(k // 4) % 4]
        x[at:at + b] += (0.7 * loud * np.sin(2 * np.pi * f * tb) * np.minimum(1, tb / 0.03) * np.exp(-tb * 2.5)).astype(np.float32)
    pad = 0.25 * np.sin(2 * np.pi * 220 * t) * (0.5 + 0.5 * (t >= seconds / 2))
    x += pad.astype(np.float32)
    x /= max(1e-6, np.abs(x).max()) / 0.7
    audio.write_plan(np.stack([x, x], 1), path, overwrite=True).apply()   # path is a fresh temporary file


def example(name: str = "clip") -> Path:
    """The path to an example file, made on this machine the first time it is asked for, then kept in the cache:
    "clip" (a 6 s video with sound), "song" (16 s at 120 BPM, with a drop), "photo", "portrait", or "folder"
    (all of them in one folder, ready for nl.scan)."""
    if name not in NAMES:
        raise ValueError(f"no example called {name!r}; there are {', '.join(NAMES)}")
    d = _dir()
    if name == "folder":
        f = d / "folder"
        if not (f / "photo.jpg").exists():
            f.mkdir(exist_ok=True)
            for k in ("clip", "song", "photo", "portrait"):
                src = example(k)
                shutil.copy2(src, f / src.name)
        return f
    out = d / {"clip": "clip.mp4", "song": "song.wav", "photo": "photo.jpg", "portrait": "portrait.jpg"}[name]
    if out.exists():
        return out
    tmp = config.temp_beside(out)
    if name == "clip":
        # a slow sunrise-coloured gradient with drifting light, and a soft tone: something with motion and sound
        _ffmpeg("-f", "lavfi", "-i", "gradients=s=1280x720:r=25:d=6:c0=0x1d2b53:c1=0xff9e5e:x0=0:y0=0:x1=1280:y1=720:speed=0.02:seed=11",
                "-f", "lavfi", "-i", "sine=f=330:d=6,volume=0.2",
                *(["-c:v", "libx264", "-crf", "18"] if "libx264" in _ff.encoders() else _ff.h264()), "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(tmp))
    elif name == "song":
        _song(tmp)
    elif name in ("photo", "portrait"):
        w, h = (1500, 1000) if name == "photo" else (1000, 1500)
        # every colour and position given: FFmpeg picks random ones for anything left out
        _ffmpeg("-f", "lavfi", "-i", f"gradients=s={w}x{h}:n=3:c0=0x0f3d3e:c1=0xe8c07d:c2=0xc8402e:"
                f"x0={w // 5}:y0={h // 6}:x1={w}:y1={h}:type=linear:seed=4", "-frames:v", "1",
                "-q:v", "2", str(tmp))
    tmp.replace(out)
    return out

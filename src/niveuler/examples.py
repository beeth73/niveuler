# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Example media, made on this machine, so every example and tutorial runs without anyone's own footage
(decision D29, after seaborn's load_dataset).

    >>> clip = nl.example("clip")      # 6 s, 1280x720, 25 fps, with sound: hills at golden hour
    >>> song = nl.example("song")      # 16 s at 120 BPM, quiet first half, a drop at 8 s
    >>> photo = nl.example("photo")    # a 3:2 still: mountains at dusk (portrait: a lake at dawn, 2:3)
    >>> lib = nl.scan(nl.example("folder"))

Nothing is downloaded: numpy draws the pictures (_scenes) and writes the sound, so the files are the same
on every system, free of anyone's rights, and safe to put in bug reports.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np

from . import _ff, _scenes, config
from . import audio, cache

NAMES = ("clip", "song", "photo", "portrait", "folder")
VERSION = 6        # 6: drawn landscapes in place of gradients (0.1.2)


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
    # the pad moves to a new note every 8 bars (16 s), a phrase change cuts can follow; the first 16 s, and so the
    # 16 s song, are as before (0.1.3)
    note = np.array([220.0, 196.0, 246.9, 174.6])[(t // (32 * beat)).astype(int) % 4]
    pad = 0.25 * np.sin(2 * np.pi * (np.cumsum(note) - note[0]) / sr) * (0.5 + 0.5 * (t >= seconds / 2))
    x += pad.astype(np.float32)
    x /= max(1e-6, np.abs(x).max()) / 0.7
    audio.write_plan(np.stack([x, x], 1), path, overwrite=True).apply()   # path is a fresh temporary file


def _clip(path: Path, w: int = 1280, h: int = 720, fps: int = 25, seconds: int = 6) -> None:
    """The example clip: drawn frames piped to FFmpeg, with a soft 330 Hz tone for its sound."""
    import subprocess
    venc = ["-c:v", "libx264", "-crf", "18"] if "libx264" in _ff.encoders() else _ff.h264()
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
           "-r", str(fps), "-i", "-", "-f", "lavfi", "-i", f"sine=f=330:d={seconds},volume=0.2", *venc,
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "-f", "mp4", str(path)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as p:
        assert p.stdin is not None
        n = fps * seconds
        for k in range(n):
            p.stdin.write(_scenes.draw(w, h, _scenes.GOLDEN, seed=7, t=k / (n - 1), sun_x=0.3).tobytes())
        p.stdin.close()
    if p.returncode != 0:
        raise RuntimeError("FFmpeg could not make the example clip")


def example(name: str = "clip", *, seconds: float | None = None) -> Path:
    """The path to an example file, made on this machine the first time it is asked for, then kept in the cache:
    "clip" (a 6 s video with sound), "song" (16 s at 120 BPM, with a drop), "photo", "portrait", or "folder"
    (all of them in one folder, ready for nl.scan).

    `seconds` makes a song of another length, from 8 to 600 s (0.1.3): the 16 s song cannot score a 60 s film.
    It keeps the same tempo and sound, with its drop halfway, and phrases every 8 bars so cuts can follow them.

        >>> nl.example("song", seconds=60)"""
    if name not in NAMES:
        raise ValueError(f"no example called {name!r}; there are {', '.join(NAMES)}")
    if seconds is not None:
        if name != "song":
            raise ValueError("seconds= sets the length of the example song only")
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 8 <= seconds <= 600:
            raise ValueError(f"seconds must be a number from 8 to 600, not {seconds!r}")
        if float(seconds) != 16.0:
            out = _dir() / f"song_{float(seconds):g}s.wav"
            if not out.exists():
                tmp = config.temp_beside(out)
                _song(tmp, seconds=float(seconds))
                tmp.replace(out)
            return out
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
        # golden hour over hills that drift with parallax while the sun climbs, and a soft tone: motion and sound
        _clip(tmp)
    elif name == "song":
        _song(tmp)
    elif name in ("photo", "portrait"):
        from PIL import Image
        frame = (_scenes.draw(1500, 1000, _scenes.DUSK, seed=4) if name == "photo" else   # mountains at dusk
                 _scenes.draw(1000, 1500, _scenes.DAWN, seed=9, water=True, sun_x=0.5, sun_y=0.30, horizon=0.6,
                              layers=3))                                                    # a lake at dawn
        Image.fromarray(frame).save(tmp, "JPEG", quality=92)
    tmp.replace(out)
    return out

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The leader before a delivered film (0.1.5): colour bars with a line-up tone, a slate, and black, then the film,
then black. The leader is its own short cut, rendered with the film's settings and the theme's loudness left alone
(so the tone stays at the level asked for); the two are joined by a stream copy, so the film is still encoded once.
The tone is measured in the finished file and the note says the level found.

Not a named broadcaster's spec: their papers differ (tone level, slate fields, leader length, loudness), so each
value is a setting with a common default, and nothing here claims to meet one."""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from typing import Any

import numpy as np

# 75% colour bars, left to right: white, yellow, cyan, green, magenta, red, blue (8-bit full range)
BARS = ((191, 191, 191), (191, 191, 0), (0, 191, 191), (0, 191, 0), (191, 0, 191), (191, 0, 0), (0, 0, 191))


def _png(kind: str, size: tuple[int, int]) -> str:
    """A bars or black frame at this size, cached by kind and size."""
    from PIL import Image

    from . import cache, config
    w, h = size
    path = cache.root() / "made-pictures" / f"{kind}-{w}x{h}.png"
    if path.exists():
        return str(path)
    a = np.zeros((h, w, 3), np.uint8)
    if kind == "bars":
        edges = np.linspace(0, w, len(BARS) + 1).round().astype(int)
        for k, rgb in enumerate(BARS):
            a[:, edges[k]:edges[k + 1]] = rgb
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = config.new_temp(path.parent, f"{kind}-", ".png")
    Image.fromarray(a).save(tmp)
    tmp.replace(path)
    return str(path)


def _tone(seconds: float, dbfs: float, hz: float = 1000.0) -> str:
    """A sine line-up tone, `dbfs` peak, both channels, cached."""
    import wave

    from . import cache, config
    key = hashlib.sha256(f"tone1|{seconds:.3f}|{dbfs:.2f}|{hz:.1f}".encode()).hexdigest()[:16]
    path = cache.root() / "made-sounds" / f"tone-{key}.wav"
    if path.exists():
        return str(path)
    sr = 48000
    t = np.arange(int(round(seconds * sr))) / sr
    x = 10 ** (dbfs / 20) * np.sin(2 * np.pi * hz * t)
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = config.new_temp(path.parent, "tone-", ".wav")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.repeat(pcm[:, None], 2, axis=1).tobytes())
    tmp.replace(path)
    return str(path)


def leader_cut(tl: Any, *, bars: float, tone_db: float, slate: dict[str, str] | None, slate_s: float,
               black: float) -> Any:
    """The leader as its own cut, at the film's size and frame rate."""
    from .timeline import Timeline
    if not 0 <= bars <= 60 or not 0 <= black <= 30 or not 0 <= slate_s <= 30:
        raise ValueError("bars is 0 to 60 s, slate_s 0 to 30 s and black 0 to 30 s")
    if not -30 <= tone_db <= -10:
        raise ValueError(f"tone_db is from -30 to -10 dBFS (-18 or -20 are usual), not {tone_db!r}")
    if bars + slate_s + black <= 0:
        raise ValueError("the leader would be empty: give bars, a slate or black some seconds")
    size = tl.size if getattr(tl, "size", None) else None
    out = Timeline(size=size, fps=tl.fps)
    w, h = out.size
    if bars:
        out.add(_png("bars", (w, h)), seconds=bars)
        out.sound(_tone(bars, tone_db), 0.0, align="start", gain_db=0.0,
                  licence="made by niveuler (no licence needed)")
    if slate_s:
        out.add(_png("black", (w, h)), seconds=slate_s)
        lines = "\n".join(f"{k}: {v}" for k, v in (slate or {}).items()) or "Slate"
        out.title(lines, at=bars, seconds=slate_s)
    if black:
        out.add(_png("black", (w, h)), seconds=black)
    return out


def join(parts: list[Path], out: Path) -> None:
    """Concatenate renders made with the same settings by a stream copy (FFmpeg's concat demuxer)."""
    from . import _ff, config
    listing = config.new_temp(out.parent, "join-", ".txt")
    part = config.new_temp(out.parent, "joined-", out.suffix)
    try:
        listing.write_text("".join(f"file '{_quote(p)}'\n" for p in parts), encoding="utf-8")
        r = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                     "-c", "copy", *(["-movflags", "+faststart"] if out.suffix.lower() != ".mkv" else []),
                     str(part)], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(_ff.explain("FFmpeg could not join the leader and the film", r.stderr))
        part.replace(out)
    finally:
        listing.unlink(missing_ok=True)
        part.unlink(missing_ok=True)


def _quote(p: Path) -> str:
    return str(p.resolve()).replace("'", "'\\''")


def tone_level(film: Path, seconds: float) -> float | None:
    """The peak level of the first `seconds` of the film's sound, in dBFS, as decoded (the line-up tone)."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-t", f"{seconds:.3f}", "-i", str(film), "-vn",
                        "-af", "pan=mono|c0=c0", "-f", "f32le", "-ar", "48000", "-"], capture_output=True, timeout=120)
    if r.returncode != 0 or not r.stdout:
        return None
    x = np.frombuffer(r.stdout, "<f4")
    mid = x[len(x) // 4: 3 * len(x) // 4]                     # away from the edges' fades
    return round(float(20 * np.log10(max(1e-9, np.abs(mid).max()))), 2)


__all__ = ["leader_cut", "join", "tone_level", "BARS"]

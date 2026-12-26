# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Audio in and out through FFmpeg, with memory and loudness checks built in.

    >>> x = read("song.mp3", start=12.3, dur=30)      # float32 array, shape (samples, 2), 48 kHz
    >>> loudness(x)                                   # {"integrated_lufs": -14.1, "range_lu": ..., "true_peak_db": ...}
    >>> write_plan(x, "mix.wav").apply()              # planned: never into originals (D13)

Arrays are always (samples, channels) float32. `read` refuses, before decoding, anything that would
need more memory than `MAX_BYTES` (decision D20): the year-end film once grew a mix to 31 GB by mistake.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import numpy as np

from .plan import Plan, Step
from . import _ff

SR = 48000
MAX_BYTES = int(os.environ.get("NIVEULER_MAX_AUDIO_BYTES", 2 * 1024**3))  # 2 GiB per array by default


class TooBig(MemoryError):
    """An audio operation would need more memory than allowed; nothing was allocated."""


def check_size(n_samples: int, channels: int, what: str = "audio") -> None:
    need = int(n_samples) * channels * 4
    if need > MAX_BYTES:
        raise TooBig(f"{what} would need {need / 1e9:.1f} GB (limit {MAX_BYTES / 1e9:.1f} GB, "
                     "set NIVEULER_MAX_AUDIO_BYTES to change it)")


def duration(path) -> float | None:
    from ._probe import av_fields
    return av_fields(Path(path))["dur_s"]


def read(path, *, sr: int = SR, channels: int = 2, start: float = 0.0, dur: float | None = None) -> np.ndarray:
    """Decode audio from any file FFmpeg reads, as float32 (samples, channels). The file is only read."""
    path = Path(path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(path)
    total = duration(path)
    span = dur if dur is not None else (max(0.0, total - start) if total else None)
    if span is not None:
        check_size(int(span * sr) + sr, channels, f"reading {path.name}")
    cmd = ["ffmpeg", "-loglevel", "error", "-nostdin"]
    if start:
        cmd += ["-ss", f"{start:.6f}"]
    cmd += ["-i", str(path)]
    if dur is not None:
        cmd += ["-t", f"{dur:.6f}"]
    cmd += ["-vn", "-ac", str(channels), "-ar", str(sr), "-f", "f32le", "-"]
    out = _ff.run(cmd, capture_output=True)
    if out.returncode != 0:
        raise RuntimeError(f"could not decode {path.name}: {out.stderr.decode(errors='replace').strip()[:200]}")
    x = np.frombuffer(out.stdout, np.float32).copy()
    return x.reshape(-1, channels)


def as_stereo(x: np.ndarray) -> np.ndarray:
    """(n,), (n, 1) or (n, 2) to (n, 2) float32. Anything else is an error, never a silent broadcast."""
    x = np.asarray(x, dtype=np.float32)
    if x.ndim == 1:
        x = x[:, None]
    if x.ndim != 2 or x.shape[1] not in (1, 2):
        raise ValueError(f"audio must be shaped (samples,) or (samples, 1 or 2), got {x.shape}")
    return np.repeat(x, 2, axis=1) if x.shape[1] == 1 else x


_NUM = r"(-?\d+(?:\.\d+)?)"


def loudness(x: np.ndarray, sr: int = SR) -> dict:
    """EBU R128 loudness of an array, measured by FFmpeg's ebur128 filter (the broadcast standard).

    Returns integrated_lufs, range_lu and true_peak_db (None for silence)."""
    x = as_stereo(x)
    out = _ff.run(["ffmpeg", "-nostats", "-hide_banner", "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "-",
                          "-af", "ebur128=peak=true", "-f", "null", "-"],
                         input=np.ascontiguousarray(x).tobytes(), capture_output=True)
    log = out.stderr.decode(errors="replace")
    summary = log[log.rfind("Summary:"):] if "Summary:" in log else ""

    def grab(label):
        m = re.search(rf"{label}:\s+{_NUM}", summary)
        v = float(m.group(1)) if m else None
        return None if v is None or v <= -70 else v

    return {"integrated_lufs": grab("I"), "range_lu": grab("LRA"), "true_peak_db": grab("Peak")}


def peak_db(x: np.ndarray) -> float:
    p = float(np.max(np.abs(x))) if len(x) else 0.0
    return 20 * np.log10(p) if p > 0 else -np.inf


def write_plan(x: np.ndarray, path, *, sr: int = SR, bits: int = 24, overwrite: bool = False) -> Plan:
    """A plan to write a WAV file (24-bit by default). Nothing is written until `.apply()`."""
    x = as_stereo(x)
    out = Path(path).expanduser().resolve()
    codec = {16: "pcm_s16le", 24: "pcm_s24le", 32: "pcm_f32le"}[bits]

    def run():
        tmp = out.with_suffix(out.suffix + ".part.wav")
        r = _ff.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "-",
                            "-c:a", codec, str(tmp)], input=np.ascontiguousarray(x).tobytes(), capture_output=True)
        if r.returncode != 0:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(r.stderr.decode(errors="replace").strip()[:200])
        tmp.replace(out)

    size = len(x) * 2 * bits // 8 + 44
    return Plan(f"write {len(x) / sr:.1f} s of audio", overwrite=overwrite,
                steps=[Step(f"{bits}-bit WAV, {sr} Hz stereo", [str(out)], est_bytes=size, est_seconds=len(x) / sr / 200,
                            run=run)])

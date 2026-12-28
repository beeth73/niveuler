# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Audio in and out through FFmpeg, with memory and loudness checks built in.

    >>> x = read("song.mp3", start=12.3, dur=30)      # float32 array, shape (samples, 2), 48 kHz
    >>> loudness(x)                                   # {"integrated_lufs": -14.1, "range_lu": ..., "true_peak_db": ...}
    >>> write_plan(x, "mix.wav").apply()              # planned: never into originals (D13)
    >>> read("film.mov", layout="5.1")                # (samples, 6): FL FR FC LFE BL BR (0.1.3)

Arrays are always (samples, channels) float32. One and two channels are mono and stereo; 4, 6 and 8 channels
are quad, 5.1 and 7.1 in FFmpeg's order (`niveuler.layouts`). `read` refuses, before decoding, anything that would
need more memory than `MAX_BYTES` (decision D20): the year-end film once grew a mix to 31 GB by mistake.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import numpy as np

from .plan import Plan, Step
from . import _ff, layouts

SR = 48000
MAX_BYTES = int(os.environ.get("NIVEULER_MAX_AUDIO_BYTES", 2 * 1024**3))  # 2 GiB per array by default


class TooBig(MemoryError):
    """An audio operation would need more memory than allowed; nothing was allocated."""


def check_size(n_samples: int, channels: int, what: str = "audio") -> None:
    """Refuse an array of `n_samples` x `channels` float32 samples larger than the limit (2 GiB unless
    $NIVEULER_MAX_AUDIO_BYTES says otherwise), before it is made. Raises `TooBig`, naming `what`.
    """
    need = int(n_samples) * channels * 4
    if need > MAX_BYTES:
        raise TooBig(f"{what} would need {need / 1e9:.1f} GB (limit {MAX_BYTES / 1e9:.1f} GB, "
                     "set NIVEULER_MAX_AUDIO_BYTES to change it)")


def duration(path) -> float | None:
    """A file's length in seconds, as FFmpeg reports it, or None when it has none."""
    from ._probe import av_fields
    return av_fields(Path(path))["dur_s"]


def info(path) -> dict:
    """What a file's sound is, without reading it: codec, channels, speaker layout (as FFmpeg names it), sample
    rate and length. `{"codec": "ac3", "channels": 6, "layout": "5.1(side)", ...}`; None values where it has none."""
    from ._probe import ffprobe
    path = Path(path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(path)
    d = ffprobe(path)
    a: dict = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), {})
    dur = d.get("format", {}).get("duration") or a.get("duration")
    return {"codec": a.get("codec_name"), "channels": a.get("channels"), "layout": a.get("channel_layout"),
            "sample_rate": int(a["sample_rate"]) if a.get("sample_rate") else None,
            "seconds": round(float(dur), 3) if dur else None}


def read(path, *, sr: int = SR, channels: int = 2, start: float = 0.0, dur: float | None = None,
         layout: str | None = None) -> np.ndarray:
    """Decode audio from any file FFmpeg reads, as float32 (samples, channels). The file is only read.
    `layout` ("mono", "stereo", "quad", "5.1", "7.1") reads into that layout instead of `channels`: FFmpeg moves
    the file's own channels there (a stereo file stays in the front pair, a 5.1 file folds down to stereo)."""
    path = Path(path).expanduser()
    lay = layouts.get(layout) if layout is not None else None
    if lay is not None:
        channels = lay.n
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
    if lay is not None:
        cmd += ["-vn", "-af", f"aformat=channel_layouts={lay.name}", "-ar", str(sr), "-f", "f32le", "-"]
    else:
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


def _shaped(x: np.ndarray) -> tuple[np.ndarray, layouts.Layout]:
    """Mono and stereo as stereo (as niveuler always measured and wrote them); 4, 6 or 8 channels as their layout."""
    x = np.asarray(x, dtype=np.float32)
    if x.ndim == 1 or x.shape[1] <= 2:
        return as_stereo(x), layouts.get("stereo")
    return x, layouts.detect(x)


def loudness(x: np.ndarray, sr: int = SR) -> dict:
    """EBU R128 loudness of an array, measured by FFmpeg's ebur128 filter (the broadcast standard). A surround
    array is measured in its layout, with ITU-R BS.1770's weights: surrounds count 1.5 dB more, the LFE not at all.

    Returns integrated_lufs, range_lu and true_peak_db (None for silence)."""
    x, lay = _shaped(x)
    out = _ff.run(["ffmpeg", "-nostats", "-hide_banner", "-f", "f32le", "-ar", str(sr), "-ch_layout", lay.name, "-i", "-",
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
    """The highest sample of an array in dBFS (-inf for silence). A sample peak; `sound.true_peaks` finds
    the peaks between samples.
    """
    p = float(np.max(np.abs(x))) if len(x) else 0.0
    return 20 * np.log10(p) if p > 0 else -np.inf


def write_plan(x: np.ndarray, path, *, sr: int = SR, bits: int = 24, overwrite: bool = False) -> Plan:
    """A plan to write a WAV file (24-bit by default), FLAC for a .flac name, or AC-3 / E-AC-3 for a .ac3 or .eac3
    name (up to 5.1; the dialogue level and downmix levels set as `_render.audio_args` says). AC-3 can push peaks
    about 1 dB past the samples, so leave that much headroom when writing one. Mono and stereo arrays are
    written as stereo; quad, 5.1 and 7.1 arrays keep their channels, and the file says which speaker each is.
    Nothing is written until `.apply()`."""
    x, lay = _shaped(x)
    out = Path(path).expanduser().resolve()
    flac = out.suffix.lower() == ".flac"
    dolby = out.suffix.lower().lstrip(".") if out.suffix.lower() in (".ac3", ".eac3") else None
    if dolby:                                   # AC-3 / E-AC-3 for authoring and broadcast (0.1.3)
        from ._render import audio_args
        if lay.n > 6:
            raise ValueError(f"{dolby.upper()} carries at most 5.1, not {lay.name}: fold it down first "
                             f"(nl.layouts.convert(x, \"5.1\")) or write a .wav or .flac")
        codec = audio_args(dolby, lay.name)
    elif flac:
        codec = ["-c:a", "flac", "-sample_fmt", "s16" if bits == 16 else "s32"] + (["-bits_per_raw_sample", "24"] if bits == 24 else [])
        if bits == 32:
            raise ValueError("FLAC holds whole numbers only: write 16 or 24 bits, or a .wav for 32-bit float")
    else:
        codec = ["-c:a", {16: "pcm_s16le", 24: "pcm_s24le", 32: "pcm_f32le"}[bits]]

    def run():
        from .config import new_temp                       # a name no other write uses (review finding 16)
        tmp = new_temp(out.parent, f".{out.stem}.", f".part.{dolby}" if dolby else ".part.flac" if flac else ".part.wav")
        r = _ff.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ch_layout", lay.name,
                     "-i", "-", *codec, str(tmp)], input=np.ascontiguousarray(x).tobytes(), capture_output=True)
        if r.returncode != 0:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(r.stderr.decode(errors="replace").strip()[:200])
        tmp.replace(out)

    size = len(x) * lay.n * bits // 8 + 44
    kind = "FLAC" if flac else "WAV"
    if dolby:
        size = int(len(x) / sr * int(codec[codec.index("-b:a") + 1].rstrip("k")) * 125)
        kind = {"ac3": "AC-3", "eac3": "E-AC-3"}[dolby]
    return Plan(f"write {len(x) / sr:.1f} s of audio", overwrite=overwrite,
                steps=[Step(f"{kind if dolby else f'{bits}-bit {kind}'}, {sr} Hz {lay.name}", [str(out)], est_bytes=size, est_seconds=len(x) / sr / 200,
                            run=run)])

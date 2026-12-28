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

from . import _ff, layouts
from .plan import Plan, Step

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


# Sound files niveuler writes (0.1.3): the suffix picks the format; .m4a is AAC unless codec="alac".
OUT_FORMATS = {".wav": "WAV", ".flac": "FLAC", ".aif": "AIFF", ".aiff": "AIFF", ".m4a": "AAC in M4A",
               ".aac": "AAC (ADTS)", ".mp3": "MP3", ".opus": "Opus", ".ac3": "AC-3", ".eac3": "E-AC-3"}
LOSSY = {".m4a", ".aac", ".mp3", ".opus", ".ac3", ".eac3"}
FORMAT_MAX = {".mp3": "stereo", ".ac3": "5.1", ".eac3": "5.1"}   # the widest layout each format carries
OPUS_RATES = {1: "96k", 2: "160k", 4: "256k", 6: "384k", 8: "512k"}


def format_codec(path, codec: str | None = None) -> str:
    """The codec a sound file of this name gets: pcm, flac, alac, aac, mp3, opus, ac3 or eac3."""
    suffix = Path(path).suffix.lower()
    if suffix not in OUT_FORMATS:
        raise ValueError(f"niveuler writes sound as {', '.join(OUT_FORMATS)}, not {suffix or 'a name without an extension'!r}")
    if codec is not None:
        if suffix != ".m4a" or codec not in ("aac", "alac"):
            raise ValueError("codec= chooses between aac and alac (Apple Lossless) for a .m4a file; other formats "
                             "follow from the file's extension")
        return codec
    return {".wav": "pcm", ".aif": "pcm", ".aiff": "pcm", ".flac": "flac", ".m4a": "aac", ".aac": "aac",
            ".mp3": "mp3", ".opus": "opus", ".ac3": "ac3", ".eac3": "eac3"}[suffix]


def _codec_args(suffix: str, codec: str, lay, bits: int) -> list[str]:
    from ._render import aac_rate, audio_args
    if codec in ("ac3", "eac3"):
        return audio_args(codec, lay.name)
    if codec == "flac":
        if bits == 32:
            raise ValueError("FLAC holds whole numbers only: write 16 or 24 bits, or a .wav for 32-bit float")
        return ["-c:a", "flac", "-sample_fmt", "s16" if bits == 16 else "s32"] + \
            (["-bits_per_raw_sample", "24"] if bits == 24 else [])
    if codec == "alac":
        if bits == 32:
            raise ValueError("Apple Lossless holds whole numbers only: write 16 or 24 bits")
        return ["-c:a", "alac", "-sample_fmt", "s16p" if bits == 16 else "s32p"]
    if codec == "aac":
        return ["-c:a", "aac", "-b:a", aac_rate(lay.name)]
    if codec == "mp3":
        return ["-c:a", "libmp3lame", "-b:a", "320k"]
    if codec == "opus":       # 5.1 and 7.1 need Opus's surround channel mapping (family 1)
        return ["-c:a", "libopus", "-b:a", OPUS_RATES[lay.n], *(["-mapping_family", "1"] if lay.n > 2 else [])]
    big = suffix in (".aif", ".aiff")
    return ["-c:a", {16: "pcm_s16", 24: "pcm_s24", 32: "pcm_f32"}[bits] + ("be" if big else "le")]


def write_plan(x: np.ndarray, path, *, sr: int = SR, bits: int = 24, overwrite: bool = False,
               codec: str | None = None, ceiling_db: float | None = None) -> Plan:
    """A plan to write a sound file, its format chosen by the name (0.1.3: every common format):

    - .wav (24-bit by default; 16 or 32-bit float with `bits`), .aif / .aiff, .flac
    - .m4a: AAC, or Apple Lossless with codec="alac"; .aac (ADTS), .mp3 (320k, stereo at most), .opus (Opus at
      48 kHz, surround with its channel mapping)
    - .ac3 / .eac3 for authoring and broadcast (up to 5.1; the dialogue level and downmix levels set as
      `_render.audio_args` says)

    Lossy formats can push peaks past the samples (about 1 dB is common). With `ceiling_db`, the encoded file's
    true peak is measured and, when over, the sound is lowered just enough and encoded again; MixResult.write_plan
    passes the theme's ceiling. Mono and stereo arrays are written as stereo; quad, 5.1 and 7.1 arrays keep their
    channels, and the file says which speaker each is. Nothing is written until `.apply()`."""
    x, lay = _shaped(x)
    out = Path(path).expanduser().resolve()
    suffix = out.suffix.lower()
    if bits not in (16, 24, 32):
        raise ValueError(f"bits must be 16, 24 or 32, not {bits!r}")
    c = format_codec(out, codec)
    most = FORMAT_MAX.get(suffix)
    if most is not None and lay.n > layouts.get(most).n:
        raise ValueError(f"{OUT_FORMATS[suffix]} carries at most {most}, not {lay.name}: fold it down first "
                         f"(nl.layouts.convert(x, \"{most}\")) or write a .wav or .flac")
    args = _codec_args(suffix, c, lay, bits)
    rate = 48000 if c == "opus" else sr                 # Opus runs at 48 kHz only
    lossy = suffix in LOSSY
    notes: list[str] = []

    def encode(tmp: Path, lower_db: float) -> None:
        af = ["-af", f"volume=-{lower_db:.2f}dB"] if lower_db else []
        r = _ff.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ch_layout", lay.name,
                     "-i", "-", *af, *args, "-ar", str(rate),
                     *(["-f", "ipod"] if suffix == ".m4a" else ["-f", "adts"] if suffix == ".aac" else []), str(tmp)],
                    input=np.ascontiguousarray(x).tobytes(), capture_output=True)
        if r.returncode != 0:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(r.stderr.decode(errors="replace").strip()[:200])

    def run():
        from .config import temp_beside  # a name no other write uses (review finding 16)
        tmp = temp_beside(out)
        try:
            lowered = 0.0
            encode(tmp, 0.0)
            if lossy and ceiling_db is not None:              # measured after the encode, then corrected
                from ._render import _aac_true_peak
                for _ in range(3):
                    tp = _aac_true_peak(tmp)
                    if tp is None or tp <= ceiling_db:
                        break
                    lowered += tp - ceiling_db + 0.2
                    encode(tmp, lowered)
                if lowered:
                    notes.append(f"{OUT_FORMATS[suffix]} pushed the peaks over {ceiling_db:.0f} dBTP, so the sound "
                                 f"was lowered {lowered:.1f} dB and encoded again")
        except BaseException:                             # a failed or interrupted write leaves nothing behind
            tmp.unlink(missing_ok=True)
            raise
        tmp.replace(out)

    n = len(x) / sr
    if lossy:
        kbps = int(next((a for a in args if a.endswith("k")), "320k").rstrip("k"))
        size, how = int(n * kbps * 125), f"{OUT_FORMATS[suffix]} {kbps} kb/s"
    else:
        size = len(x) * lay.n * bits // 8 + 44
        how = f"{bits}-bit {OUT_FORMATS[suffix] if c != 'alac' else 'Apple Lossless in M4A'}"
    plan = Plan(f"write {n:.1f} s of audio", overwrite=overwrite,
                steps=[Step(f"{how}, {rate} Hz {lay.name}", [str(out)], est_bytes=size, est_seconds=n / 200, run=run)])
    plan.notes = notes
    return plan

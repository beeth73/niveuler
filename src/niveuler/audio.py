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
from pathlib import Path

import numpy as np

from . import _codec, _ff, layouts
from .plan import Plan, Step
from .result import Result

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
        raise FileNotFoundError(f"{path}: no such file: check the path")
    d = ffprobe(path)
    a: dict = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), {})
    dur = d.get("format", {}).get("duration") or a.get("duration")
    return {"codec": a.get("codec_name"), "channels": a.get("channels"), "layout": a.get("channel_layout"),
            "sample_rate": int(a["sample_rate"]) if a.get("sample_rate") else None,
            "seconds": round(float(dur), 3) if dur else None}


def _atempo(k: float) -> str:
    """FFmpeg's atempo chain for any factor from 0.1 to 8: each stage takes 0.5 to 2, pitch unchanged."""
    stages = []
    while k > 2.0:
        stages.append(2.0)
        k /= 2.0
    while k < 0.5:
        stages.append(0.5)
        k /= 0.5
    stages.append(k)
    return ",".join(f"atempo={s:.6g}" for s in stages)


def read(path, *, sr: int = SR, channels: int = 2, start: float = 0.0, dur: float | None = None,
         layout: str | None = None, tempo: float = 1.0) -> np.ndarray:
    """Decode audio from any file FFmpeg reads, as float32 (samples, channels). The file is only read.
    `layout` ("mono", "stereo", "quad", "5.1", "7.1") reads into that layout instead of `channels`: FFmpeg moves
    the file's own channels there (a stereo file stays in the front pair, a 5.1 file folds down to stereo).
    `tempo` (0.1.5) plays it that much faster (2) or slower (0.5) with its pitch kept; `dur` counts the file's own
    seconds, so the result is `dur / tempo` long."""
    if not 0.1 <= float(tempo) <= 8:
        raise ValueError(f"tempo is from 0.1 to 8, not {tempo!r}")
    path = Path(path).expanduser()
    lay = layouts.get(layout) if layout is not None else None
    if lay is not None:
        channels = lay.n
    if not path.is_file():
        raise FileNotFoundError(f"{path}: no such file: check the path")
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
    stretch = [] if float(tempo) == 1.0 else [_atempo(float(tempo))]
    if lay is not None:
        cmd += ["-vn", "-af", ",".join([*stretch, f"aformat=channel_layouts={lay.name}"]), "-ar", str(sr), "-f",
                "f32le", "-"]
    else:
        cmd += ["-vn", *(["-af", stretch[0]] if stretch else []), "-ac", str(channels), "-ar", str(sr), "-f", "f32le",
                "-"]
    out = _ff.run(cmd, capture_output=True)
    if out.returncode != 0:
        raise RuntimeError(f"could not decode {path.name}: {out.stderr.decode(errors='replace').strip()[:200]}. Check that the file plays, or convert it to .wav")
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
    s = _ff.ebur128(out.stderr.decode(errors="replace"))
    return {"integrated_lufs": s["I"], "range_lu": s["LRA"], "true_peak_db": s["Peak"]}


def peak_db(x: np.ndarray) -> float:
    """The highest sample of an array in dBFS (-inf for silence). A sample peak; `sound.true_peaks` finds
    the peaks between samples.
    """
    p = float(np.max(np.abs(x))) if len(x) else 0.0
    return 20 * np.log10(p) if p > 0 else -np.inf


# Sound files niveuler writes (0.1.3): the suffix picks the format; .m4a is AAC unless codec="alac".
# All read from the one codec table (0.1.4).
OUT_FORMATS = {s: label for s, (_, label) in _codec.FILES.items()}
LOSSY = {s for s, (c, _) in _codec.FILES.items() if _codec.SOUND[c].lossy}
FORMAT_MAX = {s: _codec.SOUND[c].widest for s, (c, _) in _codec.FILES.items() if _codec.SOUND[c].widest}
OPUS_RATES = _codec.SOUND["opus"].rates


def format_codec(path, codec: str | None = None) -> str:
    """The codec a sound file of this name gets: pcm, flac, alac, aac, mp3, opus, ac3 or eac3."""
    suffix = Path(path).suffix.lower()
    if suffix not in OUT_FORMATS:
        raise ValueError(f"niveuler writes sound as {', '.join(OUT_FORMATS)}, not {suffix or 'a name without an extension'!r}: name the output .wav, .flac, .m4a or .mp3")
    if codec is not None:
        if suffix != ".m4a" or codec not in ("aac", "alac"):
            raise ValueError("codec= chooses between aac and alac (Apple Lossless) for a .m4a file; other formats "
                             "follow from the file's extension")
        return codec
    return _codec.FILES[suffix][0]


def _codec_args(suffix: str, codec: str, lay, bits: int) -> list[str]:
    from .theme import get
    return _codec.sound_args(codec, lay.name, bits=bits, suffix=suffix, loudness=get().loudness)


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
            raise RuntimeError(_ff.explain("the sound could not be written", r.stderr.decode(errors="replace")))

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


class Cleaned(Result):
    """What `clean` made: the cleaned sound, what it took out, and how much (0.1.4). Listen to `.removed`: it
    should be crackle and hiss alone. Music heard in it means the cleaning was too strong."""

    kind = "cleaned"

    def __init__(self, audio: np.ndarray, removed: np.ndarray, sr: int, amount: float, floor: tuple, clicks: tuple,
                 tonal: float, notes: list):
        self.audio, self.removed, self.sr, self.amount = audio, removed, sr, amount
        self.floor, self.clicks, self.tonal, self.notes = floor, clicks, tonal, notes

    def _fields(self) -> dict:
        return {"amount": self.amount, "hiss_db": list(self.floor), "clicks": list(self.clicks),
                "removed_music": round(self.tonal, 3), "notes": [str(n) for n in self.notes]}

    def __str__(self) -> str:
        lines = [f"cleaned at {self.amount:.0%}: the hiss (4 to 16 kHz) from {self.floor[0]:.1f} to {self.floor[1]:.1f} dB, "
                 f"clicks from {self.clicks[0]} to {self.clicks[1]}, {self.tonal:.1%} of the music's energy taken"]
        return "\n".join(lines + [f"  {n}" for n in self.notes])


def _band_db(x: np.ndarray, sr: int, lo: float, hi: float) -> float:
    """The mean power from lo to hi Hz, in dB (full scale near 0), over up to 400 frames."""
    a = x.mean(axis=1) if x.ndim > 1 else x
    n = 4096
    if len(a) < n:
        return -120.0
    fr = a[: len(a) // n * n].reshape(-1, n)[:400] * np.hanning(n)
    p = (np.abs(np.fft.rfft(fr, axis=1)) ** 2).mean(axis=0) / (n * n / 4)
    f = np.fft.rfftfreq(n, 1 / sr)
    return float(10 * np.log10(p[(f >= lo) & (f < hi)].mean() + 1e-30))


HISS = (4000.0, 16000.0)      # where an old record's hiss is heard; an acoustic 78 holds little music up there
MUSIC = (200.0, 3000.0)       # where its music is: cleaning must leave this alone


def _click_edge(x: np.ndarray) -> float:
    """A step far above the sound's usual one: a scratch or a crackle, not a note. Measured once, on the record,
    and used for the cleaned sound too: measured again on it, the bar dropped with the hiss and the count rose."""
    m = x.mean(axis=1) if x.ndim > 1 else x
    d = np.abs(np.diff(m.astype(np.float64)))
    return max(12 * float(np.median(d)) if len(d) else 0.0, 2e-3)   # in near silence every tiny step was a click


def _clicks(x: np.ndarray, edge: float) -> int:
    """How many sudden jumps above `edge`."""
    m = x.mean(axis=1) if x.ndim > 1 else x
    d = np.abs(np.diff(m.astype(np.float64)))
    if not len(d):
        return 0
    hit = d > edge
    return int(np.count_nonzero(hit[1:] & ~hit[:-1]) + (1 if hit[0] else 0))


def _music_in(removed: np.ndarray, kept: np.ndarray, sr: int) -> float:
    """How much of the music went with the noise, as a share of the music that stayed: the part of what came off
    that moves with the kept sound (their coherence, frequency by frequency over many short frames). Hiss and
    crackle are independent of the music and count for nothing. Spectral flatness, tried first, called a trace of
    a held note left in the hiss "87% notes"."""
    a = removed.mean(axis=1) if removed.ndim > 1 else removed
    b = kept.mean(axis=1) if kept.ndim > 1 else kept
    n = 2048
    k = min(len(a), len(b)) // n
    if k < 8:
        return 0.0
    k = min(k, 600)
    win = np.hanning(n)
    A = np.fft.rfft(a[: k * n].reshape(k, n) * win, axis=1)
    B = np.fft.rfft(b[: k * n].reshape(k, n) * win, axis=1)
    f = np.fft.rfftfreq(n, 1 / sr)
    band = (f >= 100) & (f <= 8000)
    A, B = A[:, band], B[:, band]
    paa, pbb = (np.abs(A) ** 2).sum(axis=0), (np.abs(B) ** 2).sum(axis=0)
    coh = np.abs((A * np.conj(B)).sum(axis=0)) ** 2 / (paa * pbb + 1e-30)
    return float((coh * paa).sum() / (pbb.sum() + 1e-30))


def _lag(x: np.ndarray, y: np.ndarray, sr: int) -> int:
    """How many samples later y is than x, up to a fifth of a second, by cross-correlation of the first 20 s."""
    n = min(len(x), len(y), 20 * sr)
    if n < 1024:
        return 0
    a, b = x[:n].mean(axis=1).astype(np.float64), y[:n].mean(axis=1).astype(np.float64)
    size = 1 << int(np.ceil(np.log2(2 * n)))
    c = np.fft.irfft(np.conj(np.fft.rfft(a, size)) * np.fft.rfft(b, size), size)
    most = min(n - 1, sr // 5)
    return int(np.argmax(c[: most + 1]))


def _highpass(x: np.ndarray, sr: int, hz: float) -> np.ndarray:
    """An eight-pole Butterworth high-pass's loudness curve with no phase turn: every frequency comes out in step, so
    what was taken off is the rumble alone (an ordinary high-pass turned the bass, and `removed` held music). Eight
    poles, not two (0.1.5): a 55 Hz drone loses under 1 dB at the 50 Hz default instead of 2.3 dB, and rumble at
    25 Hz falls by 48 dB instead of 12."""
    n = len(x)
    size = 1 << int(np.ceil(np.log2(max(2, n))))
    f = np.fft.rfftfreq(size, 1 / sr)
    gain = 1 / np.sqrt(1 + (hz / np.maximum(f, 1e-9)) ** 16)
    gain[0] = 0.0
    return np.fft.irfft(np.fft.rfft(x, size, axis=0) * gain[:, None], size, axis=0)[:n].astype(np.float32)


def _noise_setting(x: np.ndarray, sr: int, nr: float, keep: float) -> float:
    """afftdn's noise level for this sound: the strongest of -30 to -70 dB that takes no more than `keep` dB off
    the music band, tried on ten seconds from the middle. A record that plays without a pause has no quiet to
    measure the hiss in; between-notes measuring found the music, and nothing came off (Indo-Gothic, 0.1.4)."""
    mid = len(x) // 2
    part = x[max(0, mid - 5 * sr): mid + 5 * sr]
    music = _band_db(part, sr, *MUSIC)
    for nf in (-30, -35, -40, -45, -50, -55, -60, -65):
        out = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "f32le", "-ar", str(sr), "-ac", str(part.shape[1]),
                       "-i", "pipe:0", "-af", f"afftdn=nr={nr:.1f}:nf={nf}", "-f", "f32le", "pipe:1"],
                      input=np.ascontiguousarray(part).tobytes(), capture_output=True)
        if out.returncode != 0:              # a trial that failed tells nothing: the gentlest setting, never the strongest
            break
        y = np.frombuffer(out.stdout, np.float32).reshape(-1, part.shape[1])
        if music - _band_db(y, sr, *MUSIC) <= keep:
            return float(nf)
    return -70.0                             # the gentlest: if even this takes music, the note after cleaning says so


def clean(x: np.ndarray, *, sr: int = SR, amount: float = 0.5, rumble: float | None = 50.0) -> Cleaned:
    """Take the crackle, clicks, hiss and rumble off an old record, gently (0.1.4).

    `amount` from 0.1 to 1 sets how hard: 0.5 lowers the hiss by about 12 dB and leaves the music's own air. Clicks
    are mended by FFmpeg's `adeclick`; the hiss by `afftdn`, at the strongest setting that leaves the music's own
    band (200 Hz to 3 kHz) within a fraction of a decibel, tried on ten seconds; the rumble below
    `rumble` Hz (None keeps it) by a high-pass. Nothing is generated: every step only subtracts. The result holds
    `.removed`, the difference; listen to it before you use the cleaned sound. A note says when it holds music.

        >>> c = audio.clean(audio.read("aida-1902.opus"))
        >>> audio.write_plan(c.audio, "aida-clean.wav").apply()
        >>> audio.write_plan(c.removed, "aida-removed.wav").apply()     # what came off
    """
    from .notes import Note
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not 0.1 <= amount <= 1:
        raise ValueError(f"amount is from 0.1 (a touch) to 1 (as hard as it goes), not {amount!r}")
    if rumble is not None and (isinstance(rumble, bool) or not isinstance(rumble, (int, float)) or not 10 <= rumble <= 200):
        raise ValueError(f"rumble is a frequency from 10 to 200 Hz, or None to keep the low end, not {rumble!r}")
    x = np.asarray(x, dtype=np.float32)
    if x.ndim == 1:
        x = x[:, None]
    if x.ndim != 2 or not len(x):
        raise ValueError("clean() takes audio as read() gives it: (samples, channels)")
    ch = x.shape[1]
    nr = 6 + 12 * amount                                          # dB of hiss reduction: 0.5 is about 12
    nf = _noise_setting(x, sr, nr, keep=0.3 + 0.4 * amount)   # the strongest that leaves the music alone
    chain = [f"adeclick=t={max(1.0, 4 - 2.5 * amount):.2f}:w=40:o=75", f"afftdn=nr={nr:.1f}:nf={nf:.0f}"]
    src = _highpass(x, sr, rumble) if rumble is not None else x
    pad = np.vstack([src, np.zeros((sr // 5, ch), np.float32)])   # room for the click window to come out at the end
    out = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "f32le", "-ar", str(sr), "-ac", str(ch), "-i", "pipe:0",
                   "-af", ",".join(chain), "-f", "f32le", "-ar", str(sr), "-ac", str(ch), "pipe:1"],
                  input=np.ascontiguousarray(pad).tobytes(), capture_output=True)
    if out.returncode != 0:
        raise RuntimeError("FFmpeg could not clean the sound: " + out.stderr.decode("utf-8", "replace")[-300:])
    y: np.ndarray = np.frombuffer(out.stdout, np.float32).reshape(-1, ch)
    lag = _lag(src, y[: len(src)], sr)       # adeclick's window comes back late (25 ms at 48 kHz): lined up again,
    y = y[lag: lag + len(x)]                 # or `removed` would hold the whole music, one window out of step
    y = np.vstack([y, np.zeros((max(0, len(x) - len(y)), ch), np.float32)]).copy()
    removed = x - y
    floor = (round(_band_db(x, sr, *HISS), 1), round(_band_db(y, sr, *HISS), 1))
    edge = _click_edge(x)
    clicks = (_clicks(x, edge), _clicks(y, edge))
    tonal = _music_in(removed, y, sr)
    notes = []
    if tonal > 0.05:
        notes.append(Note(f"about {tonal:.0%} of the music's energy went with the noise; try a lower amount= "
                          f"(now {amount:g})", "audio.clean_took_music", tonal=round(tonal, 3)))
    if floor[0] - floor[1] < 1.0 or floor[0] < -110:
        notes.append(Note("the hiss hardly moved: this sound has little steady hiss to take off, or its music "
                          "fills the hiss band so that taking more would take music",
                          "audio.clean_little"))
    return Cleaned(y, removed, sr, float(amount), floor, clicks, tonal, notes)

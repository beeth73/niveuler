# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Effects for sound: EQ, compressor, gate, de-esser, reverb and delay, alone or as named settings (0.1.3, D66).

    >>> clear = nl.dsp.apply(voice, "voice clarity")                   # a named setting
    >>> chain = [nl.dsp.highpass(80), nl.dsp.eq(3000, +3), nl.dsp.compressor(-18, ratio=3)]
    >>> y = nl.dsp.apply(x, chain)                                     # your own chain, in order
    >>> mix.track("dialogue", effects=["voice clarity"])               # on a track, before its volume
    >>> mix.bus_effects("effects", [nl.dsp.reverb("small room")])      # on a bus, after its tracks are summed
    >>> print(nl.dsp.SETTINGS)                                         # every named setting, in words

Arrays are (samples, channels) float32 in any layout from mono to 7.1, and come back the same shape. EQ, dynamics,
the de-esser and delay are FFmpeg's own filters; the reverb is a synthetic room made here (FFmpeg's `aecho` is an echo,
not a room): decaying noise, different in every channel so the space is wide, darker as it fades, convolved by FFT.
Nothing is changed in place, and no effect is applied to a file: effects work on sound in the mix.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass, field

import numpy as np

from . import _ff, audio, layouts
from .result import Result


@dataclass(frozen=True)
class Effect:
    """One effect: a name for people, and either an FFmpeg audio filter (`af`) or a reverb (`room`)."""

    name: str
    af: str | None = None                                     # an FFmpeg filter chain, run as one pass
    room: dict | None = field(default=None, compare=False)    # reverb settings, run in numpy
    adaptive: tuple | None = None                             # ("denoise", dB, extra): set from the sound itself

    def __str__(self) -> str:
        return self.name


def _db(x: float) -> float:
    return float(10 ** (x / 20))


def _hz(f: float, what: str) -> float:
    f = float(f)
    if not 10 <= f <= 24000:
        raise ValueError(f"{what} must be from 10 to 24000 Hz, not {f:g}")
    return f


def highpass(hz: float = 80) -> Effect:
    """Cut what lies below `hz` (rumble, wind, handling noise); 12 dB per octave."""
    return Effect(f"high-pass {hz:g} Hz", af=f"highpass=f={_hz(hz, 'highpass')}:poles=2")


def lowpass(hz: float = 12000) -> Effect:
    """Cut what lies above `hz` (hiss; or a muffled, far-away sound); 12 dB per octave."""
    return Effect(f"low-pass {hz:g} Hz", af=f"lowpass=f={_hz(hz, 'lowpass')}:poles=2")


def eq(hz: float, gain_db: float, q: float = 1.0) -> Effect:
    """Raise or lower a band centred on `hz` by `gain_db` (a bell; `q` sets how narrow, 1 is about an octave)."""
    if not -24 <= gain_db <= 24 or not 0.1 <= q <= 20:
        raise ValueError("eq gain must be from -24 to 24 dB and q from 0.1 to 20")
    return Effect(f"EQ {gain_db:+g} dB at {hz:g} Hz", af=f"equalizer=f={_hz(hz, 'eq')}:t=q:w={q}:g={gain_db}")


def low_shelf(hz: float, gain_db: float) -> Effect:
    """Raise or lower everything below `hz` (warmth, or less boom)."""
    return Effect(f"low shelf {gain_db:+g} dB below {hz:g} Hz", af=f"lowshelf=f={_hz(hz, 'low_shelf')}:g={gain_db}")


def high_shelf(hz: float, gain_db: float) -> Effect:
    """Raise or lower everything above `hz` (air and sparkle, or less hiss)."""
    return Effect(f"high shelf {gain_db:+g} dB above {hz:g} Hz", af=f"highshelf=f={_hz(hz, 'high_shelf')}:g={gain_db}")


def compressor(threshold_db: float = -18, *, ratio: float = 3, attack_ms: float = 10, release_ms: float = 120,
               makeup_db: float = 0) -> Effect:
    """Even out loud and quiet: above `threshold_db`, levels rise `ratio` times more slowly. Channels are linked, so
    a surround image does not move."""
    if not -60 <= threshold_db <= 0 or not 1 <= ratio <= 20 or not 0 <= makeup_db <= 36:
        raise ValueError("compressor: threshold from -60 to 0 dB, ratio from 1 to 20, makeup from 0 to 36 dB")
    return Effect(f"compressor {threshold_db:g} dB {ratio:g}:1",
                  af=f"acompressor=threshold={_db(threshold_db):.6f}:ratio={ratio}:attack={attack_ms}:"
                     f"release={release_ms}:makeup={_db(makeup_db):.4f}:link=average")


def gate(threshold_db: float = -45, *, ratio: float = 4, attack_ms: float = 5, release_ms: float = 200) -> Effect:
    """Quieten what falls below `threshold_db` (room noise between words)."""
    if not -80 <= threshold_db <= 0:
        raise ValueError("gate threshold must be from -80 to 0 dB")
    return Effect(f"gate {threshold_db:g} dB",
                  af=f"agate=threshold={_db(threshold_db):.6f}:ratio={ratio}:attack={attack_ms}:release={release_ms}")


def deesser(amount: float = 0.5) -> Effect:
    """Soften sharp "s" and "t" sounds in speech; `amount` from 0 to 1."""
    if not 0 <= amount <= 1:
        raise ValueError("deesser amount must be from 0 to 1")
    return Effect(f"de-esser {amount:g}", af=f"deesser=i={amount}")


def denoise(amount_db: float = 12) -> Effect:
    """Take steady noise down (hiss, hum's broadband part, air conditioning) by `amount_db`, with no model: FFmpeg's
    spectral denoiser, which learns the noise as it goes (0.1.5). `nl.dsp.removed(x, [denoise()])` shows what it took."""
    if not 1 <= amount_db <= 40:
        raise ValueError(f"denoise amount_db must be from 1 to 40, not {amount_db:g}")
    return Effect(f"denoise {amount_db:g} dB", adaptive=("denoise", float(amount_db), ""))


def wind(hz: float = 120) -> Effect:
    """Take wind and handling rumble out: a steep cut below `hz`, where wind on a microphone lives, then a gentle
    denoise for the gusts above it (0.1.5). Voices sit above it; a deep voice may want hz=90."""
    hz = _hz(hz, "wind")
    return Effect(f"wind cut below {hz:g} Hz", adaptive=("denoise", 8.0, f"highpass=f={hz:g}:poles=2,"
                                                                          f"highpass=f={hz:g}:poles=2,"))


def delay(ms: float = 350, *, feedback: float = 0.35, mix: float = 0.3) -> Effect:
    """Echoes `ms` apart, each `feedback` times the one before (three repeats), blended in at `mix`."""
    if not 1 <= ms <= 5000 or not 0 <= feedback < 1 or not 0 <= mix <= 1:
        raise ValueError("delay: ms from 1 to 5000, feedback from 0 to below 1, mix from 0 to 1")
    taps = [ms * k for k in (1, 2, 3)]
    decays = [feedback ** k for k in (1, 2, 3)]
    return Effect(f"delay {ms:g} ms", af=f"aecho=in_gain=1:out_gain={1 - mix / 2:.3f}:delays={'|'.join(f'{t:g}' for t in taps)}"
                                        f":decays={'|'.join(f'{d * mix * 2:.4f}' for d in decays)}")


ROOMS = {   # seconds to fall 60 dB, pre-delay ms, damping (how much darker the tail grows), wet mix
    "small room": dict(rt60=0.45, predelay=8, damping=0.5, mix=0.18),
    "room": dict(rt60=0.8, predelay=12, damping=0.45, mix=0.2),
    "hall": dict(rt60=2.2, predelay=25, damping=0.35, mix=0.22),
    "cathedral": dict(rt60=4.5, predelay=40, damping=0.3, mix=0.25),
    "plate": dict(rt60=1.6, predelay=0, damping=0.15, mix=0.2),
}


def reverb(room: str | None = "room", *, rt60: float | None = None, predelay_ms: float | None = None,
           damping: float | None = None, mix: float | None = None) -> Effect:
    """A room round the sound: "small room", "room", "hall", "cathedral" or "plate", any setting changed by name.
    `rt60` is how long the tail takes to fall 60 dB, `damping` (0 to 1) how much darker it grows, `mix` how much
    of the room is heard."""
    if room is not None and room not in ROOMS:
        raise ValueError(f"no room called {room!r}; rooms are {', '.join(ROOMS)}")
    r = dict(ROOMS[room or "room"])
    for k, v in dict(rt60=rt60, predelay=predelay_ms, damping=damping, mix=mix).items():
        if v is not None:
            r[k] = float(v)
    if not 0.05 <= r["rt60"] <= 12 or not 0 <= r["predelay"] <= 500 or not 0 <= r["damping"] <= 1 or not 0 <= r["mix"] <= 1:
        raise ValueError("reverb: rt60 from 0.05 to 12 s, predelay from 0 to 500 ms, damping and mix from 0 to 1")
    return Effect(f"reverb ({room or 'custom'}, {r['rt60']:g} s)", room=r)


def chain(*effects) -> list[Effect]:
    """Effects and setting names joined into one list, in order (names are looked up in SETTINGS)."""
    out: list[Effect] = []
    for e in effects:
        if isinstance(e, (list, tuple)):
            out += chain(*e)
        elif isinstance(e, Effect):
            out.append(e)
        elif isinstance(e, str):
            key = e.strip().lower()
            if key in SETTINGS:
                out += SETTINGS[key][1]
            elif key in ROOMS:
                out.append(reverb(key))
            else:
                raise ValueError(f"no effect setting called {e!r}; settings are {', '.join(SETTINGS)}, "
                                 f"and rooms {', '.join(ROOMS)}")
        else:
            raise TypeError(f"an effect is an Effect from nl.dsp or a setting's name, not {type(e).__name__}")
    return out


SETTINGS: dict[str, tuple[str, list[Effect]]] = {
    "voice clarity": ("speech that cuts through: rumble cut, presence lifted, levels evened, sibilance softened",
                      [highpass(80), eq(250, -2, 1.2), eq(3200, 3, 1.0), compressor(-20, ratio=3, makeup_db=3),
                       deesser(0.4)]),
    "voice warm": ("a closer, rounder voice: rumble cut, low-mids lifted, top softened, gently compressed",
                   [highpass(70), low_shelf(220, 2), high_shelf(9000, -2), compressor(-18, ratio=2.5, makeup_db=2)]),
    "podcast": ("voice for listening on headphones: firm compression and a clean top",
                [highpass(80), gate(-50), eq(3000, 2.5), compressor(-24, ratio=4, makeup_db=6), deesser(0.5)]),
    "telephone": ("a voice through a phone line: only 300 to 3400 Hz, cut steeply",
                  [highpass(300), highpass(300), lowpass(3400), lowpass(3400), compressor(-20, ratio=4, makeup_db=4)]),
    "radio": ("an old radio: a narrow, mid-heavy band", [highpass(500), lowpass(4500), eq(1500, 4, 0.8)]),
    "underwater": ("sound heard underwater: muffled and dark", [lowpass(500), low_shelf(150, 4)]),
    "far away": ("a sound in the distance: little top, little bottom, some room",
                 [highpass(200), lowpass(3000), reverb("hall", mix=0.35)]),
    "music under dialogue": ("music that leaves room for a voice: a dip where speech lives",
                             [eq(2500, -4, 0.7), eq(400, -1.5, 1.0)]),
    "music bright": ("more air and punch for a song", [high_shelf(10000, 2.5), compressor(-14, ratio=2)]),
    "noise gate": ("quieten hiss and room tone between sounds", [gate(-45)]),
    "denoise": ("steady hiss and hum taken down 12 dB, with no model", [denoise(12)]),
    "wind": ("wind and handling rumble cut, gusts softened", [wind(120)]),
    "slapback": ("a single quick echo, as on 1950s records", [delay(110, feedback=0.15, mix=0.3)]),
    "echo": ("repeating echoes", [delay(380, feedback=0.4, mix=0.3)]),
}


def describe() -> str:
    """Every named setting and room, in words."""
    lines = ["settings:"] + [f"  {k:<22} {why}" for k, (why, _) in SETTINGS.items()]
    lines += ["rooms (reverb):"] + [f"  {k:<22} {r['rt60']:g} s" for k, r in ROOMS.items()]
    return "\n".join(lines)


def _room_ir(r: dict, channels: int, sr: int, seed: int = 7) -> np.ndarray:
    """A synthetic impulse response: decorrelated exponentially decaying noise, darkened as it decays. Made once per
    room, layout and rate (the damping runs a sample at a time, about a second for a cathedral), then shared
    read-only."""
    return _room_ir_cached(float(r["rt60"]), float(r["damping"]), float(r["predelay"]), channels, sr, seed)


@functools.lru_cache(maxsize=32)
def _room_ir_cached(rt60: float, damping: float, predelay: float, channels: int, sr: int, seed: int) -> np.ndarray:
    r = {"rt60": rt60, "damping": damping, "predelay": predelay}
    n = int(r["rt60"] * sr * 1.1) + 1
    rng = np.random.default_rng(seed)
    t = np.arange(n) / sr
    env = np.exp(-6.9078 * t / r["rt60"])                      # -60 dB at rt60
    ir = rng.standard_normal((n, channels)) * env[:, None]
    if r["damping"] > 0:                                       # a one-pole low-pass whose cutoff falls over the tail
        a = np.clip(r["damping"] * (0.2 + 0.8 * t / r["rt60"]), 0, 0.97)[:, None]
        y = np.zeros(channels)
        for i in range(n):                                     # small IR (seconds), done once per call
            y = (1 - a[i]) * ir[i] + a[i] * y
            ir[i] = y
    pre = int(r["predelay"] * sr / 1000)
    ir = np.concatenate([np.zeros((pre, channels)), ir])
    ir /= np.sqrt((ir ** 2).sum(0, keepdims=True)) + 1e-12     # unit energy per channel
    out = ir.astype(np.float32)
    out.flags.writeable = False                                # shared by the cache: never changed in place
    return out


def _convolve(x: np.ndarray, ir: np.ndarray) -> np.ndarray:
    """FFT convolution by overlap-add in blocks, per channel, cut to the length of `x`."""
    n, m = len(x), len(ir)
    size = 1 << int(np.ceil(np.log2(max((1 << 16) + m - 1, 4 * m))))   # each FFT moves at least 3/4 of its size
    block = size - m + 1
    out = np.zeros((n + m - 1, x.shape[1]), np.float32)
    H = np.fft.rfft(ir, size, axis=0)
    for i in range(0, n, block):
        seg = x[i:i + block]
        y = np.fft.irfft(np.fft.rfft(seg, size, axis=0) * H, size, axis=0)[: len(seg) + m - 1]
        out[i:i + len(y)] += y.astype(np.float32)
    return out[:n]


def _convolve_sum(x: np.ndarray, irs: np.ndarray) -> np.ndarray:
    """out[:, e] = sum over channels c of x[:, c] convolved with irs[:, c, e], cut to the length of `x` (0.1.4).
    Each block of `x` is transformed once for every output (binaural: once for both ears, not once per ear)."""
    n, m = len(x), len(irs)
    size = 1 << int(np.ceil(np.log2(max((1 << 16) + m - 1, 4 * m))))
    block = size - m + 1
    out = np.zeros((n + m - 1, irs.shape[2]), np.float32)
    H = np.fft.rfft(irs, size, axis=0)                          # (bins, channels, outputs)
    for i in range(0, n, block):
        seg = x[i:i + block]
        X = np.fft.rfft(seg, size, axis=0)                     # one forward transform per block
        y = np.fft.irfft(np.einsum("fc,fce->fe", X, H), size, axis=0)[: len(seg) + m - 1]
        out[i:i + len(y)] += y.astype(np.float32)
    return out[:n]


def _reverb(x: np.ndarray, r: dict, sr: int, lay: layouts.Layout) -> np.ndarray:
    lfe = lay.index("LFE")
    feed = x
    if x.shape[1] > 1:                                         # a room is heard all round: each speaker's room is fed
        full = [i for i in range(x.shape[1]) if i != lfe]      # half by its own channel, half by them all, so a
        mono = x[:, full].mean(1, keepdims=True)               # sound on the left still rings mostly on the left
        feed = (0.5 * x + 0.5 * mono).astype(np.float32)
    wet = _convolve(feed, _room_ir(r, x.shape[1], sr))
    if lfe is not None:                                        # no room in the subwoofer
        wet[:, lfe] = 0
    return (x * np.float32(1 - r["mix"] / 2) + wet * np.float32(r["mix"])).astype(np.float32)


def _ffmpeg(x: np.ndarray, af: str, sr: int, lay: layouts.Layout) -> np.ndarray:
    audio.check_size(len(x), lay.n, "an effect's sound")
    out = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "f32le", "-ar", str(sr), "-ch_layout", lay.name, "-i", "-",
                   "-af", af, "-f", "f32le", "-ar", str(sr), "-ch_layout", lay.name, "-"],
                  input=np.ascontiguousarray(x, np.float32).tobytes(), capture_output=True)
    if out.returncode != 0:
        raise RuntimeError(f"FFmpeg could not apply {af!r}: {out.stderr.decode(errors='replace').strip()[-300:]}. Check the values, and that FFmpeg is recent")
    y: np.ndarray = np.frombuffer(out.stdout, np.float32).reshape(-1, lay.n)
    if len(y) < len(x):                                        # filters keep the length; pad if one rounds short
        y = np.concatenate([y, np.zeros((len(x) - len(y), lay.n), np.float32)])
    return y[: len(x)].copy()


def noise_floor_db(x: np.ndarray, sr: int = audio.SR) -> float:
    """The level of the quietest stretches (the 10th percentile of 50 ms blocks), in dBFS: where steady noise sits."""
    b = max(1, int(0.05 * sr))
    n = len(x) // b
    if not n:
        return -80.0
    e = (np.asarray(x[: n * b], np.float64).reshape(n, b, -1) ** 2).mean((1, 2))
    quiet = float(10 * np.log10(np.percentile(e, 10) + 1e-20))
    return min(quiet, _floor_between_peaks(x, sr))


def _floor_between_peaks(x: np.ndarray, sr: int) -> float:
    """The noise under a sound with no quiet stretch (a drone, an organ, a held chord), in dBFS (0.1.5): the median
    of the mean power spectrum over 100 Hz to 12 kHz, as white noise's level. Tones fill few bins, so the median sits
    on the noise between them; without this the floor was the tone itself, and denoise took 2 to 3.5 dB off the
    upper partials of a drone (found by the Lenovo's #19 tests)."""
    y = np.asarray(x, np.float64)
    y = y.mean(axis=1) if y.ndim > 1 else y
    y = y[: 10 * sr]
    size = 4096
    frames = len(y) // size
    if frames < 4:
        return 0.0                                              # too short to say: the quiet-stretch measure stands
    w = np.hanning(size)
    spec = (np.abs(np.fft.rfft(y[: frames * size].reshape(frames, size) * w, axis=1)) ** 2).mean(axis=0)
    f = np.fft.rfftfreq(size, 1 / sr)
    band = (f >= 100) & (f <= min(12_000, sr / 2 - 1))
    var = float(np.median(spec[band])) / float((w ** 2).sum()) * 2   # one-sided spectrum: twice per positive bin
    return float(10 * np.log10(var + 1e-20))


def _adaptive_af(spec: tuple, x: np.ndarray, sr: int) -> str:
    """FFmpeg's spectral denoiser needs to be told where the noise sits; a floor guessed wrong removes nothing (found
    testing 0.1.5: told -60 dB, hiss at -34 dB went untouched). So the floor is measured on the sound itself first."""
    kind, amount, before = spec
    floor = min(-20.0, max(-80.0, noise_floor_db(x, sr) + 3.0))
    return f"{before}afftdn=nr={amount:g}:nf={floor:.1f}:nt=w"


def apply(x: np.ndarray, effects, sr: int = audio.SR) -> np.ndarray:
    """Run `effects` (an Effect, a setting's name, or a list of either) over audio shaped (samples,) or (samples,
    channels), in order, and return float32 (samples, channels) of the same length. Neighbouring FFmpeg effects
    run in one pass."""
    x = np.asarray(x, np.float32)
    if x.ndim == 1:
        x = x[:, None]
    lay = layouts.detect(x)
    fx = chain(effects)
    y = x
    run: list[str] = []
    for e in fx + [None]:
        if e is not None and e.adaptive is not None:
            if run:                                  # measure the sound as it is at this point in the chain
                y = _ffmpeg(y, ",".join(run), sr, lay)
                run = []
            run.append(_adaptive_af(e.adaptive, y, sr))
            continue
        if e is not None and e.af is not None:
            run.append(e.af)
            continue
        if run:
            y = _ffmpeg(y, ",".join(run), sr, lay)
            run = []
        if e is not None and e.room is not None:
            y = _reverb(y, e.room, sr, lay)
    return y


class Removed(Result):
    """What a cleanup took away (0.1.4): the sound before minus the sound after, to listen to, with how much of the
    energy went and where. For a gate this is exactly what was cut; for an EQ it also carries the filter's phase
    shift, so it is what changed, which is what to listen for. Write it with `.plan("removed.wav")`."""

    kind = "removed"

    def __init__(self, audio_: np.ndarray, sr: int, share: float, spans: list[tuple[float, float]], what: str,
                 gain_db: float = 0.0):
        self.audio, self.sr, self.share, self.spans, self.what = audio_, sr, share, spans, what
        self.gain_db = gain_db                     # the overall level change, taken out before subtracting

    def plan(self, path, *, overwrite: bool = False):
        """A plan writing the removed sound as a 32-bit file, so nothing in it is clipped."""
        return audio.write_plan(self.audio, path, sr=self.sr, bits=32, overwrite=overwrite)

    def _fields(self) -> dict:
        return {"what": self.what, "share": round(self.share, 4), "spans": [list(s) for s in self.spans],
                "gain_db": round(self.gain_db, 2), "seconds": len(self.audio) / self.sr}

    def __str__(self) -> str:
        where = ", ".join(f"{a:.2f}-{b:.2f} s" for a, b in self.spans[:6]) + (" ..." if len(self.spans) > 6 else "")
        level = f" (and changed its level by {self.gain_db:+.1f} dB)" if abs(self.gain_db) >= 0.1 else ""
        if self.share < 0.001:                     # spans of a share this small would only point at silence
            return f"{self.what} took away almost nothing ({self.share:.2%} of the sound's energy){level}"
        return (f"{self.what} took away {self.share:.1%} of the sound's energy{level}"
                + (f"; most of it at {where}" if self.spans else "; nowhere more than half of it"))


def removed(x: np.ndarray, effects, sr: int = audio.SR, *, what: str = "") -> Removed:
    """What `effects` take away from `x` (0.1.4): before minus after, how much of the energy that is, and the
    spans (in 50 ms blocks) where more than half of the sound went, so a gate that ate the breaths or the tail of
    a drone, or a de-esser that took the consonants, is heard and seen instead of trusted."""
    x = np.asarray(x, np.float32)
    if x.ndim == 1:
        x = x[:, None]
    y = apply(x, effects, sr)
    # a compressor's make-up gain or an EQ's overall lift is a level change, not something taken away: the sound
    # after is first scaled to match the sound before as closely as it can, and the change is reported apart
    yy = float((y.astype(np.float64) ** 2).sum())
    g = float((x.astype(np.float64) * y).sum()) / yy if yy > 0 else 1.0
    g = g if g > 1e-6 else 1.0
    gone = (x - g * y).astype(np.float32)
    total = float((x.astype(np.float64) ** 2).sum())
    share = float((gone.astype(np.float64) ** 2).sum()) / total if total > 0 else 0.0
    b = max(1, int(0.05 * sr))
    n = len(x) // b
    spans: list[tuple[float, float]] = []
    if n:
        ex = (x[:n * b].astype(np.float64) ** 2).reshape(n, b, -1).sum((1, 2))
        eg = (gone[:n * b].astype(np.float64) ** 2).reshape(n, b, -1).sum((1, 2))
        loud = ex > max(float(np.max(ex)), 1e-20) * 1e-6               # blocks with sound in them (not digital silence)
        hit = loud & (eg > 0.5 * ex)
        i = 0
        while i < n:
            if hit[i]:
                j = i
                while j + 1 < n and hit[j + 1]:
                    j += 1
                spans.append((round(i * b / sr, 3), round((j + 1) * b / sr, 3)))
                i = j + 1
            else:
                i += 1
    names = what or ", ".join(e if isinstance(e, str) else getattr(e, "name", "an effect")
                              for e in (effects if isinstance(effects, (list, tuple)) else [effects]))
    return Removed(gone, sr, share, spans, names, gain_db=float(-20 * np.log10(g)))

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Sound for 360-degree video and for headphones (0.1.3, decision D72).

    >>> amb = nl.spatial.ambisonics(mix.audio, "5.1")       # first-order AmbiX: W, Y, Z, X (ACN order, SN3D)
    >>> nl.spatial.write_ambix_plan(amb, "film-ambix.wav").apply()
    >>> ears = nl.spatial.binaural(mix.audio, "5.1")        # the 5.1 mix as heard on headphones
    >>> nl.audio.write_plan(ears, "film-headphones.wav").apply()

**Ambisonics** describes a sound field instead of speakers: at first order, four channels (W, the pressure, and Y,
Z, X, front-back, left-right and up-down) that a 360-degree player turns as the viewer looks round. niveuler writes
AmbiX, the form YouTube and Facebook take: channels in ACN order (W, Y, Z, X) with SN3D weights. A speaker mix is
encoded by treating each speaker as a source at its angle; `encode` places one sound at any direction, height
included. A WAV for YouTube still needs Google's spatial-media metadata tool to be marked as Ambisonics (FFmpeg
does not write that mark).

**Binaural** sound is what two ears hear: a sound on the left reaches the left ear first (up to about 0.7 ms) and
louder in the treble, because the head shadows the far ear. niveuler renders each speaker of a mix as a virtual
speaker with the spherical-head model of Brown and Duda (1998): Woodworth's arrival times and a head-shadow filter
for a head of 8.75 cm radius. That places sound clearly left and right and gives it some width, but with no ears
(pinnae) it is weak at front against back and at height, and sound tends to sit inside the head. Measured HRTFs do
better; they are not bundled. The LFE is left out, as in the stereo fold-down.
"""
from __future__ import annotations

import io
import wave
from pathlib import Path

import numpy as np

from . import audio, layouts
from .plan import Plan, Step

SPEED_OF_SOUND = 343.0
HEAD_RADIUS = 0.0875
ALPHA_MIN, THETA_MIN = 0.1, 150.0        # Brown and Duda's head-shadow constants
TAPS = 512


def encode(mono, angle: float | str = 0.0, elevation: float = 0.0) -> np.ndarray:
    """One sound as first-order AmbiX (samples, 4): W, Y, Z, X. `angle` as niveuler gives it (0 ahead, -90 left, 90
    right, 180 behind, or a name such as "rear left"); `elevation` in degrees up from the horizon."""
    x = np.asarray(mono, np.float32)
    if x.ndim == 2:
        x = x.mean(1)
    az = np.radians(-layouts.direction(angle))        # AmbiX turns anticlockwise: left is +90
    el = np.radians(float(elevation))
    g = np.array([1.0, np.sin(az) * np.cos(el), np.sin(el), np.cos(az) * np.cos(el)], np.float32)
    return x[:, None] * g


def ambisonics(x, layout=None) -> np.ndarray:
    """A speaker mix as first-order AmbiX (samples, 4), each speaker encoded at its own angle (the LFE left out)."""
    x = np.asarray(x, np.float32)
    if x.ndim == 1:
        x = x[:, None]
    lay = layouts.get(layout) if layout is not None else layouts.detect(x)
    if lay.n != x.shape[1]:
        raise ValueError(f"{lay.name} has {lay.n} channels, the audio has {x.shape[1]}")
    out = np.zeros((len(x), 4), np.float32)
    for k, ang in enumerate(lay.angles):
        if ang is not None:
            out += encode(x[:, k], ang)
    return out


def decode(amb, layout="quad") -> np.ndarray:
    """First-order AmbiX back to speakers (a basic projection decoder), to listen to or check an encode."""
    a = np.asarray(amb, np.float32)
    if a.ndim != 2 or a.shape[1] != 4:
        raise ValueError("AmbiX audio has four channels: W, Y, Z, X")
    lay = layouts.get(layout)
    out = np.zeros((len(a), lay.n), np.float32)
    if lay.name == "mono":
        out[:, 0] = a[:, 0]                          # one speaker hears the omni part only
        return out
    spk = [k for k, g in enumerate(lay.angles) if g is not None]
    for k in spk:
        az = np.radians(-float(lay.angles[k] or 0.0))
        out[:, k] = (a[:, 0] + 2 * (a[:, 1] * np.sin(az) + a[:, 3] * np.cos(az))) / len(spk)
    return out


def write_ambix_plan(amb, path, *, sr: int = audio.SR, overwrite: bool = False) -> Plan:
    """A plan to write AmbiX as a 24-bit WAV with no speaker labels (four channels, W Y Z X), as 360-degree players
    expect. Mark it for YouTube with Google's spatial-media metadata tool."""
    a = np.asarray(amb, np.float32)
    if a.ndim != 2 or a.shape[1] != 4:
        raise ValueError("AmbiX audio has four channels: W, Y, Z, X (nl.spatial.ambisonics makes them)")
    out = Path(path).expanduser().resolve()
    if out.suffix.lower() != ".wav":
        raise ValueError(f"AmbiX is written as .wav, not {out.suffix or 'a name without an extension'}")

    def run():
        from .config import new_temp
        s = np.clip(np.nan_to_num(a), -1, 1 - 2 ** -23)
        q = (s * 2 ** 23).astype("<i4")
        raw = q.astype("<i4").view(np.uint8).reshape(-1, 4)[:, :3].tobytes()   # little-endian 24-bit
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:            # plain PCM: no channel mask, so no speaker names
            w.setnchannels(4)
            w.setsampwidth(3)
            w.setframerate(sr)
            w.writeframes(raw)
        tmp = new_temp(out.parent, f".{out.stem}.", ".part.wav")
        try:
            tmp.write_bytes(buf.getvalue())
            tmp.replace(out)
        finally:
            tmp.unlink(missing_ok=True)

    return Plan(f"write {len(a) / sr:.1f} s of AmbiX", overwrite=overwrite,
                steps=[Step("24-bit WAV, 4 channels (W Y Z X, ACN order, SN3D)", [str(out)], est_bytes=len(a) * 12 + 44,
                            est_seconds=len(a) / sr / 300, run=run)])


def _ear_angle(source_deg: float, ear_deg: float) -> float:
    """Degrees between a source and an ear's axis, 0 to 180."""
    d = abs((source_deg - ear_deg + 180.0) % 360.0 - 180.0)
    return float(d)


def head_response(angle: float, sr: int = audio.SR, *, radius: float = HEAD_RADIUS) -> np.ndarray:
    """The two ears' impulse responses (TAPS, 2) for a source at `angle` (niveuler's degrees), by Brown and Duda's
    spherical-head model: Woodworth's arrival time and the one-pole, one-zero head shadow."""
    theta = layouts.direction(angle)
    w0 = SPEED_OF_SOUND / radius
    f = np.fft.rfftfreq(TAPS, 1 / sr)
    w = 2 * np.pi * f
    irs = []
    for ear in (-90.0, 90.0):                          # left, right
        th = _ear_angle(theta, ear)
        alpha = (1 + ALPHA_MIN / 2) + (1 - ALPHA_MIN / 2) * np.cos(np.radians(th / THETA_MIN * 180.0))
        shadow = (1 + 1j * alpha * w / (2 * w0)) / (1 + 1j * w / (2 * w0))
        if th < 90:
            delay = -radius / SPEED_OF_SOUND * np.cos(np.radians(th))
        else:
            delay = radius / SPEED_OF_SOUND * np.radians(th - 90.0)
        delay += radius / SPEED_OF_SOUND + 64 / sr     # never negative: every response starts 64 samples in
        H = shadow * np.exp(-1j * w * delay)
        h = np.fft.irfft(H, TAPS)
        h *= np.hanning(TAPS * 2)[TAPS:] ** 0.25       # a gentle taper so the tail does not ring
        irs.append(h.astype(np.float32))
    return np.stack(irs, 1)


def binaural(x, layout=None, *, sr: int = audio.SR, radius: float = HEAD_RADIUS) -> np.ndarray:
    """A speaker mix as headphones should hear it (samples, 2): each speaker a virtual source at its angle through a
    spherical head (see the module notes for what this model can and cannot place). The LFE is left out, as in the
    stereo fold-down; the level is that of the fold-down for a sound in front."""
    from . import dsp
    x = np.asarray(x, np.float32)
    if x.ndim == 1:
        x = x[:, None]
    lay = layouts.get(layout) if layout is not None else layouts.detect(x)
    if lay.n != x.shape[1]:
        raise ValueError(f"{lay.name} has {lay.n} channels, the audio has {x.shape[1]}")
    if lay.name == "mono":
        x, lay = layouts.convert(x, "stereo", "mono"), layouts.get("stereo")
    out = np.zeros((len(x), 2), np.float32)
    keep = [k for k, a in enumerate(lay.angles) if a is not None]
    for ear in (0, 1):
        ir = np.stack([head_response(float(lay.angles[k] or 0.0), sr, radius=radius)[:, ear] for k in keep], 1)
        out[:, ear] = dsp._convolve(x[:, keep], ir).sum(1)
    return (out * np.float32(np.sqrt(0.5) * _front_gain(sr, radius))).astype(np.float32)


def _front_gain(sr: int, radius: float) -> float:
    """The gain that gives a sound straight ahead the same power through the head as without it, over 20 Hz to
    20 kHz: the head shadow dims the treble even in front, which made binaural 2.3 dB quieter than the fold-down."""
    h = head_response(0.0, sr, radius=radius)[:, 0]
    f = np.fft.rfftfreq(TAPS, 1 / sr)
    band = (f >= 20) & (f <= min(20000.0, sr / 2))
    return float(1 / np.sqrt((np.abs(np.fft.rfft(h))[band] ** 2).mean()))

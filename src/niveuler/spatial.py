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
        raise ValueError(f"{lay.name} has {lay.n} channels, the audio has {x.shape[1]}: convert one to match"
                         + (f"; read the file with nl.audio.read(path, layout={lay.name!r}), since read() folds to "
                            f"stereo unless asked" if x.shape[1] == 2 and lay.n > 2 else ""))
    out = np.zeros((len(x), 4), np.float32)
    for k, ang in enumerate(lay.angles):
        if ang is not None:
            out += encode(x[:, k], ang)
    return out


def decode(amb, layout="quad") -> np.ndarray:
    """First-order AmbiX back to speakers (a basic projection decoder), to listen to or check an encode."""
    a = np.asarray(amb, np.float32)
    if a.ndim != 2 or a.shape[1] != 4:
        raise ValueError("AmbiX audio has four channels: W, Y, Z, X: pass a four-channel file")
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
        raise ValueError(f"AmbiX is written as .wav, not {out.suffix or 'a name without an extension'}: name it .wav")

    def run():
        from .config import temp_beside
        s = np.clip(np.nan_to_num(a), -1, 1 - 2 ** -23)
        q = (s * 2 ** 23).astype("<i4")
        raw = q.view(np.uint8).reshape(-1, 4)[:, :3].tobytes()   # little-endian 24-bit
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:            # plain PCM: no channel mask, so no speaker names
            w.setnchannels(4)
            w.setsampwidth(3)
            w.setframerate(sr)
            w.writeframes(raw)
        tmp = temp_beside(out)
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


class HRIRs:
    """Measured head responses (0.1.3): the two ears' impulse responses for sources round a real (or dummy) head,
    by angle in niveuler's degrees (negative to the left). Made by `hrirs(path)`; used by binaural(hrir=...)."""

    def __init__(self, angles: list[float], irs: list[np.ndarray], sr: int, source: str):
        if not angles:
            raise ValueError("no head responses were found: check the folder or the .sofa file")
        self.angles, self.irs, self.sr, self.source = angles, irs, sr, source

    def nearest(self, angle: float) -> np.ndarray:
        """The two ears' responses (samples, 2) measured nearest `angle`."""
        d = [abs((a - angle + 180) % 360 - 180) for a in self.angles]
        return self.irs[int(np.argmin(d))]

    def __repr__(self) -> str:
        return f"HRIRs({len(self.angles)} directions at {self.sr} Hz from {Path(self.source).name})"


def _resample(ir: np.ndarray, src: int, dst: int) -> np.ndarray:
    if src == dst:
        return ir
    n = max(8, int(round(len(ir) * dst / src)))
    return (np.fft.irfft(np.fft.rfft(ir, axis=0), n=n, axis=0) * (n / len(ir))).astype(np.float32)[: n]


def hrirs(path, *, sr: int = audio.SR, left_positive: bool = False) -> HRIRs:
    """Head responses from your own measurements, for binaural(hrir=...) (0.1.3):

    - a folder of stereo WAV (or FLAC) files, one per direction, each named with its angle in degrees: ``30.wav``,
      ``azi_-110.wav``, ``hrir_330.wav``. Names may also carry an elevation (``..._elev_0...`` or ``..._el15...``); only
      files at 0 elevation, or with none, are used. Angles count as niveuler's (negative to the left) unless
      `left_positive=True`, as many measured sets count them.
    - a .sofa file (the AES69 standard most HRIR collections use, SimpleFreeFieldHRIR), read with h5py if it is
      installed (`pip install "niveuler[sofa]"`): the measurements nearest the ear's height, SOFA's angles (left positive)
      turned into niveuler's.

    Responses are resampled to `sr` when they were measured at another rate."""
    import re
    src = Path(path).expanduser()
    angles: list[float] = []
    irs: list[np.ndarray] = []
    if src.is_dir():
        for f in sorted(src.iterdir()):
            if f.suffix.lower() not in (".wav", ".flac", ".aif", ".aiff"):
                continue
            stem = f.stem.lower()
            el = re.search(r"(?<![a-z])el(?:ev(?:ation)?)?[_ -]?(-?\d+(?:\.\d+)?)", stem)
            if el and abs(float(el.group(1))) > 0.5:
                continue
            rest = stem[:el.start()] + stem[el.end():] if el else stem
            m = re.search(r"-?\d+(?:\.\d+)?", rest)
            if not m:
                continue
            a = float(m.group(0))
            angles.append(layouts.direction(-a if left_positive else a))
            ir = audio.read(f, sr=sr, channels=2)
            irs.append(ir[: min(len(ir), sr)])               # at most a second: a head response is milliseconds
        if not angles:
            raise ValueError(f"{src} has no WAV or FLAC head responses named with their angle (\"30.wav\")")
        return HRIRs(angles, irs, sr, str(src))
    if src.suffix.lower() == ".sofa":
        try:
            import h5py
        except ImportError:
            raise ImportError("reading a .sofa file needs h5py (pip install 'niveuler[sofa]'); or export the responses "
                              "as a folder of WAV files named by angle") from None
        with h5py.File(src, "r") as h:
            d = h.get("Data.IR")
            if not isinstance(d, h5py.Dataset) or d.ndim != 3 or d.shape[1] != 2:
                raise ValueError(f"{src.name} is not a two-ear SOFA set (SimpleFreeFieldHRIR)")
            if d.external or getattr(d, "is_virtual", False) or d.shape[0] > 20_000:
                raise ValueError(f"{src.name} keeps its responses in other files, or holds over 20,000 of them: "
                                 f"not read")         # shape is checked before reading (security review of 0.1.3)
            rate = int(np.asarray(h["Data.SamplingRate"]).ravel()[0])
            if not 8_000 <= rate <= 384_000:
                raise ValueError(f"{src.name} gives a sampling rate of {rate} Hz, outside 8 to 384 kHz: use another set of head responses")
            ir = np.asarray(d[:, :, : rate], np.float32)                 # at most a second per response
            pos = np.asarray(h["SourcePosition"], np.float64)            # azimuth, elevation, distance
        if pos.ndim != 2 or pos.shape[0] != ir.shape[0] or pos.shape[1] < 2:
            raise ValueError(f"{src.name} is not a two-ear SOFA set (SimpleFreeFieldHRIR)")
        elev = pos[:, 1]
        flat = elev[np.argmin(np.abs(elev))]
        for k in np.flatnonzero(np.abs(elev - flat) < 0.5):
            angles.append(layouts.direction(-float(pos[k, 0])))      # SOFA counts left as positive
            irs.append(_resample(ir[k].T, rate, sr))
        return HRIRs(angles, irs, sr, str(src))
    raise ValueError(f"{src} is neither a folder of head responses nor a .sofa file: pass one of those")


def binaural(x, layout=None, *, sr: int = audio.SR, radius: float = HEAD_RADIUS, hrir=None) -> np.ndarray:
    """A speaker mix as headphones should hear it (samples, 2): each speaker a virtual source at its angle through a
    spherical head (see the module notes for what this model can and cannot place). The LFE is left out, as in the
    stereo fold-down; the level is that of the fold-down for a sound in front.

    `hrir` uses measured head responses instead of the model (0.1.3): a folder of WAVs named by angle, a .sofa
    file, or `hrirs(...)`. Each speaker takes the measurement nearest its angle; the level is matched the same way."""
    from . import dsp
    if hrir is not None:
        return _measured(x, layout, hrir if isinstance(hrir, HRIRs) else hrirs(hrir, sr=sr), sr)
    x = np.asarray(x, np.float32)
    if x.ndim == 1:
        x = x[:, None]
    lay = layouts.get(layout) if layout is not None else layouts.detect(x)
    if lay.n != x.shape[1]:
        raise ValueError(f"{lay.name} has {lay.n} channels, the audio has {x.shape[1]}: convert one to match"
                         + (f"; read the file with nl.audio.read(path, layout={lay.name!r}), since read() folds to "
                            f"stereo unless asked" if x.shape[1] == 2 and lay.n > 2 else ""))
    if lay.name == "mono":
        x, lay = layouts.convert(x, "stereo", "mono"), layouts.get("stereo")
    keep = [k for k, a in enumerate(lay.angles) if a is not None]
    irs = np.stack([head_response(float(lay.angles[k] or 0.0), sr, radius=radius) for k in keep], 1)   # (m, ch, 2)
    out = dsp._convolve_sum(x[:, keep], irs)
    return (out * np.float32(np.sqrt(0.5) * _front_gain(sr, radius))).astype(np.float32)


def _measured(x, layout, h: HRIRs, sr: int) -> np.ndarray:
    from . import dsp
    if h.sr != sr:
        raise ValueError(f"the head responses are at {h.sr} Hz and the sound at {sr} Hz; load them with sr={sr}")
    x = np.asarray(x, np.float32)
    if x.ndim == 1:
        x = x[:, None]
    lay = layouts.get(layout) if layout is not None else layouts.detect(x)
    if lay.n != x.shape[1]:
        raise ValueError(f"{lay.name} has {lay.n} channels, the audio has {x.shape[1]}: convert one to match"
                         + (f"; read the file with nl.audio.read(path, layout={lay.name!r}), since read() folds to "
                            f"stereo unless asked" if x.shape[1] == 2 and lay.n > 2 else ""))
    if lay.name == "mono":
        x, lay = layouts.convert(x, "stereo", "mono"), layouts.get("stereo")
    keep = [k for k, a in enumerate(lay.angles) if a is not None]
    n = max(len(h.nearest(float(lay.angles[k] or 0.0))) for k in keep)
    irs = np.zeros((n, len(keep), 2), np.float32)
    for j, k in enumerate(keep):
        r = h.nearest(float(lay.angles[k] or 0.0))
        irs[: len(r), j] = r[:, :2]
    out = dsp._convolve_sum(x[:, keep], irs)
    front = h.nearest(0.0)
    f = np.fft.rfftfreq(len(front), 1 / sr)
    band = (f >= 20) & (f <= min(20000.0, sr / 2))
    power = (np.abs(np.fft.rfft(front, axis=0))[band] ** 2).mean()
    return (out * np.float32(np.sqrt(0.5) / np.sqrt(max(float(power), 1e-12)))).astype(np.float32)


def _front_gain(sr: int, radius: float) -> float:
    """The gain that gives a sound straight ahead the same power through the head as without it, over 20 Hz to
    20 kHz: the head shadow dims the treble even in front, which made binaural 2.3 dB quieter than the fold-down."""
    h = head_response(0.0, sr, radius=radius)[:, 0]
    f = np.fft.rfftfreq(TAPS, 1 / sr)
    band = (f >= 20) & (f <= min(20000.0, sr / 2))
    return float(1 / np.sqrt((np.abs(np.fft.rfft(h))[band] ** 2).mean()))

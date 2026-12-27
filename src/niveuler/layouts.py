# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Channel layouts: which speakers a mix has, where they stand, and how sound moves between layouts (0.1.3).

    >>> nl.layouts.get("5.1").speakers                  # ('FL', 'FR', 'FC', 'LFE', 'BL', 'BR')
    >>> nl.layouts.convert(stereo_clip, "5.1")          # front left and right only: no surround is invented
    >>> nl.layouts.fold_down(mix_51)                    # the stereo a TV makes of it (ITU-R BS.775)

Speaker names and orders are FFmpeg's, which are the WAV and SMPTE orders, so files carry them unchanged.
Angles are degrees round the listener, 0 straight ahead, negative to the left (ITU-R BS.775 and BS.2051).

Moving sound between layouts follows three rules, so nothing is made up and nothing is lost:
- a speaker both layouts have keeps its sound;
- going to fewer speakers, each missing one goes to the nearest remaining speaker by angle, 3 dB down when it
  lands 60 degrees or more away (so a 5.1 to stereo fold-down is the ITU one: centre and surrounds at -3 dB);
  the LFE is left out, as in the ITU downmix, because the main channels already carry the full range;
- going to more speakers, sound stays where it was: stereo stays in the front pair, mono goes to the centre
  speaker when there is one (dialogue's place in film), and the LFE and the surrounds stay silent.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Layout:
    """A channel layout: its name, FFmpeg's speaker names in channel order, and each speaker's angle."""

    name: str
    speakers: tuple[str, ...]
    angles: tuple[float | None, ...]       # None for the LFE, which has no direction

    @property
    def n(self) -> int:
        return len(self.speakers)

    def index(self, speaker: str) -> int | None:
        return self.speakers.index(speaker) if speaker in self.speakers else None

    def __str__(self) -> str:
        return f"{self.name} ({self.n} channels: {' '.join(self.speakers)})"


LAYOUTS: dict[str, Layout] = {
    "mono": Layout("mono", ("FC",), (0.0,)),
    "stereo": Layout("stereo", ("FL", "FR"), (-30.0, 30.0)),
    "quad": Layout("quad", ("FL", "FR", "BL", "BR"), (-45.0, 45.0, -135.0, 135.0)),
    "5.1": Layout("5.1", ("FL", "FR", "FC", "LFE", "BL", "BR"), (-30.0, 30.0, 0.0, None, -110.0, 110.0)),
    "7.1": Layout("7.1", ("FL", "FR", "FC", "LFE", "BL", "BR", "SL", "SR"),
                  (-30.0, 30.0, 0.0, None, -150.0, 150.0, -90.0, 90.0)),
}
BY_CHANNELS = {lay.n: lay for lay in LAYOUTS.values()}   # 1, 2, 4, 6 and 8 channels name one layout each


def get(layout: Layout | str | int) -> Layout:
    """A layout by name ("mono", "stereo", "quad", "5.1", "7.1"), by channel count, or as given."""
    if isinstance(layout, Layout):
        return layout
    if isinstance(layout, int) and not isinstance(layout, bool):
        if layout in BY_CHANNELS:
            return BY_CHANNELS[layout]
        raise ValueError(f"no layout has {layout} channels; layouts have {', '.join(map(str, sorted(BY_CHANNELS)))}")
    key = str(layout).strip().lower()
    if key in LAYOUTS:
        return LAYOUTS[key]
    raise ValueError(f"no channel layout called {layout!r}; layouts are {', '.join(LAYOUTS)}")


def _gap(a: float, b: float) -> float:
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def matrix(src: Layout | str | int, dst: Layout | str | int) -> np.ndarray:
    """The (src channels, dst channels) gain matrix that moves sound from one layout to another (rules above)."""
    s, d = get(src), get(dst)
    m = np.zeros((s.n, d.n), np.float32)
    if s.name == d.name:
        return np.eye(s.n, dtype=np.float32)
    if d.name == "mono":                                   # mono is the average of the stereo fold-down
        return (matrix(s, "stereo") @ np.array([[0.5], [0.5]], np.float32)).astype(np.float32)
    if s.name == "mono":
        c = d.index("FC")
        if c is not None:
            m[0, c] = 1.0
        else:                                              # no centre: both front speakers, as stereo always did
            fl, fr = d.index("FL"), d.index("FR")
            assert fl is not None and fr is not None        # every layout without a centre has a front pair
            m[0, fl], m[0, fr] = 1.0, 1.0
        return m
    fewer = d.n < s.n
    for i, (spk, ang) in enumerate(zip(s.speakers, s.angles)):
        j = d.index(spk)
        if spk == "LFE":
            if j is not None:
                m[i, j] = 1.0
            continue                                       # dropped going down, as in the ITU downmix
        if j is not None and not (fewer is False and _gap(ang, d.angles[j]) > 30):  # type: ignore[arg-type]
            m[i, j] = 1.0
            continue
        cands = [(k, a) for k, a in enumerate(d.angles) if a is not None]
        best = min(_gap(ang, a) for _, a in cands)         # type: ignore[arg-type]
        near = [k for k, a in cands if abs(_gap(ang, a) - best) < 1e-6]   # type: ignore[arg-type]
        g = (0.7071 if best >= 60 else 1.0) / (np.sqrt(len(near)) if len(near) > 1 else 1.0)
        for k in near:                                     # a centre between two speakers is split equally
            m[i, k] = g
    return m


def detect(x: np.ndarray) -> Layout:
    """The layout an array is in, from its channel count: (n,) and (n, 1) are mono."""
    x = np.asarray(x)
    ch = 1 if x.ndim == 1 else x.shape[1]
    return get(ch)


def convert(x: np.ndarray, to: Layout | str | int, src: Layout | str | int | None = None) -> np.ndarray:
    """Audio shaped (samples,) or (samples, channels) in `src` (detected from the channel count when not given),
    moved into layout `to` as float32 (samples, channels)."""
    x = np.asarray(x, dtype=np.float32)
    if x.ndim == 1:
        x = x[:, None]
    if x.ndim != 2:
        raise ValueError(f"audio must be shaped (samples,) or (samples, channels), got {x.shape}")
    s = get(src) if src is not None else detect(x)
    if s.n != x.shape[1]:
        raise ValueError(f"{s.name} has {s.n} channels, the audio has {x.shape[1]}")
    d = get(to)
    if s.name == d.name:
        return x
    return (x @ matrix(s, d)).astype(np.float32)


def fold_down(x: np.ndarray, src: Layout | str | int | None = None) -> np.ndarray:
    """The stereo a television or phone makes of a surround mix (centre and surrounds at -3 dB, LFE left out)."""
    return convert(x, "stereo", src)

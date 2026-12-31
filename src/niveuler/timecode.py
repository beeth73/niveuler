# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""SMPTE timecode and frame rates, kept apart as editors keep them (0.1.4).

    >>> from niveuler import timecode
    >>> timecode.frames("01:00:10:12", 25)          # 90262
    >>> timecode.of(90262, 25)                      # "01:00:10:12"
    >>> timecode.of(1800, "29.97")                  # "00:01:00;02": drop-frame skips ;00 and ;01 each minute
    >>> timecode.rate("23.976")                     # Rate(24000/1001, nominal 24, drop False)

23.976 is not 24, and 29.97 is not 30: a cut made at one and read at the other drifts by 3.6 s an hour. So a
rate is an exact fraction with its nominal frame count, and drop-frame (29.97 and 59.94 only) is a way of
numbering frames, written with ";" before the frames, not a different rate. Nothing here guesses: a timecode
that does not exist (00:01:00;00 in drop-frame) is refused.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

__all__ = ["Rate", "rate", "frames", "of", "seconds", "RATES"]


@dataclass(frozen=True)
class Rate:
    fps: Fraction           # exact frames a second: 30000/1001 for 29.97
    nominal: int            # the frame count a timecode second holds: 30
    drop: bool = False      # drop-frame numbering (29.97 and 59.94 only)

    @property
    def name(self) -> str:
        f = float(self.fps)
        n = f"{f:.3f}".rstrip("0").rstrip(".") if self.fps.denominator != 1 else str(self.nominal)
        return n + (" DF" if self.drop else "")

    def __float__(self) -> float:
        return float(self.fps)


RATES = {
    "23.976": Rate(Fraction(24000, 1001), 24), "24": Rate(Fraction(24), 24), "25": Rate(Fraction(25), 25),
    "29.97": Rate(Fraction(30000, 1001), 30, True), "29.97 NDF": Rate(Fraction(30000, 1001), 30),
    "30": Rate(Fraction(30), 30), "48": Rate(Fraction(48), 48), "50": Rate(Fraction(50), 50),
    "59.94": Rate(Fraction(60000, 1001), 60, True), "59.94 NDF": Rate(Fraction(60000, 1001), 60),
    "60": Rate(Fraction(60), 60),
}


def rate(r, *, drop: bool | None = None) -> Rate:
    """A Rate from a name ("23.976", "29.97", "29.97 NDF", "25"), a number (29.97, 25, 30000/1001 as a Fraction)
    or a Rate. 29.97 and 59.94 count drop-frame unless `drop=False` (or " NDF"); a number within 0.01 of a known
    rate is that rate. Anything else is refused rather than guessed."""
    if isinstance(r, Rate):
        out = r
    elif isinstance(r, str):
        key = " ".join(r.upper().replace("FPS", "").split()).replace("DF", "").strip()
        key = key.replace(" N", " NDF") if key.endswith(" N") else key
        if key not in RATES:
            raise ValueError(f"no frame rate called {r!r}; rates are {', '.join(RATES)}")
        out = RATES[key]
    elif isinstance(r, (int, float, Fraction)) and not isinstance(r, bool):
        f = float(r)
        near = [v for k, v in RATES.items() if "NDF" not in k and abs(float(v.fps) - f) < 0.01]
        if not near:
            raise ValueError(f"{f:g} frames a second is not a rate niveuler numbers timecode for "
                             f"({', '.join(k for k in RATES if 'NDF' not in k)}): use one of those")
        out = near[0]
    else:
        raise ValueError(f"a frame rate is a name or a number, not {r!r}")
    if drop is not None and drop != out.drop:
        if drop and out.fps.denominator == 1:
            raise ValueError(f"drop-frame exists only at 29.97 and 59.94, not {out.name}")
        out = Rate(out.fps, out.nominal, drop)
    return out


TC = re.compile(r"(-)?(\d{1,2})[:;.](\d{2})[:;.](\d{2})([:;.])(\d{2,3})")


def _drops(r: Rate) -> int:
    return 2 * (r.nominal // 30)               # frame numbers skipped each minute: 2 at 29.97, 4 at 59.94


def frames(tc: str, r) -> int:
    """The frame count of a timecode at a rate ("01:00:00:00" at 25 is 90000). A ";" before the frames, or a
    drop-frame rate, numbers it drop-frame; a timecode drop-frame skips is refused."""
    r = rate(r)
    m = TC.fullmatch(tc.strip()) if isinstance(tc, str) else None
    if not m:
        raise ValueError(f"a timecode is HH:MM:SS:FF (HH:MM:SS;FF for drop-frame), not {tc!r}, such as 01:00:00:00")
    neg, h, mi, s, sep, f = m.groups()
    h, mi, s, f = int(h), int(mi), int(s), int(f)
    drop = r.drop or sep == ";"
    if drop and not r.drop:
        r = rate(r, drop=True)
    if mi > 59 or s > 59 or f >= r.nominal:
        raise ValueError(f"{tc} is not a timecode at {r.name}: minutes and seconds run to 59, frames to "
                         f"{r.nominal - 1}")
    n = ((h * 60 + mi) * 60 + s) * r.nominal + f
    if drop:
        d = _drops(r)
        if s == 0 and f < d and mi % 10:
            raise ValueError(f"{tc} does not exist in drop-frame: {r.name} skips frames ;00 to ;{d - 1:02d} at the "
                             f"start of each minute except every tenth")
        total_min = h * 60 + mi
        n -= d * (total_min - total_min // 10)
    return -n if neg else n


def of(n: int, r) -> str:
    """The timecode of frame `n` at a rate: "HH:MM:SS:FF", or "HH:MM:SS;FF" when the rate counts drop-frame."""
    r = rate(r)
    if isinstance(n, bool) or not isinstance(n, int):
        raise ValueError(f"a frame count is a whole number, not {n!r}")
    sign, n = ("-" if n < 0 else ""), abs(n)
    if r.drop:
        d = _drops(r)
        per10 = r.nominal * 600 - d * 9           # frames in ten minutes, drop-frame
        per1 = r.nominal * 60 - d                 # frames in a minute that drops
        tens, rest = divmod(n, per10)
        n += d * 9 * tens + (d * ((rest - d) // per1) if rest >= d else 0)
    f = n % r.nominal
    s = n // r.nominal % 60
    mi = n // (r.nominal * 60) % 60
    h = n // (r.nominal * 3600)
    return f"{sign}{h:02d}:{mi:02d}:{s:02d}{';' if r.drop else ':'}{f:02d}"


def seconds(tc: str, r) -> float:
    """A timecode as seconds of real time at its exact rate (01:00:00;00 at 29.97 DF is 3599.9964 s)."""
    r = rate(r)
    return float(frames(tc, r) / r.fps)

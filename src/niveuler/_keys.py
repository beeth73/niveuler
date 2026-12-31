# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Keyframes checked one way (0.1.4): pan, layer values and volume automation each checked their own times
before; the rule is the same everywhere: numbers, as many times as values, within the cut, in order."""
from __future__ import annotations

import numpy as np


def is_keys(v) -> bool:
    """Whether `v` has the shape of keyframes: two lists or tuples, times and values."""
    return isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(p, (list, tuple)) for p in v)


def times(what: str, ts, values, hi: float, *, max_keys: int, rising: bool = False, noun: str = "values") -> list[float]:
    """The keyframe times as floats, after checking them: numbers (never True or False) from 0 to `hi`, as many as
    `values`, 1 to `max_keys` of them, in order (strictly rising when `rising`, as a layer needs to ease between
    them). Raises ValueError naming `what`."""
    if not ts or len(ts) != len(values) or len(ts) > max_keys:
        raise ValueError(f"{what} keyframes need the same number of times and {noun}, 1 to {max_keys}: give as many times as values")
    out = []
    for t in ts:
        if isinstance(t, bool) or not isinstance(t, (int, float, np.number)) or not np.isfinite(t):
            raise ValueError(f"{what} keyframe times are numbers of seconds, not {t!r}")
        if not 0 <= float(t) <= hi:
            raise ValueError(f"{what} keyframe times run from 0 to {hi:g} s, not {t!r}")
        out.append(float(t))
    if any((b <= a) if rising else (b < a) for a, b in zip(out, out[1:])):
        raise ValueError(f"{what} keyframe times must {'rise' if rising else 'be in order'}")
    return out

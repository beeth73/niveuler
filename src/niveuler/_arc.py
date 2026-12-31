# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""A grade arc (issue #12): how warm and how strong the grade is at each shot, along a shape you name."""
from __future__ import annotations

from collections.abc import Sequence

import numpy as np

ARCS = {"rise": (0.0, 1.0), "fall": (1.0, 0.0), "peak": (0.0, 1.0, 0.0), "valley": (1.0, 0.0, 1.0)}


def grade_arc(arc: str | Sequence[float], shots: int, *, warmth: float = 0.3) -> list[dict[str, float]]:
    """For each of `shots` shots: {"level" (0 to 1 along the arc), "warmth" (-warmth at 0 to +warmth at 1),
    "strength" (the level)}.

    - `arc`: "rise", "fall", "peak", "valley", or two or more levels from 0 to 1, spread evenly over the film.
    - `warmth`: the most the warmth moves either way, up to 1."""
    if isinstance(shots, bool) or not isinstance(shots, int) or not 1 <= shots <= 100_000:
        raise ValueError(f"shots is {shots!r}: give the number of shots, len(tl.shots), at least 1")
    if not 0 <= warmth <= 1:
        raise ValueError(f"warmth is {warmth!r}: give a number from 0 to 1")
    if isinstance(arc, str):
        if arc not in ARCS:
            raise ValueError(f"no arc called {arc!r}: use one of {', '.join(ARCS)}, or a list of levels from 0 to 1")
        points = np.asarray(ARCS[arc], float)
    else:
        points = np.asarray(arc, float)
        if points.ndim != 1 or len(points) < 2 or not np.isfinite(points).all() \
                or points.min() < 0 or points.max() > 1:
            raise ValueError("an arc of your own is two or more levels from 0 to 1, such as [0, 0.3, 1]")
    at = np.linspace(0, 1, shots) if shots > 1 else np.array([0.5])
    levels = np.interp(at, np.linspace(0, 1, len(points)), points)
    return [{"level": round(float(v), 3), "warmth": round(float((2 * v - 1) * warmth), 3),
             "strength": round(float(v), 3)} for v in levels]

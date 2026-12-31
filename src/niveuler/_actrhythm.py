# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The rhythm of each act (issue #11): how long its shots run, from the shot lengths and where the acts start."""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np


def act_rhythm(lengths: Sequence[float], boundaries: Sequence[float]) -> list[dict[str, Any]]:
    """A row for each act: act, start_s, shots, seconds, mean_s, median_s, shortest_s, longest_s, cuts_per_min and
    against_film (the act's median shot over the film's: under 1 is quicker than the whole).

    - `lengths`: each shot's seconds, in order (`[s.seconds for s in tl.shots]`, or `review.shots.length_s`).
    - `boundaries`: the seconds each later act starts (0 is taken as the first), as `nl.showreport.acts` takes them.

    A shot belongs to the act it starts in, so `seconds` is the sum of those shots, not the time between boundaries.
    An act no shot starts in has 0 shots and no figures."""
    shots = np.asarray(lengths, dtype=float)
    if shots.ndim != 1 or not shots.size or not np.isfinite(shots).all() or np.any(shots <= 0):
        raise ValueError("shot lengths are a list of positive seconds")
    starts = np.asarray(boundaries, dtype=float)
    if starts.ndim != 1 or not np.isfinite(starts).all():
        raise ValueError("act boundaries are a list of seconds")
    if not starts.size or starts[0] != 0:
        starts = np.concatenate([[0.0], starts])
    if np.any(np.diff(starts) <= 0):
        raise ValueError("act boundaries rise, each later than the one before: sort them")
    total = float(shots.sum())
    if starts[-1] >= total:
        raise ValueError(f"an act starts at {starts[-1]:g} s and the shots run {total:g} s")
    begins = np.concatenate([[0.0], np.cumsum(shots)[:-1]])
    act_of = np.searchsorted(starts, begins + 1e-6, side="right") - 1        # a cut on a boundary opens the act
    whole = float(np.median(shots))
    rows: list[dict[str, Any]] = []
    for i, start in enumerate(starts):
        own = shots[act_of == i]
        row: dict[str, Any] = {"act": i + 1, "start_s": round(float(start), 3), "shots": int(own.size),
                               "seconds": round(float(own.sum()), 3)}
        if own.size:
            median = float(np.median(own))
            row.update(mean_s=round(float(own.mean()), 3), median_s=round(median, 3),
                       shortest_s=round(float(own.min()), 3), longest_s=round(float(own.max()), 3),
                       cuts_per_min=round(60.0 * own.size / float(own.sum()), 2),
                       against_film=round(median / whole, 3))
        else:
            row.update(dict.fromkeys(("mean_s", "median_s", "shortest_s", "longest_s", "cuts_per_min",
                                      "against_film")))
        rows.append(row)
    return rows

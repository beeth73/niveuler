# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The intensity of a cut, second by second (issue #11): how quickly it cuts, how loud it is, where it falls silent
and how strong its colour is, each scaled 0 to 1 against this film, and their mean. It measures; it does not say
what a curve should look like."""
from __future__ import annotations

import os
from collections.abc import Sequence
from typing import Any

import numpy as np
import numpy.typing as npt

SR = 8000
SILENT_DB = -50.0          # a second quieter than this (below full scale) is silence
FLAT = 1e-9


def _scale(x: npt.NDArray[Any]) -> npt.NDArray[Any]:
    """0 to 1 over the film; a series that never changes sits at 0.5."""
    lo, hi = float(x.min()), float(x.max())
    return np.asarray((x - lo) / (hi - lo) if hi - lo > FLAT else np.full(x.shape, 0.5))


def intensity_curve(lengths: Sequence[float], *, mix: str | os.PathLike[str] | npt.NDArray[Any] | None = None,
                    colours: Sequence[Sequence[float]] | None = None, window: float = 10.0) -> dict[str, Any]:
    """The curve of a cut.

    - `lengths`: each shot's seconds, in order.
    - `mix`: the film's sound, as a file or mono samples at 8000 Hz; without it, sound is left out.
    - `colours`: one mean colour (r, g, b from 0 to 1) per shot; without it, colour is left out.
    - `window`: the seconds of the stretch looked for as flattest.

    Returns {"series": name to a value a second (cuts, and loudness and sound_on, saturation and brightness when
    given), "curve": their mean each second, "peak_s", "flattest": {"start_s", "end_s", "spread"}}."""
    shots = np.asarray(lengths, float)
    if shots.ndim != 1 or not shots.size or not np.isfinite(shots).all() or np.any(shots <= 0):
        raise ValueError("lengths are each shot's seconds, all more than 0: pass [s.seconds for s in tl.shots]")
    total = float(shots.sum())
    if total > 6 * 3600:
        raise ValueError(f"the shots run {total / 3600:.1f} h: give one film of at most 6 h")
    if not window >= 2:
        raise ValueError(f"window is {window!r}: give at least 2 seconds")
    seconds = np.arange(max(1, int(np.ceil(total - 1e-6))))
    shot = np.minimum(np.searchsorted(np.cumsum(shots), np.minimum(seconds + 0.5, total - 1e-6), side="right"),
                      len(shots) - 1)
    series = {"cuts": _scale(1.0 / shots[shot])}
    if mix is not None:
        if isinstance(mix, np.ndarray):
            x = np.asarray(mix, float)
        else:
            from . import audio
            x = np.asarray(audio.read(mix, sr=SR, channels=1), float)
        x = x.mean(axis=1) if x.ndim == 2 else x
        if len(x) < SR:
            raise ValueError("the mix is under a second long: pass the film's whole sound, or leave mix out")
        x = np.pad(x[: len(seconds) * SR], (0, max(0, len(seconds) * SR - len(x))))
        db = 10 * np.log10((x.reshape(len(seconds), SR) ** 2).mean(axis=1) + 1e-12)
        series["sound_on"] = (db > SILENT_DB).astype(float)
        series["loudness"] = _scale(np.clip(db, SILENT_DB, None))
    if colours is not None:
        rgb = np.asarray(colours, float)
        if rgb.shape != (len(shots), 3) or not np.isfinite(rgb).all():
            raise ValueError(f"colours are one (r, g, b) from 0 to 1 for each of the {len(shots)} shots")
        high, low = rgb.max(axis=1), rgb.min(axis=1)
        series["saturation"] = _scale(((high - low) / np.maximum(high, 1e-9))[shot])
        series["brightness"] = _scale((rgb @ np.array([0.299, 0.587, 0.114]))[shot])
    curve = np.mean(list(series.values()), axis=0)
    w = min(len(curve), int(round(window)))
    spread = np.array([curve[i:i + w].std() for i in range(len(curve) - w + 1)])
    at = int(np.argmin(spread))
    return {"series": {k: [round(float(v), 3) for v in s] for k, s in series.items()},
            "curve": [round(float(v), 3) for v in curve], "peak_s": int(np.argmax(curve)),
            "flattest": {"start_s": at, "end_s": min(at + w, round(total, 3)), "spread": round(float(spread[at]), 3)}}

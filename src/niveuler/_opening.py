# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""An empty opening (issue #17): a film whose first three seconds hold one still picture, no sound and no title
gives a viewer nothing to stay for. A note to look at; a silent, still start may be meant."""
from __future__ import annotations

import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

OPENING_S = 3.0
SR = 8000
FLOOR_DB = -50.0          # quieter than this (below full scale) is no sound
CHANGE = 0.02             # mean change in a small grey frame (0 to 1) that counts as the picture changing
W, H = 64, 36


def judge_opening(frames: npt.NDArray[Any], sound: npt.NDArray[Any] | None,
                  titles_at: Iterable[float] = ()) -> tuple[float, float, str, str, str] | None:
    """The review row (start_s, end_s, severity, kind, detail) for an empty opening, or None.

    - `frames`: grey frames (n x h x w, 0 to 1) spread over the first 3 s.
    - `sound`: mono samples of the first 3 s, or None when there is no sound.
    - `titles_at`: when the titles start, in seconds."""
    pictures = np.asarray(frames, float)
    if pictures.ndim != 3 or not len(pictures):
        raise ValueError("frames are (n, height, width) grey pictures: read at least one from the film's start")
    if any(t < OPENING_S for t in titles_at):
        return None
    if float(np.abs(pictures - pictures[0]).mean(axis=(1, 2)).max()) >= CHANGE:
        return None
    if sound is not None and len(sound):
        x = np.asarray(sound, float)
        size = SR // 10
        blocks = x[: max(1, len(x) // size) * size]
        blocks = blocks.reshape(-1, size) if len(blocks) % size == 0 else blocks.reshape(1, -1)
        if float(10 * np.log10((blocks ** 2).mean(axis=1).max() + 1e-12)) > FLOOR_DB:
            return None
    return (0.0, OPENING_S, "look", "empty opening",
            "nothing happens in the first 3 s: no picture change, no sound and no title. Open on a moving shot, bring "
            "the sound in at once or add a title, unless the quiet start is meant")


def opening_note(film: str | os.PathLike[str], titles_at: Iterable[float] = ()) -> tuple[float, float, str, str, str] | None:
    """`judge_opening` for a rendered film: reads its first 3 s. Titles drawn into the picture at the very start
    cannot be told from the picture, so pass when the cut's titles begin."""
    from . import _color, _ff, _probe
    path = Path(film).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"{path}: no such film; render it first and pass that file")
    r = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-t", str(OPENING_S), "-i", str(path), "-vf",
                 f"fps=4,scale={W}:{H}:{_color.to709()},format=gray", "-f", "rawvideo", "-"], capture_output=True)
    n = len(r.stdout) // (W * H)
    if r.returncode != 0 or not n:
        raise RuntimeError(f"the start of {path.name} could not be read ({r.stderr.decode(errors='replace').strip()[-200:]}): "
                           f"check that the file plays, or render it again")
    frames = np.frombuffer(r.stdout[: n * W * H], np.uint8).reshape(n, H, W) / 255.0
    sound = None
    if _probe.av_fields(path)["acodec"]:
        from . import audio
        sound = np.asarray(audio.read(path, sr=SR, channels=1, dur=OPENING_S))[:, 0]
    return judge_opening(frames, sound, titles_at)

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Proposals (0.1.5, #12): niveuler suggests, with a reason, and nothing changes until you accept.

Transitions for each cut, shots that rhyme with one you name, and the film's colour story. Each reads one small
frame from the middle of each shot, as filmed: before the grade, the framing and any layers. Rhymes also read a few
frames at a clip's end or start, to compare which way things move across the cut.
"""
from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from PIL import Image, ImageDraw, ImageOps

from . import _decode, _probe
from .result import Result

if TYPE_CHECKING:
    from .timeline import Shot, Timeline

Array = npt.NDArray[Any]
W, H = 64, 36
GAP_S = 30.0          # one clip taken up this much later: time has passed
HOURS_S = 3600.0      # two files taken this far apart: time has passed
ALIKE = 0.5           # share of colour in common at which two shots may be one place
BREAKS = 15.0         # Lab distance from the film's median colour at which a shot breaks the palette
FW, FH = 128, 72      # the frames movement is read from
SPAN_S = 0.3          # how much of a clip's end or start is read for movement
MOVES_ALIKE = 0.7     # cosine of two directions at which a movement carries across a cut


def _frame(shot: Shot) -> Array:
    """One frame of the shot as H x W x 3, 0 to 1."""
    if shot.still:
        with Image.open(_decode.as_png(shot.source)) as f:
            small = ImageOps.exif_transpose(f).convert("RGB").resize((W, H), Image.Resampling.BOX)
        return np.asarray(np.asarray(small, np.float32) / 255.0, np.float32)
    from .effects import _frame_at
    middle = 0.0 if getattr(shot, "freeze", False) else shot.seconds * getattr(shot, "speed", 1.0) / 2
    return np.asarray(_frame_at(Path(shot.source), shot.start + middle, W, H))


def _lab(rgb: Any) -> Array:
    """CIE Lab (D65) of sRGB values 0 to 1."""
    c = np.asarray(rgb, np.float64)
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = lin @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def _colours(a: Array) -> Array:
    """The share of the frame in each of 64 coarse colours."""
    q = np.minimum((a * 4).astype(int), 3)
    counts = np.bincount((q[..., 0] * 16 + q[..., 1] * 4 + q[..., 2]).ravel(), minlength=64)
    out: Array = counts / counts.sum()
    return out


def _layout(a: Array) -> Array:
    """Where the edges are: edge strength in a 16 x 9 grid, as a unit vector (all zeros for a flat frame)."""
    g = a @ np.array([0.299, 0.587, 0.114])
    e = np.zeros_like(g)
    e[:, :-1] += np.abs(np.diff(g, axis=1))
    e[:-1, :] += np.abs(np.diff(g, axis=0))
    grid = e.reshape(9, H // 9, 16, W // 16).mean(axis=(1, 3)).ravel()
    n = float(np.linalg.norm(grid))
    return np.asarray(grid / n if n > 1e-3 else np.zeros_like(grid))


def _taken(shot: Shot) -> pd.Timestamp | None:
    """When the file was taken, or None."""
    try:
        read = _probe.photo_fields if shot.still else _probe.av_fields
        t = pd.to_datetime(read(Path(shot.source)).get("taken_at"), errors="coerce", format="ISO8601")
    except (OSError, ValueError, TypeError, RuntimeError):
        return None
    return None if t is None or pd.isna(t) else t


def _apart(a: Shot, b: Shot) -> float | None:
    """Seconds between two capture times; None if either is unknown or only one names its time zone."""
    x, y = _taken(a), _taken(b)
    if x is None or y is None or (x.tzinfo is None) != (y.tzinfo is None):
        return None
    return float(abs((y - x).total_seconds()))


def _shift(a: Array, b: Array) -> tuple[float, float]:
    """How far the whole picture moved from `a` to `b` in pixels (x, y), by phase correlation: a pan."""
    f = np.fft.rfft2(b - b.mean()) * np.conj(np.fft.rfft2(a - a.mean()))
    c = np.fft.irfft2(f / np.maximum(np.abs(f), 1e-9), s=a.shape)
    y, x = np.unravel_index(int(np.argmax(c)), c.shape)
    if c[y, x] < 0.15:                                    # no one shift explains the two frames
        return 0.0, 0.0
    h, w = a.shape
    return float(x - w if x > w // 2 else x), float(y - h if y > h // 2 else y)


def _direction(frames: list[Array], cv: Any = None) -> tuple[float, float] | None:
    """The mean direction of movement over grey frames (0 to 1), as a unit vector (x right, y down), or None when
    nothing clearly moves. With OpenCV (`cv`) it is the optical flow weighted by its strength; without, the
    picture's shift, else where the changing part of the picture travels."""
    total = np.zeros(2)
    if cv is not None:
        for a, b in zip(frames, frames[1:]):
            flow = cv.calcOpticalFlowFarneback((a * 255).astype(np.uint8), (b * 255).astype(np.uint8), None,
                                               0.5, 3, 15, 3, 5, 1.2, 0)
            strength = np.linalg.norm(flow, axis=2)
            if float(strength.max()) >= 0.5:
                total += (flow * strength[..., None]).sum(axis=(0, 1)) / strength.sum()
    else:
        for a, b in zip(frames, frames[1:]):
            total += _shift(a, b)
        if np.linalg.norm(total) < 1.0:
            centres = []
            for a, b in zip(frames, frames[1:]):
                d = np.abs(b - a)
                d[d < 0.04] = 0
                if np.count_nonzero(d) >= 12:
                    ys, xs = np.indices(d.shape)
                    centres.append(np.array([(xs * d).sum(), (ys * d).sum()]) / d.sum())
            total = centres[-1] - centres[0] if len(centres) > 1 else np.zeros(2)
    n = float(np.linalg.norm(total))
    return (float(total[0] / n), float(total[1] / n)) if n >= 1.0 else None


def _movement(shot: Shot, *, end: bool) -> tuple[float, float] | None:
    """Which way things move at the end of a shot, or at its start, as filmed; None for a still or a freeze."""
    if shot.still or getattr(shot, "freeze", False):
        return None
    from .effects import _frame_at
    speed = getattr(shot, "speed", 1.0)
    length = shot.seconds * speed
    span = min(SPAN_S, length * 0.9)
    first = shot.start + (max(0.0, length - span - 0.05) if end else 0.0)
    cv: Any = None
    try:
        import cv2
        cv = cv2
    except ImportError:
        pass
    backwards = bool(getattr(shot, "reverse", False))      # played backwards: its end is the source's start
    first = shot.start + (max(0.0, length - span - 0.05) if end != backwards else 0.0)
    grey = np.array([0.299, 0.587, 0.114])
    frames = [np.asarray(_frame_at(Path(shot.source), first + span * k / 3, FW, FH) @ grey) for k in range(4)]
    if backwards:
        frames.reverse()
    return _direction(frames, cv)


class TransitionProposals(Result):
    """A transition for each cut with its reason. `proposals`: dicts of cut (1 is between shots 1 and 2),
    transition ("cut" or "dissolve") and reason. Nothing is applied until `accept_transitions`."""

    kind = "transition_proposals"

    def __init__(self, proposals: list[dict[str, Any]], pairs: list[tuple[str, str]]):
        self.proposals, self.pairs = proposals, pairs

    def _fields(self) -> dict[str, Any]:
        return {"proposals": [dict(p) for p in self.proposals]}

    def __str__(self) -> str:
        rows = [f"  cut {p['cut']}: {p['transition']}, {p['reason']}" for p in self.proposals]
        return "\n".join([f"{len(rows)} cuts, proposed only", *rows])


def propose_transitions(tl: Timeline) -> TransitionProposals:
    """For each cut, a hard cut unless there is a reason for a dissolve: time passes in one clip, or two shots
    that share their colours (perhaps one place) were taken hours apart. A proposal knows colour and capture
    times, not what the pictures mean."""
    out: list[dict[str, Any]] = []
    pairs: list[tuple[str, str]] = []
    seen: dict[str, Array] = {}

    def colours(s: Shot) -> Array:
        if s.id not in seen:
            seen[s.id] = _colours(_frame(s))
        return seen[s.id]

    from . import _layers
    shots = _layers.as_seen(tl)                 # what the viewer sees: a covering layer, not the shot under it (0.1.5)
    for i, (a, b) in enumerate(zip(shots, shots[1:]), 1):
        kind, reason = "cut", "no sign that time passes"
        if a.source == b.source and not a.still:
            gap = b.start - (a.start + a.seconds * getattr(a, "speed", 1.0))
            if gap >= GAP_S:
                kind, reason = "dissolve", f"the same clip, {gap:.0f} s later"
        elif a.source != b.source:
            apart = _apart(a, b)
            if apart is not None and apart >= HOURS_S:
                if float(np.minimum(colours(a), colours(b)).sum()) >= ALIKE:
                    kind, reason = "dissolve", (f"the shots share their colours and were taken {apart / 3600:.0f} h "
                                                f"apart: the same place later, perhaps")
                else:
                    reason = "taken hours apart, but the pictures differ: a cut says so already"
        out.append({"cut": i, "transition": kind, "reason": reason})
        pairs.append((a.id, b.id))
    return TransitionProposals(out, pairs)


def accept_transitions(tl: Timeline, proposals: TransitionProposals, cuts: Iterable[int] | None = None, *,
                       seconds: float = 0.6) -> Timeline:
    """Apply proposed dissolves: all of them, or those at `cuts`. A cut that was not proposed as a dissolve, or
    whose shots have changed since the proposal, is refused. Returns the timeline."""
    offered = {p["cut"]: proposals.pairs[p["cut"] - 1] for p in proposals.proposals if p["transition"] == "dissolve"}
    chosen = sorted(offered) if cuts is None else sorted(set(cuts))
    for c in chosen:
        if c not in offered:
            raise ValueError(f"cut {c} was not proposed as a dissolve; tl.dissolve([{c}]) makes one anyway")
        if c >= len(tl.shots) or (tl.shots[c - 1].id, tl.shots[c].id) != offered[c]:
            raise ValueError(f"the shots at cut {c} have changed since it was proposed: propose again")
    if chosen:
        tl.dissolve(chosen, seconds=seconds)
    return tl


class Rhymes(Result):
    """Shots that rhyme with one shot, best first. `matches`: dicts of shot, colour and edges (0 to 1), motion (0 to
    1, or None when either does not clearly move) and `by`, whichever is strongest."""

    kind = "rhymes"

    def __init__(self, shot: int, matches: list[dict[str, Any]]):
        self.shot, self.matches = shot, matches

    def _fields(self) -> dict[str, Any]:
        return {"shot": self.shot, "matches": [dict(m) for m in self.matches]}

    def __str__(self) -> str:
        rows = [f"  shot {m['shot']}: {m['by']} (colour {m['colour']:.2f}, edges {m['edges']:.2f}"
                + (f", movement {m['motion']:.2f}" if m.get("motion") is not None else "") + ")" for m in self.matches]
        return "\n".join([f"shots that rhyme with shot {self.shot}", *rows])


def rhymes(tl: Timeline, shot: int, n: int = 5) -> Rhymes:
    """Candidates for a match cut with `shot` (1 is the first): other files' shots that share a colour mass, have
    edges in the same places, or start moving the way `shot` is moving as it ends. Colour and edges compare one still
    frame each; movement is the mean direction only, not what moves."""
    if not isinstance(shot, int) or not 1 <= shot <= len(tl.shots):
        raise ValueError(f"there is no shot {shot}: shots are 1 to {len(tl.shots)}")
    from . import _layers
    shots = _layers.as_seen(tl)                 # judged as seen (0.1.5)
    mine = shots[shot - 1]
    a = _frame(mine)
    colours, layout = _colours(a), _layout(a)
    leaving = _movement(mine, end=True)
    found: list[dict[str, Any]] = []
    for i, s in enumerate(shots, 1):
        if s.source == mine.source:
            continue
        b = _frame(s)
        c = float(np.minimum(colours, _colours(b)).sum())
        e = float(layout @ _layout(b))
        entering = _movement(s, end=False) if leaving is not None else None
        move = None
        if leaving is not None and entering is not None:
            move = round(max(0.0, min(1.0, leaving[0] * entering[0] + leaving[1] * entering[1])), 3)
        scores = {"colour": c, "edges": e}
        if move is not None and move >= MOVES_ALIKE:
            scores["movement"] = move
        by = max(scores, key=lambda k: scores[k])
        found.append({"shot": i, "colour": round(c, 3), "edges": round(e, 3), "motion": move, "by": by,
                      "best": scores[by]})
    found.sort(key=lambda m: -float(m["best"]))
    return Rhymes(shot, [{k: v for k, v in m.items() if k != "best"} for m in found[: max(0, n)]])


def kuleshov(tl: Timeline, shot: int, neighbours: Iterable[int], *, first: bool = False) -> dict[int, Timeline]:
    """The same shot beside different neighbours, to compare what each makes of it (the Kuleshov effect): for every
    number in `neighbours`, a copy of the cut in which shot `shot` (1 is the first) comes right after that
    neighbour, or right before it with `first=True`. The cut itself is not changed, and none is chosen. Returns a
    dict of neighbour to copy. Cuts that were snapped to the music are not snapped again."""
    wanted = list(dict.fromkeys(neighbours))
    if not 1 <= len(wanted) <= 6:
        raise ValueError("give 1 to 6 neighbouring shots to try")
    bad = [n for n in (shot, *wanted) if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= len(tl.shots)]
    if bad:
        raise ValueError(f"there is no shot {bad[0]}: shots are 1 to {len(tl.shots)}")
    if shot in wanted:
        raise ValueError(f"shot {shot} cannot be its own neighbour: leave it out of neighbours")
    out = {}
    for n in wanted:
        at = n - (shot < n)                       # where the neighbour sits once the shot is taken out
        to = at if first else at + 1
        version = tl.copy()
        out[n] = version if to == shot else version.move(shot, to)
    return out


class ColourStory(Result):
    """Each shot's average colour, in order. `odd` is the shot furthest from the film's median colour if it is far
    enough to break the palette, else None; `distance` holds every shot's distance from the median (Lab)."""

    kind = "colour_story"

    def __init__(self, colours: list[str], distance: list[float], odd: int | None):
        self.colours, self.distance, self.odd = colours, distance, odd

    def strip(self, width: int = 960, height: int = 96) -> Image.Image:
        """The colours side by side as a picture, the odd shot marked underneath."""
        out = Image.new("RGB", (width, height), "#000000")
        d = ImageDraw.Draw(out)
        edges = np.linspace(0, width, len(self.colours) + 1).round().astype(int)
        for i, colour in enumerate(self.colours):
            x0, x1 = int(edges[i]), max(int(edges[i]), int(edges[i + 1]) - 1)
            d.rectangle((x0, 0, x1, height - 13), fill=colour)
            if i + 1 == self.odd:
                d.rectangle((x0, height - 8, x1, height - 1), fill="#ffffff")
        return out

    def _fields(self) -> dict[str, Any]:
        return {"colours": list(self.colours), "distance": list(self.distance), "odd": self.odd}

    def __str__(self) -> str:
        said = (f"shot {self.odd} breaks the palette ({self.distance[self.odd - 1]:.0f} from the median)" if self.odd
                else "no shot breaks the palette")
        return f"{len(self.colours)} shots: {' '.join(self.colours)}\n  {said}"


def colour_story(tl: Timeline) -> ColourStory:
    """The average colour of each shot, and the one that breaks the palette, if one does. A break may be the point:
    nothing is changed."""
    if not tl.shots:
        raise ValueError("the cut has no shots")
    from . import _layers
    means = np.array([_frame(s).reshape(-1, 3).mean(axis=0) for s in _layers.as_seen(tl)])   # as seen (0.1.5)
    lab = _lab(means)
    distance = np.linalg.norm(lab - np.median(lab, axis=0), axis=1)
    worst = int(np.argmax(distance))
    odd = worst + 1 if len(tl.shots) > 2 and distance[worst] >= BREAKS else None
    hexes = ["#" + "".join(f"{int(round(float(v) * 255)):02x}" for v in m) for m in means]
    return ColourStory(hexes, [round(float(d), 1) for d in distance], odd)

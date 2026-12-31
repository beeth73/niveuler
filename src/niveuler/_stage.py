# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""A stage: a flat illustrated scene built in Python and rendered by Blender (0.1.5, experimental).

    >>> st = nl.scene.stage(seconds=1.7, background="#16222E")
    >>> moon = st.disc(-11, 19, 2.4, "#F3E7C8", z=-58)
    >>> st.glow(-11, 19, 9, "#F3E7C8", z=-58.5, alpha=0.22)
    >>> door = st.group(at=(0, -20, -12))
    >>> st.rect(-2, 0, 2, 6, "#1C3A2E", parent=door)
    >>> st.text("LONDON", 0, -1.2, -17.5, size=4.6, color="#EADBB8")
    >>> st.camera([(0, (0, 0, 30)), (40, (0, -18, 4))])
    >>> st.shake([24])                               # a short kick on an impact
    >>> print(st)                                    # what will be rendered, before it is
    >>> clip = st.render()                           # Blender, headless, cached by recipe

Every shape is a flat plane in the XY plane and its depth is Z, so the perspective camera gives parallax: the look of
illustrated story films, where the camera travels through layered paper. Every shape can fade (`fade`) and move
(`key`); keys ease in and out unless `ease="linear"`. `look="lit"` renders with Cycles (`"lit-fast"`: the same on Eevee's ray tracing, far quicker, a little less
clean): part of each colour glows by
itself and the rest is lit by the stage's lamps and a raking key light, so layers cast soft shadows on the ones behind,
a lit paper diorama. `look="flat"` (the default) is pure flat colour in Eevee, fast.

The recipe is plain data (`st.recipe`), checked in Python, so a stage can be built and tested without Blender.
"""
from __future__ import annotations

import math
import re
from collections.abc import Sequence
from typing import Any

LOOKS = {"flat": "flat colour, Eevee (fast)",
         "lit": "ray-traced paper diorama, Cycles: lamps and a raking key light cast soft shadows (slow)",
         "lit-fast": "the same diorama on Eevee's ray tracing: lamps light and shadow (fast, a little less clean)"}
EASES = ("bezier", "linear", "constant")
PATHS = ("location", "rotation", "scale")
MAX_POINTS = 4096
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class StageError(ValueError):
    pass


def _color(name: str, value: str) -> str:
    if not isinstance(value, str) or not _HEX.match(value):
        raise StageError(f"{name} must be a colour like '#16222E', not {value!r}")
    return value.upper()


def _num(name: str, v: Any) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise StageError(f"{name} must be a finite number, not {v!r}")
    return float(v)


def _vec(name: str, v: Any, n: int = 3) -> list[float]:
    if not isinstance(v, (list, tuple)) or len(v) != n:
        raise StageError(f"{name} must be {n} numbers, not {v!r}")
    return [_num(name, x) for x in v]


def _pos(name: str, v: Any, zero: bool = False) -> float:
    x = _num(name, v)
    if x < 0 or (x == 0 and not zero):
        raise StageError(f"{name} must be {'zero or more' if zero else 'above zero'}, not {x:g}")
    return x


def _alpha(v: Any) -> float:
    a = _num("alpha", v)
    if not 0 <= a <= 1:
        raise StageError(f"alpha must be between 0 and 1, not {a:g}")
    return a


def _grain(v: Any) -> float:
    g = _num("grain", v)
    if not 0 <= g <= 30:
        raise StageError(f"grain is film grain strength from 0 (none) to 30, not {g:g}")
    return g


def _samples(v: Any, look: str) -> int:
    if v is None:
        return {"lit": 48, "lit-fast": 32}.get(look, 16)
    if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 4096:
        raise StageError(f"samples must be a whole number from 1 to 4096, not {v!r}")
    return v


class Node:
    """A handle on something on the stage: move it with `key`, fade it with `fade`."""

    def __init__(self, stage: Stage, nid: int, kind: str):
        self.stage, self.id, self.kind = stage, nid, kind

    def key(self, path: str, keys: Sequence[tuple[int, Sequence[float]]]) -> Node:
        """Keyframes on `path` ("location", "rotation" in degrees about X, Y, Z, or "scale"): [(frame, (x, y, z))]."""
        if path not in PATHS:
            raise StageError(f"path must be one of {', '.join(PATHS)}, not {path!r}")
        self.stage._add({"op": "key", "id": self.id, "path": path, "keys": self.stage._keys(keys, 3)})
        return self

    def fade(self, keys: Sequence[tuple[int, float]]) -> Node:
        """Keyframes on opacity, 0 to 1: [(frame, alpha)]. Groups fade nothing; fade their shapes."""
        if self.kind in ("group", "lamp", "camera"):
            raise StageError(f"a {self.kind} has no opacity: fade the shapes in it")
        if not keys:
            raise StageError("give at least one keyframe")
        ks = []
        for k in keys:
            if not isinstance(k, (list, tuple)) or len(k) != 2:
                raise StageError(f"a keyframe is (frame, alpha), not {k!r}")
            f, a = self.stage._frame(k[0]), _num("alpha", k[1])
            if not 0 <= a <= 1:
                raise StageError(f"alpha must be between 0 and 1, not {a}")
            ks.append([f, a])
        self.stage._add({"op": "fade", "id": self.id, "keys": ks})
        return self

    def place(self, location: Sequence[float] | None = None, rotation: Sequence[float] | None = None,
              scale: Sequence[float] | None = None) -> Node:
        """Where it rests when not keyed: location, rotation in degrees about X, Y, Z, and scale."""
        op: dict[str, Any] = {"op": "place", "id": self.id}
        for name, v in (("location", location), ("rotation", rotation), ("scale", scale)):
            if v is not None:
                op[name] = _vec(name, v)
        if len(op) == 2:
            raise StageError("place needs location, rotation or scale")
        self.stage._add(op)
        return self

    def recolour(self, color: str) -> Node:
        """Change a shape's colour (before rendering): a figure turned silhouette, say."""
        if self.kind not in ("poly", "ring", "glow", "text", "haze"):
            raise StageError(f"a {self.kind} has no colour")
        self.stage._op(self.id)["color"] = _color("color", color)
        return self

    def attach(self, parent: Node) -> Node:
        """Hang it from a group after it was made."""
        pid = self.stage._parent(parent)
        if pid == self.id:
            raise StageError("a group cannot hang from itself")
        self.stage._op(self.id)["parent"] = pid
        return self

    def __repr__(self) -> str:
        return f"<stage {self.kind} {self.id}>"


class Stage:
    """A flat illustrated scene as a recipe. Build it with shapes, type, lamps and keys; `scene()` or `render()`."""

    def __init__(self, *, seconds: float, size: tuple[int, int] = (1920, 1080), fps: float = 24.0,
                 background: str = "#16222E", look: str = "flat", ease: str = "bezier", motion_blur: float = 0.5,
                 samples: int | None = None, font: str | None = None, grain: float = 0.0, vignette: bool = False):
        seconds, fps = _num("seconds", seconds), _num("fps", fps)
        if not 0 < seconds <= 600:
            raise StageError("seconds must be above 0 and at most 600")
        if not 1 <= fps <= 120:
            raise StageError("fps must be between 1 and 120")
        if look not in LOOKS:
            raise StageError(f"look must be one of {', '.join(LOOKS)}, not {look!r}")
        if ease not in EASES:
            raise StageError(f"ease must be one of {', '.join(EASES)}, not {ease!r}")
        ok = isinstance(size, (list, tuple)) and len(size) == 2 and all(
            isinstance(v, int) and not isinstance(v, bool) for v in size)
        w, h = (size[0], size[1]) if ok else (0, 0)
        if not (16 <= w <= 8192 and 16 <= h <= 8192) or w % 2 or h % 2:
            raise StageError(f"size must be two even numbers from 16 to 8192, not {size!r}")
        mb = _num("motion_blur", motion_blur)
        if not 0 <= mb <= 1:
            raise StageError("motion_blur is the shutter, from 0 (off) to 1")
        frames = max(1, round(seconds * fps))
        self.recipe: dict[str, Any] = {
            "kind": "stage", "w": w, "h": h, "fps": fps, "frames": frames, "background": _color("background", background),
            "look": look, "ease": ease, "motion_blur": mb,
            "samples": _samples(samples, look), "font": font, "grain": _grain(grain), "vignette": bool(vignette),
            "ops": []}
        self._next = 0
        self._camera = False

    # --- internals ---
    def _add(self, op: dict) -> None:
        self.recipe["ops"].append(op)

    def _op(self, nid: int) -> dict:
        return next(o for o in self.recipe["ops"] if o.get("id") == nid and o["op"] not in ("key", "fade", "place"))

    def _new(self, kind: str, op: dict) -> Node:
        self._next += 1
        op = {"op": kind, "id": self._next, **op}
        self._add(op)
        return Node(self, self._next, kind)

    def _frame(self, f: Any) -> int:
        if isinstance(f, bool) or not isinstance(f, int):
            raise StageError(f"frames are whole numbers, not {f!r}")
        if not -self.recipe["frames"] <= f <= 2 * self.recipe["frames"]:
            raise StageError(f"frame {f} is far outside the stage's {self.recipe['frames']} frames")
        return f

    def _keys(self, keys, n) -> list:
        if not keys:
            raise StageError("give at least one keyframe")
        out = []
        for k in keys:
            if not isinstance(k, (list, tuple)) or len(k) != 2:
                raise StageError(f"a keyframe is (frame, value), not {k!r}")
            out.append([self._frame(k[0]), _vec("key value", k[1], n)])
        return out

    def _parent(self, parent) -> int | None:
        if parent is None:
            return None
        if not isinstance(parent, Node) or parent.kind == "lamp" or parent.stage is not self:
            raise StageError("parent must be a group, shape or the camera of this stage (st.group(...), st.poly(...))")
        return parent.id

    def _shape(self, kind: str, pts, color, z, alpha, parent) -> Node:
        pts = [_vec("point", p, 2) for p in pts]
        if not 3 <= len(pts) <= MAX_POINTS:
            raise StageError(f"a shape needs 3 to {MAX_POINTS} points, not {len(pts)}")
        a = _num("alpha", alpha)
        if not 0 <= a <= 1:
            raise StageError("alpha must be between 0 and 1")
        return self._new(kind, {"pts": pts, "color": _color("color", color), "z": _num("z", z), "alpha": a,
                                "parent": self._parent(parent)})

    # --- building ---
    def group(self, at: Sequence[float] = (0, 0, 0), parent: Node | None = None) -> Node:
        """An empty that shapes hang from: key the group, and everything in it moves together."""
        return self._new("group", {"at": _vec("at", at), "parent": self._parent(parent)})

    def poly(self, pts, color: str, z: float = 0.0, alpha: float = 1.0, parent: Node | None = None) -> Node:
        """A filled flat shape through `pts` [(x, y), ...]."""
        return self._shape("poly", pts, color, z, alpha, parent)

    def rect(self, x0, y0, x1, y1, color: str, z: float = 0.0, alpha: float = 1.0, parent: Node | None = None) -> Node:
        return self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], color, z, alpha, parent)

    def disc(self, x, y, r, color: str, z: float = 0.0, alpha: float = 1.0, parent: Node | None = None,
             ry: float | None = None, points: int = 48) -> Node:
        x, y = _num("x", x), _num("y", y)
        r, ry = _pos("r", r), _pos("ry", ry if ry is not None else r)
        if isinstance(points, bool) or not isinstance(points, int) or points < 3:
            raise StageError("points must be a whole number, 3 or more")
        pts = [(x + r * math.cos(2 * math.pi * i / points), y + ry * math.sin(2 * math.pi * i / points))
               for i in range(points)]
        return self.poly(pts, color, z, alpha, parent)

    def ring(self, x, y, r_in, r_out, color: str, z: float = 0.0, alpha: float = 1.0,
             parent: Node | None = None) -> Node:
        """An annulus (a shape with a hole), as a ring of quads."""
        r_in, r_out = _num("r_in", r_in), _num("r_out", r_out)
        if not 0 <= r_in < r_out:
            raise StageError("ring needs 0 <= r_in < r_out")
        return self._new("ring", {"c": [_num("x", x), _num("y", y)], "r": [r_in, r_out],
                                  "color": _color("color", color), "z": _num("z", z), "alpha": _alpha(alpha),
                                  "parent": self._parent(parent)})

    def glow(self, x, y, r, color: str, z: float = 0.0, alpha: float = 0.5, parent: Node | None = None) -> Node:
        """A soft disc of light whose opacity falls off from the centre (always glows, in either look)."""
        return self._new("glow", {"c": [_num("x", x), _num("y", y)], "r": _pos("r", r), "color": _color("color", color),
                                  "z": _num("z", z), "alpha": _alpha(alpha), "parent": self._parent(parent)})

    def haze(self, x0, y0, x1, y1, color: str, z: float = 0.0, alpha: float = 0.4, parent: Node | None = None) -> Node:
        """A rectangle of mist or fog: `alpha` at the bottom edge, clear at the top."""
        return self._new("haze", {"box": [_num("x0", x0), _num("y0", y0), _num("x1", x1), _num("y1", y1)],
                                  "color": _color("color", color), "z": _num("z", z), "alpha": _alpha(alpha),
                                  "parent": self._parent(parent)})

    def text(self, words: str, x, y, z, *, size: float, color: str, alpha: float = 1.0, spacing: float = 1.0,
             align: str = "center", font: str | None = None, parent: Node | None = None) -> Node:
        """Flat type in the world (letters set one by one, as Blender sets them: Latin, Greek and Cyrillic)."""
        if not isinstance(words, str) or not words.strip():
            raise StageError("text needs words")
        if align not in ("left", "center", "right"):
            raise StageError("align is left, center or right")
        return self._new("text", {"words": words, "at": _vec("at", (x, y, z)), "size": _pos("size", size),
                                  "color": _color("color", color), "alpha": _alpha(alpha),
                                  "spacing": _num("spacing", spacing), "align": align,
                                  "font": font or self.recipe["font"], "parent": self._parent(parent)})

    def lamp(self, x, y, z, color: str = "#FFE6B0", watts: float = 300.0, radius: float = 0.5,
             parent: Node | None = None) -> Node:
        """A real light where a drawn lamp glows. It lights and shadows in the lit looks; in "flat" it does nothing."""
        return self._new("lamp", {"at": _vec("at", (x, y, z)), "color": _color("color", color),
                                  "watts": _pos("watts", watts), "radius": _pos("radius", radius, zero=True),
                                  "parent": self._parent(parent)})

    def camera(self, keys: Sequence[tuple[int, Sequence[float]]], lens: float = 35.0) -> Node:
        """The camera's path: [(frame, (x, y, z))], looking straight down -Z at the stage. One camera per stage."""
        if self._camera:
            raise StageError("a stage has one camera; give all its keys in one call")
        self._camera = True
        return self._new("camera", {"lens": _num("lens", lens), "keys": self._keys(keys, 3)})

    def shake(self, frames: Sequence[int], amount: float = 0.35, length: int = 4) -> None:
        """A short decaying kick on the camera at each impact frame, on top of its path."""
        if not self._camera:
            raise StageError("add the camera before its shakes")
        if isinstance(length, bool) or not isinstance(length, int) or not 1 <= length <= 48:
            raise StageError("length is the kick's frames, a whole number from 1 to 48")
        if not frames:
            raise StageError("give the frames to shake on")
        self._add({"op": "shake", "frames": [self._frame(f) for f in frames], "amount": _pos("amount", amount, zero=True),
                   "length": length})

    def frame_size(self, distance: float, lens: float = 35.0) -> tuple[float, float]:
        """How wide and tall the frame is at `distance` from the camera, for laying type out inside it."""
        w = 36.0 * _num("distance", distance) / _num("lens", lens)
        return w, w * self.recipe["h"] / self.recipe["w"]

    # --- out ---
    def scene(self):
        """The Scene (a recipe that renders and caches like nl.scene.title)."""
        if not self._camera:
            raise StageError("a stage needs a camera: st.camera([(0, (0, 0, 30))])")
        from .scene import Scene
        return Scene(self.recipe)

    def render(self, *, timeout: float | None = None):
        """Render with Blender into a ProRes clip in niveuler's cache and return its path (cached by recipe)."""
        return self.scene().render(timeout=timeout)

    def describe(self) -> list[str]:
        return describe(self.recipe)

    def __str__(self) -> str:
        return "\n".join(self.describe())


def describe(r: dict) -> list[str]:
    """What a stage recipe will render, in a few lines."""
    count: dict[str, int] = {}
    for op in r["ops"]:
        count[op["op"]] = count.get(op["op"], 0) + 1
    parts = ", ".join(f"{v} {k}" for k, v in sorted(count.items()))
    return [f"stage: {parts or 'empty'}",
            f"look: {r['look']} ({LOOKS[r['look']]}), background {r['background']}, motion blur {r['motion_blur']:g}"
            + (f", grain {r['grain']:g}" if r.get("grain") else "") + (", vignette" if r.get("vignette") else ""),
            f"film: opaque, {r['w']}x{r['h']} at {r['fps']:g} fps, {r['frames']} frames"]


def stage(**kw) -> Stage:
    """Start a stage. See the module notes."""
    return Stage(**kw)

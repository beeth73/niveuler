# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Scenes in 3D, rendered with Blender (0.1.4): a recipe you can read before anything is rendered.

    >>> s = nl.scene.title("Indo-Gothic Bombay", stone="sandstone", light="sweep", seconds=7)
    >>> print(s)                       # the camera, the light, the objects, the Blender it needs, the cache key
    >>> clip = s.render()              # Blender, headless; a transparent ProRes 4444 clip, cached by recipe
    >>> tl.layer(clip, at=1.0)         # over the cut, with its own alpha

`title` is the first recipe: the words as solid letters with depth and a bevel, in a stone or a metal, lit by a
low sun that can sweep across them so the light rakes over the bevels as it does across a carved facade, and a
camera that eases in. The film is transparent, so the title goes over any picture.

Blender sets letters one by one and does not shape scripts that join or reorder them (Devanagari, Arabic, Thai
and others), so those are refused here with the way to set them: `tl.title`, which shapes every script.

A recipe is checked in Python, without Blender, so it can be tested anywhere; only `render()` needs Blender
(4.2 or later: NIVEULER_BLENDER names it if it is not found). One scene renders at a time, as Blender takes the
whole machine, and the same recipe on the same Blender is rendered once, then read from the cache.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from . import _color, _ff, cache, fonts, integrations
from .result import Result

SCRIPT = Path(__file__).with_name("_blender_scene.py")
SCRIPTS = {"title": SCRIPT, "drawing": Path(__file__).with_name("_blender_drawing.py")}
STYLES = {
    "lines": "the picture's outlines in ink, the strongest first, each drawn from one end to the other",
    "one line": "one continuous line that never lifts from the paper, through the picture's strongest outlines",
    "silhouette": "the skyline drawn left to right, the city below it filled with ink, then turned real",
}
MIN_BLENDER = (4, 2)

# what each looks like in light: colour (linear RGB), roughness, metal, and how much grain the surface has
MATERIALS = {
    "sandstone": {"color": (0.62, 0.45, 0.25), "roughness": 0.85, "metallic": 0.0, "grain": 0.25,
                  "about": "buff stone, as on many of Bombay's Gothic buildings"},
    "basalt": {"color": (0.06, 0.065, 0.075), "roughness": 0.7, "metallic": 0.0, "grain": 0.2,
               "about": "dark blue-grey Deccan basalt"},
    "marble": {"color": (0.82, 0.8, 0.76), "roughness": 0.3, "metallic": 0.0, "grain": 0.05,
               "about": "white marble, polished"},
    "gilt": {"color": (1.0, 0.71, 0.29), "roughness": 0.28, "metallic": 1.0, "grain": 0.0,
             "about": "gold leaf, as on a clock face or a dome's finial"},
}
# the sun's (azimuth, elevation) in degrees at the start and the end; azimuth -90 is the camera's left
LIGHTS = {
    "sweep": {"from": (-84.0, 8.0), "to": (-40.0, 26.0), "about": "a low sun from the left, rising and coming round, "
              "so the light rakes across the faces of the letters and then fills them"},
    "morning": {"from": (-60.0, 18.0), "to": (-60.0, 18.0), "about": "a still, low sun from the left"},
    "noon": {"from": (-15.0, 60.0), "to": (-15.0, 60.0), "about": "a high sun, short shadows"},
}
SKY = (0.10, 0.11, 0.14)          # the dim sky that fills the shadows


class SceneError(RuntimeError):
    """Blender failed or is missing; the message carries the end of Blender's log."""


def _shaped_scripts(words: str) -> list[str]:
    """The scripts in `words` that need shaping (joining or reordering letters), which Blender does not do."""
    import unicodedata
    simple = {"LATIN", "GREEK", "CYRILLIC", "DIGIT", "CJK"}       # set letter by letter, nothing to join or reorder
    return sorted({s.title() for s in fonts.scripts(unicodedata.normalize("NFC", words)) if s not in simple})


class Scene(Result):
    """A 3D scene as a recipe: what will be rendered, before it is. `render()` renders it (cached)."""

    kind = "scene"

    def __init__(self, recipe: dict):
        self.recipe = recipe

    @property
    def seconds(self) -> float:
        return self.recipe["frames"] / self.recipe["fps"]

    def key(self, blender_version: str | None = None) -> str:
        """The cache key: the recipe (its font and photograph by their bytes, not where they are kept), the Blender
        script, how the frames are encoded, and the Blender that renders it (the one found, unless named)."""
        if blender_version is None:
            found = integrations.blender_path()
            blender_version = (integrations.blender_version(found) if found else None) or "unknown"
        h = hashlib.sha256()
        h.update(json.dumps({k: v for k, v in self.recipe.items() if k not in ("font", "photo")},
                            sort_keys=True).encode())
        h.update(self._script.read_bytes())
        h.update(json.dumps(self._encode()).encode())
        h.update(blender_version.encode())
        return h.hexdigest()[:32]

    def _encode(self) -> list[str]:
        """FFmpeg's settings for the clip: ProRes 4444 with alpha for a layer, ProRes 422 HQ for a whole shot."""
        opaque = self.recipe.get("kind") == "drawing"
        # Blender's frames are display-referred sRGB pictures, which niveuler shows as Rec.709, as it does a photo:
        # tagged with the sRGB curve, the film would convert their tones and lift them (Gene, Indo-Gothic round 1)
        return ["-vf", "scale=out_color_matrix=bt709:out_range=tv," + _color.TAG_FRAMES, "-c:v", "prores_ks",
                "-profile:v", "3" if opaque else "4444", "-pix_fmt", "yuv422p10le" if opaque else "yuva444p10le",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]

    @property
    def _script(self) -> Path:
        return SCRIPTS[self.recipe.get("kind", "title")]

    def _describe(self) -> list[str]:
        if self.recipe.get("kind") == "drawing":
            r = self.recipe
            n = sum(len(g["lines"]) for g in r["groups"])
            what = f"{n} stroke(s)" if r["style"] != "silhouette" else f"a skyline of {len(r['skyline'])} points"
            return [f"drawing of {r['photo_name']}: {r['style']} ({STYLES[r['style']]}), {what}; "
                    f"{'filling the frame' if r['fit'] == 'cover' else 'the whole picture on the sheet'}",
                    f"ink {r['ink_hex']} on paper {r['paper_hex']}, lines {r['line']:g} px; drawn over "
                    f"{r['draw']:g} s, the photograph through it over the next {r['reveal']:g} s, then held",
                    f"camera: straight down, easing in by {r['push']:.0%} over the clip",
                    f"film: opaque, {r['w']}x{r['h']} at {r['fps']:g} fps, {r['frames']} frames, "
                    f"Eevee with {r['samples']} samples"]
        r, m, li, c = self.recipe, self.recipe["material"], self.recipe["light"], self.recipe["camera"]
        return [f"title {r['words']!r} in {Path(r['font']).stem}, {r['stone']} ({m['about']}), "
                f"{r['depth']:g} deep with a {r['bevel']:g} bevel, {r['width']:.0%} of the frame wide at "
                f"{r['y']:.0%} down",
                f"light: {r['light_name']} ({li['about']}), sun from azimuth {li['from'][0]:g} to {li['to'][0]:g}, "
                f"elevation {li['from'][1]:g} to {li['to'][1]:g} degrees",
                f"camera: 50 mm, easing in from {c['from']:.2f} to {c['to']:.2f} of its distance, "
                f"{c['round']:.0%} round the words and {c['low']:.0%} below them",
                f"film: transparent, {r['w']}x{r['h']} at {r['fps']:g} fps, {r['frames']} frames, "
                f"Eevee with {r['samples']} samples"]

    def _fields(self) -> dict:
        return {"recipe": self.recipe, "seconds": self.seconds, "describe": self._describe(),
                "blender_needed": ".".join(map(str, MIN_BLENDER)) + " or later", "key": self.key()}

    def __str__(self) -> str:
        found = integrations.blender_path()
        version = integrations.blender_version(found) if found else None
        need = f"Blender {'.'.join(map(str, MIN_BLENDER))} or later"
        has = f"Blender {version} found" if version else "Blender not found (NIVEULER_BLENDER names it)"
        return "\n".join([f"scene ({self.seconds:.2f} s), not rendered:", *("  " + d for d in self._describe()),
                          f"  needs {need}: {has}", f"  cache key {self.key(version or 'unknown')}"])

    def render(self, *, timeout: float | None = None) -> Path:
        """Render with Blender, headless, into a transparent ProRes 4444 clip in niveuler's cache, and return
        its path. The same recipe on the same Blender is rendered once; one scene renders at a time."""
        blender = integrations.blender_path()
        if not blender:
            raise SceneError("Blender was not found. Install it from blender.org or set NIVEULER_BLENDER to its "
                             "executable.")
        version = integrations.blender_version(blender) or "unknown"
        nums = tuple(int(p) for p in version.split(".")[:2] if p.isdigit())
        if len(nums) == 2 and nums < MIN_BLENDER:
            raise SceneError(f"Blender {version} is too old for scenes: {'.'.join(map(str, MIN_BLENDER))} or later")
        root = cache.root() / "scenes"
        root.mkdir(parents=True, exist_ok=True)
        key = self.key(version)
        final = root / f"{key}.mov"
        if final.exists():
            return final
        with _one_at_a_time(root / ".lock"):
            if final.exists():                       # rendered while this one waited
                return final
            work = Path(tempfile.mkdtemp(prefix=f"{key}.", suffix=".part", dir=root))
            try:
                rfile = work / "recipe.json"
                rfile.write_text(json.dumps({**self.recipe, "out": str(work)}), encoding="utf-8")
                n, w, h = self.recipe["frames"], self.recipe["w"], self.recipe["h"]
                limit = timeout or max(180.0, n * 3.0 * (w * h) / (1920 * 1080) * max(1, self.recipe["samples"] / 16))
                t0 = time.time()
                try:
                    r = subprocess.run([blender, "-b", "--factory-startup", "-noaudio", "-P", str(self._script), "--",
                                        str(rfile)], capture_output=True, text=True, timeout=limit,
                                       encoding="utf-8", errors="replace")
                except subprocess.TimeoutExpired as e:
                    raise SceneError(f"Blender took longer than {limit:.0f} s and was stopped") from e
                if r.returncode != 0 or not (work / "done.json").exists():
                    tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-12:])
                    raise SceneError(f"Blender could not render the scene (exit {r.returncode}):\n{tail}")
                got = len(list(work.glob("f_*.png")))
                if got != n:
                    raise SceneError(f"Blender wrote {got} frames, expected {n}")
                clip = work / "scene.mov"
                enc = _ff.run(["ffmpeg", "-v", "error", "-y", "-framerate", f"{self.recipe['fps']:g}",
                               "-pattern_type", "sequence", "-i",             # a real frame sequence
                               str(work / "f_%04d.png"), *self._encode(), str(clip)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
                if enc.returncode != 0 or not clip.exists():
                    tail = "\n".join((enc.stderr or "").strip().splitlines()[-6:])
                    raise SceneError(f"Blender rendered the frames but FFmpeg could not encode them "
                                     f"(exit {enc.returncode}):\n{tail}")
                self.seconds_taken = time.time() - t0
                clip.replace(final)
            finally:
                shutil.rmtree(work, ignore_errors=True)
        return final


class _one_at_a_time:
    """A lock file held while Blender renders, so two scenes never render at once (Blender takes the machine)."""

    def __init__(self, path: Path):
        self.path = path

    def __enter__(self):
        self.f = open(self.path, "w", encoding="utf-8")
        try:
            import fcntl
            fcntl.flock(self.f, fcntl.LOCK_EX)
        except ImportError:          # Windows: no flock; renders there run one per process as before
            pass
        return self

    def __exit__(self, *exc):
        self.f.close()


def title(words: str, *, seconds: float = 6.0, size: tuple[int, int] = (1920, 1080), fps: float = 25.0,
          font=None, bold: bool = True, stone: str = "sandstone", light: str = "sweep", width: float = 0.7,
          y: float = 0.5, depth: float = 0.2, bevel: float = 0.02, push: float = 0.06, around: float = 0.03, low: float = 0.06,
          samples: int = 16) -> Scene:
    """Words as solid letters in 3D: `stone` is one of MATERIALS, `light` one of LIGHTS. `width` is the share of
    the frame the words span, `y` where their middle sits (0 top, 1 bottom), `depth` and `bevel` in letter
    heights, `push` how far the camera eases in (a share of its distance), `around` how far it moves round, `low` how far below the words it stands, looking up (a share of its
    distance), as one looks up at a building."""
    if not isinstance(words, str) or not words.strip():
        raise ValueError("a 3D title needs words")
    shaped = _shaped_scripts(words)
    if shaped:
        raise ValueError(f"Blender sets letters one by one and cannot shape {', '.join(shaped)}: set those words "
                         f"with tl.title(...), which shapes every script, and keep the 3D title for the rest")
    if stone not in MATERIALS:
        raise ValueError(f"stone is one of {', '.join(MATERIALS)}, not {stone!r}")
    if light not in LIGHTS:
        raise ValueError(f"light is one of {', '.join(LIGHTS)}, not {light!r}")
    w, h = (int(v) for v in size)
    if w % 2 or h % 2 or not (16 <= w <= 8192 and 16 <= h <= 8192):
        raise ValueError("size must be even, from 16 to 8192 pixels a side")
    for name, v, lo, hi in (("seconds", seconds, 0.04, 120.0), ("fps", fps, 1.0, 120.0), ("width", width, 0.05, 1.0),
                            ("y", y, 0.0, 1.0), ("depth", depth, 0.0, 2.0), ("bevel", bevel, 0.0, 0.2),
                            ("push", push, 0.0, 0.5), ("around", around, 0.0, 0.5), ("low", low, -0.5, 0.5), ("samples", samples, 1, 256)):
        if not isinstance(v, (int, float)) or not lo <= v <= hi:
            raise ValueError(f"{name} must be a number from {lo:g} to {hi:g}, not {v!r}")
    face = fonts._face_from(font, bold) if font is not None else fonts.cover(words, bold=bold)
    if face is None:
        raise ValueError(f"no installed font has every letter of {words!r}: pass font=")
    missing = sorted({ch for ch in words if not ch.isspace() and ord(ch) not in face.chars})
    if missing:
        raise ValueError(f"{face.family} has no {''.join(missing)!r}: choose a font that has every letter")
    font_bytes = hashlib.sha256(Path(face.path).read_bytes()).hexdigest()[:16]
    m, li = MATERIALS[stone], LIGHTS[light]
    recipe = {"kind": "title", "words": words, "font": face.path, "font_sha": font_bytes, "stone": stone,
              "material": {k: (list(v) if isinstance(v, tuple) else v) for k, v in m.items()},
              "light_name": light, "light": {"from": list(li["from"]), "to": list(li["to"]), "strength": 4.0,
                                             "about": li["about"]},
              "camera": {"from": 1.0 + push / 2, "to": 1.0 - push / 2, "round": around, "low": low},
              "sky": list(SKY), "w": w, "h": h, "fps": fps, "frames": max(1, round(seconds * fps)),
              "width": width, "max_height": 0.8, "y": y, "depth": depth, "bevel": bevel, "samples": int(samples)}
    return Scene(recipe)


def _atomic_png(im, path: Path) -> None:
    """Saved under a passing name and renamed into place, so an interrupted save never leaves a broken file."""
    part = path.with_name(f"{path.stem}.{os.getpid()}.part.png")
    im.save(part)
    part.replace(path)


def _hex(name: str, value: str) -> tuple[float, float, float]:
    """A '#rrggbb' colour as linear RGB, as Blender's colour inputs take it."""
    if not (isinstance(value, str) and len(value) == 7 and value[0] == "#"):
        raise ValueError(f"{name} is a colour as '#rrggbb', not {value!r}")
    try:
        c = [int(value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    except ValueError:
        raise ValueError(f"{name} is a colour as '#rrggbb', not {value!r}") from None
    return tuple(round(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4, 6) for v in c)  # type: ignore


def drawing(photo, *, style: str = "lines", seconds: float = 12.0, draw: float = 5.0, reveal: float = 2.5,
            size: tuple[int, int] = (1920, 1080), fps: float = 25.0, ink: str = "#2a2118", paper: str = "#eee5d3",
            line: float = 3.6, detail: float = 0.45, push: float = 0.04, fit: str = "auto", samples: int = 8) -> Scene:
    """A photograph drawn in ink on paper, then becoming the photograph, as a whole shot (0.1.4).

    The picture is fitted to the frame, its mount trimmed: `fit="cover"` fills the frame, `"contain"` sets the
    whole picture on the sheet with paper round it, as a drawing sits on a page, and `"auto"` (the default)
    covers unless that would cut away more than a fifth of the picture (a portrait photograph in a wide frame).
    Then it is traced here, with no model:
    `style` is one of STYLES. "lines" draws its outlines, the longest first, each from one end to the other;
    "one line" draws one line that never lifts, joining the outlines nearest to each other; "silhouette" draws
    the skyline, fills the city below it with ink, turns the buildings real and then the sky. The drawing takes
    `draw` seconds, the photograph comes through over `reveal`, and the rest of `seconds` holds it, so a cut
    can end the shot anywhere after. `detail` from 0 to 1 is how much of the picture is traced; `line` the pen's
    width in pixels; `push` how far the camera eases in over the clip. The traced lines become the very part of
    the picture they traced, so the drawing and the photograph always line up.

        clip = nl.scene.drawing("vt.jpg", style="one line").render()
        tl.add(clip, seconds=10, sound=False)
    """
    from PIL import Image

    from . import _render, _trace
    if fit not in ("auto", "cover", "contain"):
        raise ValueError(f"fit is 'auto', 'cover' or 'contain', not {fit!r}")
    if style not in STYLES:
        raise ValueError(f"style is one of {', '.join(map(repr, STYLES))}, not {style!r}")
    w, h = (int(v) for v in size)
    if w % 2 or h % 2 or not (16 <= w <= 8192 and 16 <= h <= 8192):
        raise ValueError("size must be even, from 16 to 8192 pixels a side")
    for name, v, lo, hi in (("seconds", seconds, 0.5, 120.0), ("draw", draw, 0.2, 60.0), ("reveal", reveal, 0.0, 30.0),
                            ("fps", fps, 1.0, 120.0), ("line", line, 0.3, 40.0), ("detail", detail, 0.0, 1.0),
                            ("push", push, 0.0, 0.5), ("samples", samples, 1, 256)):
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not lo <= v <= hi:
            raise ValueError(f"{name} must be a number from {lo:g} to {hi:g}, not {v!r}")
    lasts = draw + reveal * (1.8 if style == "silhouette" else 1.3)
    if lasts > seconds:
        raise ValueError(f"the drawing and the photograph coming through need {lasts:.1f} s, more than the "
                         f"{seconds:g} s asked: give more seconds, or a shorter draw or reveal")
    ink_c, paper_c = _hex("ink", ink), _hex("paper", paper)
    source = Path(photo)
    if not source.exists():
        raise FileNotFoundError(f"no picture at {source}")
    big = (round(w * 1.25) // 2 * 2, round(h * 1.25) // 2 * 2)       # room for the camera to ease in, still sharp
    if fit == "auto":
        with Image.open(_render._fitted_still(source, *big, "contain", trim=True)) as im:
            ratio = (im.width / im.height) / (big[0] / big[1])
        fit = "cover" if 0.8 <= ratio <= 1.25 else "contain"
    box = (0.0, 0.0, 1.0, 1.0)                       # where the picture sits on the sheet, in shares of it
    alone = None
    with Image.open(_render._fitted_still(source, *big, "cover" if fit == "cover" else "contain", trim=True)) as f:
        from PIL import ImageOps

        from . import _color
        im = _color.to_srgb(ImageOps.exif_transpose(f)).convert("RGB")   # a small photo comes back untouched
        if fit == "cover":
            k = max(big[0] / im.width, big[1] / im.height)
            if k > 1:
                im = im.resize((round(im.width * k), round(im.height * k)), Image.Resampling.LANCZOS)
            left, top = (im.width - big[0]) // 2, (im.height - big[1]) // 2
            im = im.crop((left, top, left + big[0], top + big[1]))
        else:                                        # the whole picture on the sheet, with a margin of paper
            k = 0.9 * min(big[0] / im.width, big[1] / im.height)
            im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.Resampling.LANCZOS)
            sheet = Image.new("RGB", big, tuple(int(paper[i:i + 2], 16) for i in (1, 3, 5)))
            x0, y0 = (big[0] - im.width) // 2, (big[1] - im.height) // 2
            sheet.paste(im, (x0, y0))
            box = (x0 / big[0], y0 / big[1], im.width / big[0], im.height / big[1])
            alone, im = im, sheet
        sha = hashlib.sha256(im.tobytes()).hexdigest()[:16]
        frame_png = cache.root() / "scenes" / f"photo-{sha}.png"
        frame_png.parent.mkdir(parents=True, exist_ok=True)
        if not frame_png.exists():
            _atomic_png(im, frame_png)
        traced = frame_png
        if alone is not None:                        # traced alone, so its own edge is not taken for an outline
            traced = frame_png.with_name(f"photo-{sha}-alone.png")
            if not traced.exists():
                _atomic_png(alone, traced)

    def placed(lines):
        return [[[round(box[0] + p[0] * box[2], 5), round(box[1] + p[1] * box[3], 5), *p[2:]] for p in s]
                for s in lines]
    groups: list[dict] = []
    skyline = fill = None
    ends = {"paper": [(0.0, 0.0), (draw, 0.0), (draw + reveal, 1.0)],
            "ink": [(0.0, 0.0), (draw + reveal * 0.3, 0.0), (draw + reveal * 1.3, 1.0)]}
    if style == "silhouette":
        skyline = _trace.skyline(traced)
        if skyline is None:
            raise ValueError(f"found no sky along the top of {source.name} to draw a skyline against: try "
                             f"style='lines' or 'one line'")
        half = draw * 0.55
        skyline = placed([skyline])[0]
        lo, hi, bottom = box[0], box[0] + box[2], box[1] + box[3]
        edge = 0.02 if box == (0.0, 0.0, 1.0, 1.0) else 0.0      # past the frame's edge, so no paper line shows
        fill = [[min(hi + edge, max(lo - edge, x)), y] for x, y in skyline] + [[hi + edge, bottom + edge],
                                                                              [lo - edge, bottom + edge]]
        groups = [{"lines": [skyline], "draw": [(0.0, 0.0), (half, 1.0)]}]
        ends = {"paper": [(0.0, 0.0), (draw + reveal * 0.8, 0.0), (draw + reveal * 1.8, 1.0)],
                "ink": [(0.0, 0.0), (draw, 0.0), (draw + reveal, 1.0)],
                "fill": [(0.0, 0.0), (half * 0.8, 0.0), (draw, 1.0)],
                "fill_real": [(0.0, 0.0), (draw, 0.0), (draw + reveal, 1.0)]}
    else:
        strokes = placed(_trace.strokes(traced, detail=detail))
        if not strokes:
            raise ValueError(f"found no outlines to draw in {source.name}: raise detail, or use another picture")
        if style == "one line":
            groups = [{"lines": [_trace.one_line(strokes)], "draw": [(0.0, 0.0), (draw, 1.0)]}]
        else:
            n = min(16, len(strokes))                    # the longest outlines first, then the detail
            per = [strokes[i::n] for i in range(n)]
            per = [strokes[sum(len(p) for p in per[:i]):sum(len(p) for p in per[:i + 1])] for i in range(n)]
            span = draw * 0.45
            groups = [{"lines": g, "draw": [(0.0, 0.0), (i / n * (draw - span), 0.0), (i / n * (draw - span) + span, 1.0)]}
                      for i, g in enumerate(per) if g]
    recipe = {"kind": "drawing", "style": style, "photo": str(frame_png), "photo_sha": sha,
              "photo_name": source.name, "fit": fit, "groups": groups, "skyline": skyline, "fill": fill, "timing": ends,
              "ink": list(ink_c), "paper": list(paper_c), "ink_hex": ink, "paper_hex": paper, "line": float(line),
              "draw": float(draw), "reveal": float(reveal), "push": float(push), "w": w, "h": h, "fps": fps,
              "frames": max(1, round(seconds * fps)), "samples": int(samples)}
    return Scene(recipe)

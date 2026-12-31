# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Picture layers (0.1.4): a picture or clip over the cut, placed, scaled, cropped, turned and faded, with keyframes,
and composited in 16-bit colour in one of the common blend modes.

Every layer is composited the same way, normal included: the cut and the layer are brought to 16-bit RGB, the mode
is applied, and the result is mixed back over the cut through the layer's own alpha times its opacity. So a
photograph layered over footage keeps its colours (no 8-bit round trip, no wrong colour matrix), and a soft edge
or a fade has 65,536 steps instead of 256.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

# the cut is the base (A) and the layer the blend (B) for every mode: FFmpeg's overlay mode decides on its first
# input and its softlight is the Pegtop formula (1 - 2B)A^2 + 2BA, both measured (0.1.4)
BLENDS = {"normal": None, "screen": "screen", "add": "addition", "multiply": "multiply", "lighten": "lighten",
          "darken": "darken", "overlay": "overlay", "soft light": "softlight", "difference": "difference"}
EASES = ("linear", "in", "out", "in out")
ANIMATED = ("x", "y", "scale", "rotation", "opacity")
LIMITS = {"x": (-2.0, 3.0), "y": (-2.0, 3.0), "scale": (0.01, 3.0), "rotation": (-3600.0, 3600.0),
          "opacity": (0.0, 1.0)}
MAX_LAYERS = 64
MAX_KEYS = 200


@dataclass
class Layer:
    """One picture layer: `source` over the cut from `at` for `seconds` (a clip from `offset` seconds into it).
    `x`, `y`: where its centre sits, as a share of the frame's width and height (0.5, 0.5 is the middle).
    `scale`: its width as a share of the frame's width. `rotation`: degrees clockwise. `opacity`: 0 to 1.
    Each of those five is a number or keyframes `[[times], [values]]`, times in seconds from the layer's start.
    `crop`: shares cut from its left, top, right and bottom first. `blend`: one of `BLENDS`. `ease`: how keyframes
    move ("linear", "in", "out", "in out"). `steps`: 1 moves every frame, 2 on twos, 3 on threes, as animation does,
    so a still moves in whole steps and keeps its brushwork. `name`: a label for notes and the manifest."""

    source: str
    at: float
    seconds: float
    offset: float = 0.0
    x: object = 0.5
    y: object = 0.5
    scale: object = 1.0
    rotation: object = 0.0
    opacity: object = 1.0
    crop: list = field(default_factory=lambda: [0.0, 0.0, 0.0, 0.0])
    blend: str = "normal"
    ease: str = "linear"
    steps: int = 1
    name: str = ""
    still: bool = False


def _number(what: str, v, lo: float, hi: float) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
        raise ValueError(f"{what} must be a number from {lo:g} to {hi:g}, not {v!r}")
    return float(v)


def check_value(what: str, v, seconds: float):
    """A number in range, or keyframes [[times], [values]]: the same number of each, at most 200, times in order
    and within the layer. Returned as a float or as two lists of floats (plain JSON)."""
    lo, hi = LIMITS[what]
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return _number(f"the layer's {what}", v, lo, hi)
    from . import _keys
    if not _keys.is_keys(v):
        raise ValueError(f"the layer's {what} is a number or keyframes [[times], [values]], not {v!r}")
    ts = _keys.times(f"the layer's {what}", v[0], v[1], seconds, max_keys=MAX_KEYS, rising=True)
    return [ts, [_number(f"a {what} keyframe value", x, lo, hi) for x in v[1]]]


def check(layer: Layer, what: str = "layer") -> Layer:
    """Every field of a layer in range (it may come from a file or an agent)."""
    if not isinstance(layer.source, str) or not layer.source:
        raise ValueError(f"{what}: source must be a path")
    layer.at = _number(f"{what} at", layer.at, 0.0, 86400.0)
    layer.seconds = _number(f"{what} seconds", layer.seconds, 0.04, 86400.0)
    layer.offset = _number(f"{what} offset", layer.offset, 0.0, 86400.0)
    for k in ANIMATED:
        setattr(layer, k, check_value(k, getattr(layer, k), layer.seconds))
    c = layer.crop
    if not isinstance(c, (list, tuple)) or len(c) != 4:
        raise ValueError(f"{what}: crop is four shares [left, top, right, bottom]")
    layer.crop = [_number(f"{what} crop", v, 0.0, 0.95) for v in c]
    if layer.crop[0] + layer.crop[2] > 0.95 or layer.crop[1] + layer.crop[3] > 0.95:
        raise ValueError(f"{what}: the crop leaves too little picture")
    if layer.blend not in BLENDS:
        raise ValueError(f"{what}: blend is one of {', '.join(BLENDS)}, not {layer.blend!r}")
    if layer.ease not in EASES:
        raise ValueError(f"{what}: ease is one of {', '.join(EASES)}, not {layer.ease!r}")
    if layer.steps not in (1, 2, 3) or isinstance(layer.steps, bool):
        raise ValueError(f"{what}: steps is 1 (on ones), 2 (on twos) or 3 (on threes), not {layer.steps!r}")
    if not isinstance(layer.name, str) or len(layer.name) > 100:
        raise ValueError(f"{what}: name is text of at most 100 characters")
    if not isinstance(layer.still, bool):
        raise ValueError(f"{what}: still is true or false")
    return layer


def _eased(f: str, ease: str) -> str:
    return {"linear": f, "in": f"({f})*({f})", "out": f"({f})*(2-({f}))",
            "in out": f"({f})*({f})*(3-2*({f}))"}[ease]


def expr(v, u: str, ease: str) -> str:
    """An FFmpeg expression for a value at local time `u`: the number, or the keyframes joined (held at the ends).
    The segments are chosen by halving, so the nesting is about log2 of the keys: one if() per key, as before,
    stopped FFmpeg's parser at 96 keys while 200 were allowed (audit, 0.1.4)."""
    if not isinstance(v, list):
        return f"{v:.6g}"
    ts, vs = v

    def seg(i: int) -> str:
        f = f"(({u})-{ts[i]:.6g})/{ts[i + 1] - ts[i]:.6g}"
        return f"{vs[i]:.6g}+{vs[i + 1] - vs[i]:.6g}*{_eased(f, ease)}"

    def pick(lo: int, hi: int) -> str:                 # the segment i in lo..hi holding u, ts[i] <= u < ts[i+1]
        if lo == hi:
            return seg(lo)
        mid = (lo + hi + 1) // 2
        return f"if(lt({u},{ts[mid]:.6g}),{pick(lo, mid - 1)},{pick(mid, hi)})"

    inner = pick(0, len(ts) - 2) if len(ts) > 1 else f"{vs[0]:.6g}"
    return f"if(lt({u},{ts[0]:.6g}),{vs[0]:.6g},if(gte({u},{ts[-1]:.6g}),{vs[-1]:.6g},{inner}))"


def value_at(v, u: float, ease: str = "linear") -> float:
    """The same value in Python, for notes and the critic."""
    if not isinstance(v, list):
        return float(v)
    ts, vs = v
    if u <= ts[0]:
        return vs[0]
    for i in range(len(ts) - 1):
        if u < ts[i + 1]:
            f = (u - ts[i]) / (ts[i + 1] - ts[i])
            f = {"linear": f, "in": f * f, "out": f * (2 - f), "in out": f * f * (3 - 2 * f)}[ease]
            return vs[i] + (vs[i + 1] - vs[i]) * f
    return vs[-1]


def _peak(v) -> float:
    return max(v[1]) if isinstance(v, list) else float(v)


def see_through(source: str) -> bool:
    """Whether a layer lets the shot under it show: a still is judged by its pixels, since many tools (Blender among
    them) save fully opaque pictures with an alpha channel; a clip by whether its format carries alpha at all."""
    if Path(source).suffix.lower() in {".png", ".webp", ".tif", ".tiff", ".gif"}:
        try:
            from PIL import Image
            with Image.open(source) as im:
                if "A" not in im.getbands() and "transparency" not in im.info:
                    return False
                low = im.convert("RGBA").getchannel("A").getextrema()[0]   # one band: (min, max)
                return float(low[0] if isinstance(low, tuple) else low) < 250
        except OSError:
            return has_alpha(source)
    return has_alpha(source)


def has_alpha(source: str) -> bool:
    """Whether the picture carries transparency (a PNG cut-out, a logo, a ProRes 4444 clip with alpha)."""
    from . import _probe
    try:
        streams = _probe.ffprobe(source).get("streams", [])
    except Exception:
        return False
    v: dict = next((s for s in streams if s.get("codec_type") == "video"), {})
    pf = v.get("pix_fmt", "")
    return pf == "pal8" or pf.startswith(("yuva", "gbrap", "ya", "argb", "abgr", "rgba", "bgra"))


def graph(layer: Layer, j: int, k: int, base: str, frame: tuple[int, int], fps: str, fps_f: float,
          duration: float) -> tuple[list[str], list[str], str]:
    """FFmpeg inputs, graph lines, and the label of the cut with layer `j` composited over `base` (input index k)."""
    from . import _color, _probe
    W, H = frame
    src = layer.source
    if layer.still and not has_alpha(src):
        # a photograph goes the way a shot's still does: turned as its EXIF says, HEIC and RAW decoded, converted
        # to sRGB, and shrunk to the largest size the layer is shown at (a 12 MP photo in the graph costs hundreds
        # of MB); a cut-out with transparency is left as it is, since that path would flatten it
        from ._render import _fitted_still
        big = _peak(layer.scale)
        w = max(2, int(W * big) + 1)                     # a layer is sized by its width: any height that fits
        src = str(_fitted_still(src, w, 8 * w, "contain"))
    if layer.still:
        ins = ["-loop", "1", "-framerate", fps, "-t", f"{layer.seconds:.4f}", "-i", src]
    else:
        ins = ["-ss", f"{layer.offset:.4f}", "-t", f"{layer.seconds:.4f}", "-i", src]
    f = _probe.av_fields(Path(src))
    sw, sh = f.get("w") or W, f.get("h") or H
    l, t, r, b = layer.crop
    aspect = (sh * (1 - t - b)) / max(1e-6, sw * (1 - l - r))
    u = f"floor((t-{layer.at:.6g})*{fps_f:.6g}/{layer.steps})*{layer.steps}/{fps_f:.6g}" if layer.steps > 1 \
        else f"(t-{layer.at:.6g})"
    chain = []
    if any(layer.crop):
        chain.append(f"crop=w=iw*{1 - l - r:.6g}:h=ih*{1 - t - b:.6g}:x=iw*{l:.6g}:y=ih*{t:.6g}")
    if has_alpha(src):
        chain.append("format=rgba")
    else:      # Rec.709 the way every shot is brought to it, then to RGB with the matrix named, never guessed
        chain.append(f"scale=w=iw:h=ih:{_color.to709()},format=yuv444p,{_color.TAG_FRAMES},"
                     f"scale=in_color_matrix=bt709:in_range=tv,format=rgba")
    chain.append(f"fps={fps},setpts=PTS-STARTPTS+{layer.at:.6g}/TB")
    # sized once to its largest, then turned and faded at that fixed size; a keyframed scale comes last, since only
    # overlay follows a picture whose size changes from frame to frame (pad and geq keep the first frame's size)
    peak = _peak(layer.scale)
    pw = max(2, round(peak * W / 2) * 2)
    ph = max(2, round(peak * W * aspect / 2) * 2)
    chain.append(f"scale=w={pw}:h={ph}")
    bw, bh = pw, ph
    if isinstance(layer.rotation, list) or layer.rotation:
        bw = bh = math.ceil(math.hypot(pw, ph)) // 2 * 2 + 2
        chain.append(f"rotate=a='({expr(layer.rotation, u, layer.ease)})*PI/180':ow={bw}:oh={bh}:c=none")
    if isinstance(layer.opacity, list):
        chain.append(f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':"
                     f"a='alpha(X,Y)*clip({expr(layer.opacity, u.replace('t-', 'T-'), layer.ease)},0,1)'")
    elif float(layer.opacity) < 1:                                      # type: ignore[arg-type]
        chain.append(f"colorchannelmixer=aa={layer.opacity:.6g}")
    if isinstance(layer.scale, list):
        k_ = f"({expr(layer.scale, u, layer.ease)})/{peak:.6g}"
        chain.append(f"scale=w='max(2,trunc({bw}*{k_}/2)*2)':h='max(2,trunc({bh}*{k_}/2)*2)':eval=frame")
    end = layer.at + layer.seconds
    x, y = expr(layer.x, u, layer.ease), expr(layer.y, u, layer.ease)
    g = [f"[{k}:v]{','.join(chain)}[ly{j}]",
         f"color=c=black@0:s={W}x{H}:r={fps}:d={duration:.4f},format=rgba[cv{j}]",
         f"[cv{j}][ly{j}]overlay=x='({x})*{W}-w/2':y='({y})*{H}-h/2':eval=frame:format=rgb:eof_action=pass:"
         f"enable='between(t,{layer.at:.6g},{end:.6g})'[lf{j}]",
         # the cut and the layer in 16-bit RGB; the mode on the colour; the layer's alpha decides how much shows
         f"[{base}]scale=in_color_matrix=bt709:in_range=tv,format=gbrp16le,split[lb{j}][lc{j}]",
         # colour and alpha each straight from the 8-bit overlay: FFmpeg 9's threaded gbrap16le to gbrp16le
         # conversion draws thin lines across the picture at its slice edges (seen on a 1905 photograph)
         f"[lf{j}]split[la{j}][lm{j}]",
         f"[la{j}]format=gbrp16le[lr{j}]",
         f"[lm{j}]format=gbrap16le,alphaextract,format=gbrp16le[lk{j}]"]
    mode = BLENDS[layer.blend]
    top = f"lr{j}"
    if mode:
        g.append(f"[lb{j}][lr{j}]blend=all_mode={mode}[ln{j}]")
        top = f"ln{j}"
    else:
        g.append(f"[lb{j}]nullsink")
    g.append(f"[lc{j}][{top}][lk{j}]maskedmerge,scale=out_color_matrix=bt709:out_range=tv,format=yuv444p,"
             f"{_color.TAG_FRAMES}[lo{j}]")
    return ins, g, f"lo{j}"


def notes(layers: list[Layer], frame: tuple[int, int], duration: float) -> list[str]:
    """What a person should know about the layers before they watch (0.1.4): one that hides most of the picture
    for long, one that never comes into frame, and one shown larger than its own pixels, so it will look soft.
    Objections, never refusals: a full-frame layer may be the point."""
    from . import _probe
    from .notes import Note
    W, H = frame
    out: list[str] = []
    for x in layers:
        if x.at >= duration:
            continue
        name = x.name or Path(x.source).name
        mid = x.seconds / 2
        try:
            f = _probe.av_fields(Path(x.source))
        except Exception:
            continue
        sw, sh = (f.get("w") or W) * (1 - x.crop[0] - x.crop[2]), (f.get("h") or H) * (1 - x.crop[1] - x.crop[3])
        s = value_at(x.scale, mid, x.ease)
        lw, lh = s * W, s * W * sh / max(1.0, sw)
        cx, cy = value_at(x.x, mid, x.ease) * W, value_at(x.y, mid, x.ease) * H
        seen_w = max(0.0, min(W, cx + lw / 2) - max(0.0, cx - lw / 2))
        seen_h = max(0.0, min(H, cy + lh / 2) - max(0.0, cy - lh / 2))
        cover = seen_w * seen_h / (W * H)
        opaque = not isinstance(x.opacity, list) and float(x.opacity) >= 0.95  # type: ignore[arg-type]
        if cover == 0 and not any(isinstance(getattr(x, k), list) for k in ("x", "y", "scale")):
            out.append(Note(f"the layer {name} is outside the frame the whole time, so it is never seen",
                            "layer.off_frame", layer=name))
        elif cover > 0.9 and opaque and x.blend == "normal" and x.seconds > 2 and not has_alpha(x.source):
            out.append(Note(f"the layer {name} covers {cover:.0%} of the picture for {x.seconds:.1f} s from "
                            f"{x.at:.1f} s: the shots under it are hidden", "layer.covers", layer=name, cover=cover))
        grow = _peak(x.scale) * W / max(1.0, sw)
        if grow > 1.5:
            out.append(Note(f"the layer {name} is shown at {grow:.1f} times its own size, so it will look soft; "
                            f"a larger source, or a smaller scale, keeps it sharp", "layer.soft", layer=name,
                            grow=round(grow, 2)))
    return out


def edges(layers: list[Layer], duration: float) -> list[float]:
    """Where layers come and go: a change the critic sees there is the cut's own, not a flash."""
    return [t for x in layers for t in (x.at, x.at + x.seconds) if 0 < t < duration]


ACTION_SAFE = 0.93      # EBU R95: action within the middle 93% of the frame, titles within 90%
CLIPS = ("screen", "add", "lighten")
CRUSHES = ("multiply", "darken", "difference")


def _box(x: Layer, t: float, frame: tuple[int, int]) -> tuple[float, float, float, float] | None:
    """The layer's box on the frame at local time t (left, top, right, bottom in pixels), turning ignored."""
    from . import _probe
    W, H = frame
    try:
        f = _probe.av_fields(Path(x.source))
    except Exception:
        return None
    sw, sh = (f.get("w") or W) * (1 - x.crop[0] - x.crop[2]), (f.get("h") or H) * (1 - x.crop[1] - x.crop[3])
    s = value_at(x.scale, t, x.ease)
    lw, lh = s * W, s * W * sh / max(1.0, sw)
    cx, cy = value_at(x.x, t, x.ease) * W, value_at(x.y, t, x.ease) * H
    return cx - lw / 2, cy - lh / 2, cx + lw / 2, cy + lh / 2


def _ink(x: Layer, t: float, box: tuple[float, float, float, float]) -> tuple[float, float, float, float] | None:
    """Where a layer with transparency actually draws at local time t, inside its box, or None when it has no
    alpha (a photograph covers its whole box). A 3D title from Blender is a full frame of clear pixels around a
    line of words; judged by its box, every title in the film seemed to sit under it and the note said only
    "check it still reads", so a Marathi line was printed across the stone title (Indo-Gothic film, 0.1.4)."""
    import numpy as np

    from . import _ff
    src = Path(x.source)
    try:
        if src.suffix.lower() in (".png", ".webp", ".tif", ".tiff"):
            from PIL import Image
            with Image.open(src) as im:
                if "A" not in im.getbands():
                    return None
                a = np.asarray(im.getchannel("A"))
        else:
            from . import _probe
            st: dict = next((s for s in _probe.ffprobe(src).get("streams", []) if s.get("codec_type") == "video"), {})
            fmt = str(st.get("pix_fmt", ""))
            if not (fmt.startswith(("yuva", "rgba", "bgra", "argb", "abgr", "gbrap", "ya")) or fmt == "pal8"):
                return None
            w, h = int(st["width"]), int(st["height"])
            raw = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{max(0.0, x.offset + t):.3f}", "-i", str(src),
                           "-frames:v", "1", "-vf", "alphaextract,format=gray", "-f", "rawvideo", "pipe:1"],
                          capture_output=True, timeout=60).stdout
            if len(raw) < w * h:
                return None
            a = np.frombuffer(raw[:w * h], np.uint8).reshape(h, w)
    except Exception:
        return None
    h, w = a.shape
    cl, ct, cr, cb = x.crop                             # the part of the picture that is shown, as the box is
    a = a[int(round(ct * h)): h - int(round(cb * h)), int(round(cl * w)): w - int(round(cr * w))]
    if not a.size or a.min() > 215:
        return None                                     # opaque all over: a picture, judged by its box
    rows, cols = np.nonzero(a > 40)
    if not len(rows):
        return box[0], box[1], box[0], box[1]           # nothing drawn at that moment: an empty box
    h, w = a.shape
    l_, t_, r_, b_ = box
    sx, sy = (r_ - l_) / w, (b_ - t_) / h
    return l_ + np.min(cols) * sx, t_ + np.min(rows) * sy, l_ + (np.max(cols) + 1) * sx, t_ + (np.max(rows) + 1) * sy


def placement_notes(tl, frame: tuple[int, int]) -> list[str]:
    """A layer over a title while the title shows (judged by the title's own drawn text), and a still layer that
    reaches past the action-safe area without bleeding off the frame, as a logo set a little too near the edge."""

    from . import text
    from .notes import Note
    W, H = frame
    out: list[str] = []
    titles, _ = tl._fitted_titles()
    for x in tl.layers:
        if x.at >= tl.duration:
            continue
        name = x.name or Path(x.source).name
        moving = any(isinstance(getattr(x, k), list) for k in ("x", "y", "scale", "rotation"))
        b = _box(x, x.seconds / 2, frame)
        if b is None:
            continue
        faint = not isinstance(x.opacity, list) and float(x.opacity) < 0.3
        for ti in titles:
            a0, a1 = max(x.at, ti.at), min(x.at + x.seconds, ti.at + ti.seconds)
            if a1 <= a0 or faint:
                continue
            ink = text.title_box(ti.words, (W, H), ti.options)
            if ink is None:
                continue
            bb = _box(x, (a0 + a1) / 2 - x.at, frame) if moving else b
            if bb is None:
                continue
            l_, t_, r_, b_ = bb
            drawn = _ink(x, (a0 + a1) / 2 - x.at, bb)
            if drawn is not None:
                dl, dt, dr, db = drawn
                if dr > dl and db > dt and dl < ink[2] - 1 and dr > ink[0] and dt < ink[3] - 1 and db > ink[1]:
                    out.append(Note(f"the title \"{ti.words[:40]}\" is printed across the lettering of the layer "
                                    f"{name} from {a0:.1f} s to {a1:.1f} s: neither can be read; move the title "
                                    f"(position= or y=) or start it after the layer has gone",
                                    "layer.under_title", layer=name, title=ti.words[:40], at=round(a0, 2),
                                    until=round(a1, 2)))
                continue                                 # clear of what the layer draws: nothing to say
            if l_ < ink[2] - 1 and r_ > ink[0] and t_ < ink[3] - 1 and b_ > ink[1]:
                out.append(Note(f"the layer {name} sits behind the title \"{ti.words[:40]}\" from {a0:.1f} s to "
                                f"{a1:.1f} s; the title stays on top, but check it still reads",
                                "layer.over_title", layer=name, title=ti.words[:40]))
        l_, t_, r_, b_ = b
        m = (1 - ACTION_SAFE) / 2
        inside = l_ >= 0 and t_ >= 0 and r_ <= W and b_ <= H
        past = l_ < m * W or t_ < m * H or r_ > (1 - m) * W or b_ > (1 - m) * H
        if inside and past and not moving and (r_ - l_) * (b_ - t_) < 0.5 * W * H:
            out.append(Note(f"the layer {name} reaches outside the action-safe area (the middle {ACTION_SAFE:.0%}); "
                            f"some screens and crops cut it", "layer.safe", layer=name))
    return out


def measure(tl, path) -> list[tuple]:
    """After the render: where a brightening blend clips or a darkening one crushes most of a layer's box, measured
    on the film's own frame at the layer's middle. Rows for the critic's issues (start, end, kind, detail)."""
    import numpy as np

    from . import _ff
    rows = []
    W, H = tl.size
    for x in tl.layers:
        if x.blend not in CLIPS + CRUSHES or x.at >= tl.duration:
            continue
        mid = x.at + x.seconds / 2
        r = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{mid:.3f}", "-i", str(path), "-frames:v", "1",
                     "-s", f"{W}x{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, timeout=60)
        if r.returncode != 0 or len(r.stdout) != W * H * 3:
            continue
        f = np.frombuffer(r.stdout, np.uint8).reshape(H, W, 3)
        b = _box(x, x.seconds / 2, (W, H))
        if b is None:
            continue
        l_, t_, r_, b_ = (int(max(0, min(W, v))) if i % 2 == 0 else int(max(0, min(H, v))) for i, v in enumerate(b))
        area = f[t_:b_, l_:r_]
        if area.size == 0:
            continue
        name = x.name or Path(x.source).name
        if x.blend in CLIPS:
            share = float((area.max(2) >= 254).mean())
            if share > 0.25:
                rows.append((x.at, x.at + x.seconds, "layer", f"the {x.blend} layer {name} clips {share:.0%} of its "
                             f"area to white: lower its opacity, or use a darker source"))
        else:
            share = float((area.max(2) <= 3).mean())
            if share > 0.25:
                rows.append((x.at, x.at + x.seconds, "layer", f"the {x.blend} layer {name} crushes {share:.0%} of "
                             f"its area to black: lower its opacity, or use a lighter source"))
    return rows


COVERS = 0.5          # a layer filling at least half the frame is what the viewer sees, not the shot under it


def _share(x: Layer, frame: tuple[int, int]) -> float:
    """How much of the frame the layer fills at its largest size (0 to 1)."""
    try:
        if x.still or Path(x.source).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"):
            from PIL import Image
            with Image.open(x.source) as im:
                w, h = im.size
        else:
            from .effects import _video_info
            i = _video_info(Path(x.source))
            w, h = i["w"], i["h"]
    except Exception:
        return 0.0
    W, H = frame
    s = _peak(x.scale)
    return min(1.0, s) * min(1.0, s * W / H * h / w)


def as_seen(tl, frame: tuple[int, int] = (1920, 1080)) -> list:
    """The shots as a viewer sees them (0.1.5): a shot covered at its middle by an opaque layer (no alpha) in normal blend
    that fills at least half the frame is replaced by that layer's picture, at the moment shown. The review and
    the proposals judge these, so a film built of moving pictures over a black base is judged by its pictures."""
    import dataclasses
    out, t = [], 0.0
    for s in tl.shots:
        mid = t + s.seconds / 2
        top = None
        for x in tl.layers:                                  # bottom first: the last one covering wins
            if x.blend == "normal" and x.at <= mid < x.at + x.seconds and _peak(x.opacity) >= 0.95 \
                    and not see_through(x.source) and _share(x, frame) >= COVERS:   # a title over the shot is not it
                top = x
        if top is None:
            out.append(s)
        else:
            out.append(dataclasses.replace(s, source=top.source, still=top.still,
                                           start=0.0 if top.still else top.offset + max(0.0, t - top.at),
                                           speed=1.0, reverse=False, freeze=False))
        t += s.seconds
    return out

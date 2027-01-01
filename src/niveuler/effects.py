# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Blender effects as light laid over footage or stills (decisions D23, D25).

    >>> leak = render("leak", seconds=3.0)                       # Blender, headless; cached by recipe
    >>> p = overlay_plan("clip.mp4", leak, "clip_leak.mov", at_s=1.2)
    >>> print(p); p.apply()                                      # one encode; the source is only read
    >>> print(p.check)                                           # sampled frames: unchanged outside, not darker inside

Effects: "leak" (flowing film light sweeping across), "glint" (a star of light travelling between two
points), "rings" (soft rings of light opening from a point). Each is emitted light on black, so a
screen blend can only add light: the picture underneath is never repainted (D23).

The source can be any video or still niveuler reads (camera RAW included): stills are developed once
into the cache and held for the effect's length.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from pathlib import Path

import numpy as np

from . import _blender_run, _color, _decode, _ff, _probe, cache, config, integrations
from .plan import Plan, Step
from .result import Result

SCRIPT = Path(__file__).with_name("_blender_effects.py")
EFFECTS = {
    "leak": "flowing film light (deep red fringe, amber, warm white core) sweeping across the frame",
    "glint": "a star of light travelling from one point to another, brightest midway",
    "rings": "soft rings of light opening from a point and fading",
}
DEFAULTS = {
    "leak": {"direction": "right", "width": 0.17, "strength": 0.8},
    "glint": {"from": [0.15, 0.4], "to": [0.85, 0.6], "color": "#fff3dc", "size": 0.004, "strength": 30.0,
              "streaks": 4, "angle": 20},
    "rings": {"center": [0.5, 0.5], "color": "#ffd9a0", "count": 3, "thickness": 0.008, "reach": 0.6, "strength": 0.45},
}
STILL_OUT = {".png", ".jpg", ".jpeg", ".tif", ".tiff"}


class EffectError(RuntimeError):
    """Blender failed or is missing; the message carries the end of Blender's log."""


class Layer(Result):
    """A rendered effect: a folder of frames (light on black) in niveuler's cache."""

    kind = "effect_layer"

    def __init__(self, folder: Path, recipe: dict, cached: bool, seconds_taken: float | None = None):
        self.folder, self.recipe, self.cached, self.seconds_taken = Path(folder), recipe, cached, seconds_taken

    @property
    def frames(self) -> list[Path]:
        return sorted(self.folder.glob("f_*.png"))

    @property
    def seconds(self) -> float:
        return self.recipe["frames"] / self.recipe["fps"]

    @property
    def pattern(self) -> str:
        return str(self.folder / "f_%04d.png")

    def frame(self, i: int) -> np.ndarray:
        """Frame `i` of the layer as an RGBA array."""
        return _decode.image(self.frames[i])

    def _fields(self) -> dict:
        return {"effect": self.recipe["effect"], "folder": str(self.folder), "frames": len(self.frames),
                "seconds": self.seconds, "size": [self.recipe["w"], self.recipe["h"]], "fps": self.recipe["fps"],
                "recipe": self.recipe, "cached": self.cached, "seconds_taken": self.seconds_taken}

    def __str__(self) -> str:
        how = "from the cache" if self.cached else f"rendered in {self.seconds_taken:.1f} s"
        return (f"{self.recipe['effect']}: {len(self.frames)} frames, {self.recipe['w']}x{self.recipe['h']} at "
                f"{self.recipe['fps']} fps ({self.seconds:.2f} s), {how}")


def _key(recipe: dict, blender_version: str) -> str:
    h = hashlib.sha256()
    h.update(json.dumps(recipe, sort_keys=True).encode())
    h.update(SCRIPT.read_bytes())          # a changed effect script is a different render
    h.update(blender_version.encode())
    return h.hexdigest()[:32]


def shape_of(source, long_side: int = 1920, *, even: bool = True) -> tuple[int, int]:
    """(w, h) with the source's shape (as displayed, after rotation), long side at most `long_side`; even, as video
    needs, unless `even=False` (a picture made for a still keeps the still's exact size, 0.1.5)."""
    src = Path(source).expanduser()
    if _probe.kind_of(src, probe=True) == "photo":
        f = _probe.photo_fields(src)
        w, h = f["w"], f["h"]
    else:
        i = _video_info(src)
        w, h = i["w"], i["h"]
    k = min(1.0, long_side / max(w, h))
    w, h = round(w * k), round(h * k)
    return (w - w % 2, h - h % 2) if even else (w, h)


def render(effect: str, seconds: float, *, like=None, size: tuple[int, int] = (1920, 1080), fps: float = 25,
           samples: int = 16, seed: int = 0, timeout: float | None = None, **params) -> Layer:
    """Render an effect with Blender, headless. `like=` a video or still gives the layer that file's
    shape (recommended); otherwise `size`. Parameters not given take the effect's defaults (see
    DEFAULTS). The same recipe on the same Blender is rendered once, then read from the cache."""
    if like is not None:
        size = shape_of(like)
        if _probe.kind_of(Path(like).expanduser(), probe=True) == "video":
            fps = _video_info(Path(like).expanduser())["fps"]
    if effect not in EFFECTS:
        raise ValueError(f"unknown effect '{effect}'; choose from {', '.join(EFFECTS)}")
    unknown = set(params) - set(DEFAULTS[effect])
    if unknown:
        raise ValueError(f"'{effect}' has no parameter {', '.join(sorted(unknown))}; "
                         f"it takes {', '.join(DEFAULTS[effect])}")
    blender = integrations.blender_path()
    if not blender:
        raise EffectError("Blender was not found. Install it from blender.org or set NIVEULER_BLENDER to its executable.")
    w, h = (int(v) for v in size)
    if w % 2 or h % 2:
        raise ValueError("width and height must be even (most video codecs need it)")
    frames = max(1, round(seconds * fps))
    recipe = {"effect": effect, "w": w, "h": h, "fps": fps, "frames": frames, "samples": samples, "seed": seed,
              **DEFAULTS[effect], **params}
    version = integrations.blender_version(blender) or "unknown"
    key = _key(recipe, version)
    root = cache.root() / "effects"
    final = root / key
    if (final / "done.json").exists() and len(list(final.glob("f_*.png"))) == frames:
        return Layer(final, recipe, cached=True)

    root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f"{key}.", suffix=".part", dir=root))
    try:
        rfile = work / "recipe.json"
        rfile.write_text(json.dumps({**recipe, "out": str(work)}), encoding="utf-8")
        import time
        t0 = time.time()
        r = _blender_run.run([blender, "-b", "--factory-startup", "-noaudio", "-P", str(SCRIPT), "--", str(rfile)],
                             work, frames, timeout=timeout, error=EffectError, what=f"'{effect}'")
        took = time.time() - t0
        if r.returncode != 0 or not (work / "done.json").exists():
            tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-12:])
            raise EffectError(f"Blender could not render '{effect}' (exit {r.returncode}):\n{tail}")
        got = len(list(work.glob("f_*.png")))
        if got != frames:
            raise EffectError(f"Blender wrote {got} frames, expected {frames}: run it again, and update Blender if it repeats")
        (work / "log.txt").write_text(r.stdout[-20000:], encoding="utf-8")
        if final.exists():
            shutil.rmtree(final)
        work.rename(final)
    finally:
        if work.exists():
            shutil.rmtree(work, ignore_errors=True)
    return Layer(final, recipe, cached=False, seconds_taken=took)


# ---------------------------------------------------------------- overlay

def _video_info(path: Path) -> dict:
    info = _probe.ffprobe(path)
    v = next((s for s in info["streams"] if s.get("codec_type") == "video"), None)
    if v is None:
        raise ValueError(f"{path.name} has no picture: pass a video or a photo")
    a = next((s for s in info["streams"] if s.get("codec_type") == "audio"), None)
    side = v.get("side_data_list") or []
    rot = next((int(float(s.get("rotation", 0))) for s in side if "rotation" in s), 0)
    rot = int(float(v.get("tags", {}).get("rotate", rot)))
    w, hgt = int(v["width"]), int(v["height"])
    if abs(rot) % 180 == 90:  # FFmpeg turns it upright when decoding
        w, hgt = hgt, w
    fps = _probe._rate(v.get("avg_frame_rate")) or _probe._rate(v.get("r_frame_rate")) or 25.0
    dur = float(info["format"].get("duration") or v.get("duration") or 0)
    return {"w": w, "h": hgt, "fps": fps, "dur": dur, "acodec": a.get("codec_name") if a else None}


# Video encoders by codec (0.1.3): the first this FFmpeg has wins. Each quality (high, standard, small) has its own
# setting; "high" is about what niveuler used before for H.264 (CRF 14), "small" is for sharing over slow links.
VIDEO_ENCODERS: dict[str, list[tuple[str, dict[str, list[str]]]]] = {
    "hevc": [("libx265", {q: ["-crf", c, "-preset", "medium", "-tag:v", "hvc1"] for q, c in
                          (("high", "16"), ("standard", "22"), ("small", "28"))}),
             ("hevc_videotoolbox", {q: ["-q:v", c, "-tag:v", "hvc1"] for q, c in
                                    (("high", "75"), ("standard", "60"), ("small", "45"))})],
    "av1": [("libsvtav1", {q: ["-crf", c, "-preset", "8"] for q, c in (("high", "24"), ("standard", "32"), ("small", "40"))}),
            ("libaom-av1", {q: ["-crf", c, "-b:v", "0", "-cpu-used", "6", "-row-mt", "1"] for q, c in
                            (("high", "24"), ("standard", "32"), ("small", "40"))})],
    "vp9": [("libvpx-vp9", {q: ["-crf", c, "-b:v", "0", "-row-mt", "1", "-deadline", "good", "-cpu-used", "4"]
                            for q, c in (("high", "20"), ("standard", "31"), ("small", "38"))})],
}
CONTAINER_CODECS = {".mp4": ("h264", "hevc", "av1"), ".m4v": ("h264", "hevc", "av1"),
                    ".mov": ("prores", "dnxhr", "h264", "hevc"), ".mkv": ("ffv1", "h264", "hevc", "av1", "vp9"),
                    ".webm": ("vp9", "av1"), ".gif": ("gif",), ".webp": ("webp",)}
ANIMATED = (".gif", ".webp")       # pictures that move, without sound


def video_codec(out: Path) -> str:
    """The video codec for a file: the theme's, or the file type's own when the theme says auto (0.1.3). A codec
    the container cannot carry is refused, naming the ones it can."""
    from .theme import get
    ext = out.suffix.lower()
    if ext not in CONTAINER_CODECS:
        raise ValueError(f"write a film to {', '.join(CONTAINER_CODECS)}, not {ext or 'a name without an extension'!r}")
    c = get().video_codec
    if c == "auto" or ext in ANIMATED:
        return CONTAINER_CODECS[ext][0]
    if c not in CONTAINER_CODECS[ext]:
        raise ValueError(f"a {ext} file cannot carry {c} video; it takes {', '.join(CONTAINER_CODECS[ext])}")
    return c


def _encoder(out: Path, *, draft: bool = False) -> list[str]:
    from .theme import get
    ext = out.suffix.lower()
    if ext in STILL_OUT:
        return ["-frames:v", "1"] + (["-pix_fmt", "rgb48be"] if ext in (".png", ".tif", ".tiff") else ["-q:v", "1"])
    if ext not in CONTAINER_CODECS:
        raise ValueError(f"write to .mov (ProRes master), .mp4, .mkv (lossless), .webm, .gif, .webp or a still "
                         f"({', '.join(sorted(STILL_OUT))})")
    if draft:                          # fast and small, to see a cut before the real render (0.1.3)
        have = _ff.encoders()
        fast = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "30"] if "libx264" in have else _ff.h264()
        return [*fast, "-pix_fmt", "yuv420p", *(["-movflags", "+faststart"] if ext in (".mp4", ".m4v", ".mov") else [])]
    c = video_codec(out)
    q = get().quality
    mp4 = ["-movflags", "+faststart"] if ext in (".mp4", ".m4v", ".mov") else []
    if c == "prores":                  # master: ProRes 422 HQ, 10-bit, one generation
        return ["-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le", "-vendor", "apl0", *_color.TAGS]
    if c == "dnxhr":                   # Avid's master codec: DNxHR HQX, 10-bit 4:2:2, any frame size
        return ["-c:v", "dnxhd", "-profile:v", "dnxhr_hqx", "-pix_fmt", "yuv422p10le", *_color.TAGS]
    if c == "ffv1":
        return ["-c:v", "ffv1", "-level", "3", "-pix_fmt", "yuv444p10le", *_color.TAGS]  # lossless
    if c == "h264":
        enc = _ff.h264()
        if q != "high" and enc[1] == "libx264":
            enc = ["-c:v", "libx264", "-crf", {"standard": "20", "small": "26"}[q], "-preset", "slow"]
        import os as _os                  # diagnostic branch only: pin x264's threads to test the Windows flake
        pin = _os.environ.get("NIVEULER_DIAG_X264", "")
        if pin and enc[1] == "libx264":
            enc = [*enc, "-threads", str(_os.cpu_count() or 1) if pin == "cpus" else pin]
        return [*enc, "-pix_fmt", "yuv420p", *mp4, *_color.TAGS]  # libx264 if present, else a fallback
    if c == "gif":                     # the palette is made in the graph (see _render); no sound
        return ["-c:v", "gif", "-loop", "0"]
    if c == "webp":
        if "libwebp_anim" not in _ff.encoders():
            raise RuntimeError("this FFmpeg has no animated WebP encoder (libwebp_anim); write a .gif or .mp4, or "
                               "install an FFmpeg built with libwebp")
        return ["-c:v", "libwebp_anim", "-lossless", "0", "-q:v", {"high": "85", "standard": "75", "small": "60"}[q],
                "-loop", "0", "-pix_fmt", "yuva420p"]
    have = _ff.encoders()
    for name, by_q in VIDEO_ENCODERS[c]:
        if name in have:
            return ["-c:v", name, *by_q[q], "-pix_fmt", "yuv420p", *mp4, *_color.TAGS]
    raise RuntimeError(f"this FFmpeg has no {c.upper()} encoder ({', '.join(n for n, _ in VIDEO_ENCODERS[c])}); "
                       f"choose another video_codec or install an FFmpeg built with one")


def _audio(out: Path, acodec: str | None) -> list[str]:
    if acodec is None or out.suffix.lower() in STILL_OUT:
        return ["-an"]
    ext = out.suffix.lower()
    if ext == ".mov" or ext == ".mkv" or acodec in ("aac", "mp3", "alac"):
        return ["-map", "0:a?", "-c:a", "copy"]  # no second generation of sound
    return ["-map", "0:a?", "-c:a", "aac", "-b:a", "320k"]


class OverlayCheck(Result):
    """Proof that the overlay only added light, and only where and when it should."""

    kind = "overlay_check"

    def __init__(self, outside: list[dict], inside: list[dict]):
        self.outside, self.inside = outside, inside

    @property
    def ok(self) -> bool:
        return all(o["mean_abs_diff"] < 0.02 for o in self.outside) and all(i["darkened"] < 0.02 for i in self.inside)

    def _fields(self) -> dict:
        return {"ok": self.ok, "outside": self.outside, "inside": self.inside}

    def __str__(self) -> str:
        lines = [f"overlay check: {'ok' if self.ok else 'PROBLEM'}"]
        for o in self.outside:
            lines.append(f"  {o['t']:.2f} s (no effect): mean change {o['mean_abs_diff']:.4f}")
        for i in self.inside:
            lines.append(f"  {i['t']:.2f} s (effect): +{i['added']:.3f} light on average, darkened {i['darkened']:.4f}")
        return "\n".join(lines)


def _frame_at(path: Path, t: float, w: int, h: int) -> np.ndarray:
    seek = [] if _probe.kind_of(path) == "photo" else ["-ss", f"{max(0.0, t):.4f}"]  # seeking a still yields nothing
    out = _ff.run(["ffmpeg", "-v", "error", "-nostdin", *seek, "-i", str(path),
                          "-frames:v", "1", "-vf", f"scale={w}:{h}:flags=area:{_color.to709()}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True)
    size = w * h * 3
    if seek and out.returncode == 0 and not out.stdout and t > 0:
        # t falls after the start of the clip's last frame (a 10 fps clip's last frame begins 0.1 s before its end), and
        # a seek there yields nothing: read the second before t and keep its last frame, the one on screen at t (0.1.5)
        back = min(1.0, t)
        out = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{t - back:.4f}", "-i", str(path), "-t", f"{back:.4f}",
                       "-vf", f"scale={w}:{h}:flags=area:{_color.to709()}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                      capture_output=True)
        out.stdout = out.stdout[len(out.stdout) - len(out.stdout) % size - size:][:size] if len(out.stdout) >= size else b""
    if out.returncode != 0 or len(out.stdout) != size:
        raise RuntimeError(f"could not read a frame at {t:.2f} s from {path.name}: check that the file plays to that time")
    return np.frombuffer(out.stdout, np.uint8).reshape(h, w, 3).astype(np.float32) / 255.0


def check_overlay(source, output, at_s: float, seconds: float, *, still: bool = False) -> OverlayCheck:
    """Compare a few scaled-down frames of output and source: unchanged outside the effect, not darker inside it."""
    src, dst = Path(source), Path(output)
    w, h = 320, 180
    end = at_s + seconds
    total = _video_info(dst)["dur"] if dst.suffix.lower() not in STILL_OUT else seconds
    outside_t = [t for t in (at_s - 0.3, end + 0.3) if 0.05 < t < total - 0.05]
    inside_t = [at_s + seconds * k for k in (0.35, 0.5, 0.65)]
    if dst.suffix.lower() in STILL_OUT:
        outside_t, inside_t = [], [0.0]
    read_src = (lambda t: _frame_at(src, 0, w, h)) if still else (lambda t: _frame_at(src, t, w, h))
    outside, inside = [], []
    for t in outside_t:
        outside.append({"t": t, "mean_abs_diff": float(np.abs(read_src(t) - _frame_at(dst, t, w, h)).mean())})
    for t in inside_t:
        a, b = read_src(t), _frame_at(dst, t, w, h)
        d = (b - a).mean(axis=2)
        inside.append({"t": t, "added": float(np.maximum(d, 0).mean()), "darkened": float(np.maximum(-d, 0).mean())})
    return OverlayCheck(outside, inside)


def overlay_plan(source, layer: Layer, output, *, at_s: float = 0.0, opacity: float = 1.0,
                 hold_s: float | None = None, frame_s: float | None = None, overwrite: bool = False) -> Plan:
    """Plan laying an effect over a video or still with a screen blend (adds light, never darkens).

    at_s:     when the effect starts, in seconds into the source.
    hold_s:   for a still source, how long the clip lasts (default: at_s + the effect + 0.5 s).
    frame_s:  for a still output (.png/.jpg/.tif), which moment of the effect to keep (default: its middle).
    The output is encoded once: .mov is a ProRes 422 HQ master, .mkv lossless FFV1, .mp4 H.264.
    After `apply()`, `plan.check` holds an OverlayCheck.
    """
    src = Path(source).expanduser().resolve()
    out = Path(output).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"{src}: no such file: check the path")
    if out == src:
        raise ValueError("the output cannot be the source: name another output")
    kind = _probe.kind_of(src, probe=True)
    if kind not in ("video", "photo"):
        raise ValueError(f"{src.name} is not a video or still niveuler can read")
    enc = _encoder(out)
    still_in = kind == "photo"
    still_out = out.suffix.lower() in STILL_OUT
    if still_in:
        base = _decode.as_png(src)              # RAW, HEIC, EXR ... developed once into the cache
        a = _decode.image(base) if base != src else _decode.image(src)
        h, w = a.shape[:2]
        w, h = w - w % 2, h - h % 2
        fps = layer.recipe["fps"]
        dur = hold_s if hold_s is not None else at_s + layer.seconds + 0.5
        inputs = ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.4f}", "-i", str(base)]
        acodec = None
    else:
        info = _video_info(src)
        w, h, fps, dur, acodec = info["w"], info["h"], info["fps"], info["dur"], info["acodec"]
        inputs = ["-i", str(src)]
    lw, lh = layer.recipe["w"], layer.recipe["h"]
    if abs(lw / lh - w / h) > 0.02 * (w / h):
        raise ValueError(f"the effect is {lw}x{lh} but {src.name} is {w}x{h}: a different shape would be stretched. "
                         f"Render it with like={src.name!r}")
    if still_out:
        t_pick = at_s + (frame_s if frame_s is not None else layer.seconds / 2)
        inputs = ["-ss", f"{t_pick:.4f}"] + inputs if not still_in else inputs
    lay = ["-framerate", str(layer.recipe["fps"]), "-pattern_type", "sequence", "-i", layer.pattern]   # a real frame sequence
    fc = (f"[0:v]scale={w}:{h}:flags=lanczos:{_color.to709()},format=gbrp16le,setsar=1[b];"
          f"[1:v]fps={fps},scale={w}:{h}:flags=lanczos,format=gbrp16le,"
          f"tpad=start_duration={at_s:.4f}:stop_mode=add:stop_duration={dur + 1:.4f}:color=black,setsar=1[l];"
          f"[b][l]blend=all_mode=screen:all_opacity={opacity}:shortest=1,format=gbrp16le,{_color.TAG_FRAMES}[v]")
    if still_out and still_in:
        fc += f";[v]trim=start={at_s + (frame_s if frame_s is not None else layer.seconds / 2):.4f},setpts=PTS-STARTPTS[v2]"
        vmap = "[v2]"
    elif still_out:
        fc = fc.replace(f"tpad=start_duration={at_s:.4f}", f"trim=start={(frame_s if frame_s is not None else layer.seconds / 2):.4f},setpts=PTS-STARTPTS,tpad=start_duration=0")
        vmap = "[v]"
    else:
        vmap = "[v]"
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", *inputs, *lay, "-filter_complex", fc, "-map", vmap,
           *_audio(out, acodec), *enc]
    if not still_out:
        cmd += ["-r", f"{fps}"]
    plan = Plan(f"lay '{layer.recipe['effect']}' over {src.name} at {at_s:.2f} s", overwrite=overwrite)

    def run():
        tmp = config.temp_beside(out)
        r = _ff.run(cmd + [str(tmp)], capture_output=True, text=True)
        if r.returncode != 0:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(_ff.explain("FFmpeg could not lay the effect", r.stderr, tail=400))
        tmp.replace(out)
        plan.check = check_overlay(src if not still_in else base, out, 0.0 if still_out else at_s, layer.seconds,
                                   still=still_in)

    secs = dur if not still_out else 1
    est = int(w * h * secs * fps * (0.9 if out.suffix.lower() == ".mov" else 0.08)) if not still_out else w * h * 6
    plan.steps.append(Step(f"screen-blend {layer.recipe['effect']} ({layer.seconds:.2f} s) onto {w}x{h}, "
                           f"encode once to {out.suffix}", [str(out)], est_bytes=est, est_seconds=secs * 0.6, run=run))
    plan.check = None
    plan.command = cmd + [str(out)]
    return plan

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""How usable each moment of a clip is, and the best stretch to cut in (critique Q3, decision D44).

    >>> s = nl.scoring.clip(path)            # one row per half second: sharp, exposure, steady, score
    >>> nl.scoring.best_moment(path, 2.0)    # (start_s, score) of the best 2 s to use
    >>> lib.nl.scores()                      # a score per photo and clip in the table

Each frame is judged on three things an editor checks first, all on a small grey copy:

  sharp     detail, from the variance of the Laplacian (blur and missed focus score low)
  exposure  mid-tones near the middle, with few crushed shadows or blown highlights
  steady    little change from the frame before (shake, whip pans and fast handheld runs score low)

score = 0.45 sharp + 0.30 exposure + 0.25 steady, each from 0 to 1.

With faces=True a fourth measure joins, and score = 0.8 x the above + 0.2 faces:

  faces     how large the biggest face is (3% of the frame or more counts fully), from OpenCV's YuNet
            detector. It needs `pip install niveuler[faces]` and the YuNet model file (MIT licence, 230 KB),
            which niveuler never downloads by itself: get face_detection_yunet_2023mar.onnx from
            github.com/opencv/opencv_zoo (models/face_detection_yunet) and put it in the config folder's
            models/ (or point NIVEULER_FACE_MODEL at it). The file is checked against its known SHA-256.

Smiles, eyes open and who someone is are not judged. Results are cached by file path, size and time.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import _color, _ff, cache

SIDE = 160
STEP = 0.5
WEIGHTS = {"sharp": 0.45, "exposure": 0.30, "steady": 0.25}
FACE_WEIGHT = 0.2
FACE_SIDE = 320
FACE_FULL = 0.03          # a face covering 3% of the frame scores 1
FACE_MODEL = "face_detection_yunet_2023mar.onnx"
FACE_MODEL_SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
FORMAT = 2


class FacesUnavailable(RuntimeError):
    """Face scoring was asked for, but OpenCV or the YuNet model file is missing."""


def _face_model_path() -> Path:
    import os

    from . import config
    env = os.environ.get("NIVEULER_FACE_MODEL")
    return Path(env).expanduser() if env else config.root() / "models" / FACE_MODEL


def faces_status() -> tuple[bool, str]:
    """(usable, why not): whether face scoring can run here."""
    try:
        import cv2
    except ImportError:
        return False, "OpenCV is not installed: pip install 'niveuler[faces]'"
    if not hasattr(cv2, "FaceDetectorYN"):
        return False, f"OpenCV {cv2.__version__} has no YuNet detector (needs 4.8 or later): pip install -U 'niveuler[faces]'"
    m = _face_model_path()
    if not m.is_file():
        return False, (f"no face model at {m}: get {FACE_MODEL} from github.com/opencv/opencv_zoo "
                       f"(models/face_detection_yunet) and put it there, or set NIVEULER_FACE_MODEL")
    if hashlib.sha256(m.read_bytes()).hexdigest() != FACE_MODEL_SHA256:
        return False, f"{m} is not the expected YuNet model (SHA-256 differs); niveuler will not load it: delete it and download the model again"
    return True, ""


_DETECTOR = None


def _detector():
    global _DETECTOR
    ok, why = faces_status()
    if not ok:
        raise FacesUnavailable(why)
    if _DETECTOR is None:
        import cv2
        try:                                   # OpenCV 5 prints a harmless backend warning on first use
            cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
        except AttributeError:
            pass
        _DETECTOR = cv2.FaceDetectorYN.create(str(_face_model_path()), "", (FACE_SIDE, FACE_SIDE), 0.8, 0.3, 50)
    return _DETECTOR


def _face_value(rgb: np.ndarray, content_px: int) -> float:
    """0 to 1 from the largest face's share of the picture area."""
    d = _detector()
    h, w = rgb.shape[:2]
    d.setInputSize((w, h))
    _, found = d.detect(np.ascontiguousarray(rgb[..., ::-1]))      # YuNet wants BGR
    if found is None or not len(found):
        return 0.0
    area = float(max(f[2] * f[3] for f in found))
    return float(np.clip(area / max(content_px, 1) / FACE_FULL, 0, 1))


def _colour_frames(path: Path, step: float) -> np.ndarray:
    """Colour frames every `step` seconds, letterboxed into FACE_SIDE x FACE_SIDE, for the face detector."""
    S = FACE_SIDE
    vf = (f"fps=1/{step:g},scale={S}:{S}:force_original_aspect_ratio=decrease:{_color.to709()},"
          f"pad={S}:{S}:(ow-iw)/2:(oh-ih)/2:color=black,format=rgb24")
    r = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-vf", vf, "-f", "rawvideo", "-"],
                capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"cannot read frames from {path.name}: {r.stderr.decode(errors='replace')[:160]}: check that the file plays")
    a = np.frombuffer(r.stdout, np.uint8)
    n = a.size // (S * S * 3)
    return a[: n * S * S * 3].reshape(n, S, S, 3)


def _key(path: Path, what: str) -> Path:
    st = path.stat()
    h = hashlib.sha256(f"{FORMAT}|{what}|{path.resolve()}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:32]
    return cache.root() / "scores" / f"{h}.json"


def _sharp(g: np.ndarray) -> float:
    lap = g[1:-1, 1:-1] * 4 - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    v = float(lap.var())
    return float(np.clip((np.log10(v + 1e-9) + 3.5) / 2.0, 0, 1))   # 3e-4 -> 0, 3e-2 -> 1


def _exposure(g: np.ndarray, valid: np.ndarray) -> float:
    px = g[valid] if valid.any() else g.ravel()
    mid = 1 - min(1.0, abs(float(np.median(px)) - 0.45) / 0.45)
    clipped = float(((px < 0.02) | (px > 0.98)).mean())
    return float(np.clip(mid - 1.5 * clipped, 0, 1))


def _frames(path: Path, step: float) -> np.ndarray:
    """Grey frames every `step` seconds, letterboxed into SIDE x SIDE (black padding is masked later)."""
    vf = (f"fps=1/{step:g},scale={SIDE}:{SIDE}:force_original_aspect_ratio=decrease:{_color.to709()},"
          f"pad={SIDE}:{SIDE}:(ow-iw)/2:(oh-ih)/2:color=black@0,format=gray")
    r = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-vf", vf, "-f", "rawvideo", "-"],
                capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"cannot read frames from {path.name}: {r.stderr.decode(errors='replace')[:160]}: check that the file plays")
    a = np.frombuffer(r.stdout, np.uint8)
    n = a.size // (SIDE * SIDE)
    return a[: n * SIDE * SIDE].reshape(n, SIDE, SIDE).astype(np.float32) / 255.0


def _content_mask(frames: np.ndarray) -> np.ndarray:
    """Where the picture is (not the letterbox): rows and columns that are not black in every frame."""
    lit = frames.max(0) > 0.02
    rows, cols = lit.any(1), lit.any(0)
    m = np.zeros_like(lit)
    if rows.any() and cols.any():
        r0, r1 = np.where(rows)[0][[0, -1]]
        c0, c1 = np.where(cols)[0][[0, -1]]
        m[r0:r1 + 1, c0:c1 + 1] = True
    return m


def clip(path, step: float = STEP, *, faces: bool = False) -> pd.DataFrame:
    """One row per `step` seconds of a clip: t_s, sharp, exposure, steady, (faces,) score."""
    path = Path(path).expanduser()
    if faces:
        _detector()                       # say what is missing before any decoding
    key = _key(path, f"clip{step}{'faces' if faces else ''}")
    if key.exists():
        return pd.DataFrame(json.loads(key.read_text(encoding="utf-8")))
    f = _frames(path, step)
    if not len(f):
        return pd.DataFrame(columns=["t_s", "sharp", "exposure", "steady", *(["faces"] if faces else []), "score"])
    col = _colour_frames(path, step) if faces else None
    mask = _content_mask(f)
    r0, c0 = (np.argmax(mask.any(1)), np.argmax(mask.any(0))) if mask.any() else (0, 0)
    h, w = (int(mask.any(1).sum()), int(mask.any(0).sum())) if mask.any() else f.shape[1:]
    crop = f[:, r0:r0 + h, c0:c0 + w]
    diffs = np.concatenate([[0.0], np.abs(np.diff(crop, axis=0)).mean((1, 2))])
    if len(diffs) > 1:
        diffs[0] = diffs[1]
    rows = []
    for i, g in enumerate(crop):
        sharp, expo = _sharp(g), _exposure(g, np.ones_like(g, bool))
        steady = float(np.exp(-diffs[i] / 0.06))
        score = WEIGHTS["sharp"] * sharp + WEIGHTS["exposure"] * expo + WEIGHTS["steady"] * steady
        row = {"t_s": round(i * step, 2), "sharp": round(sharp, 3), "exposure": round(expo, 3),
               "steady": round(steady, 3)}
        if col is not None:
            fv = _face_value(col[i], int(mask.sum() * (FACE_SIDE / SIDE) ** 2)) if i < len(col) else 0.0
            row["faces"] = round(fv, 3)
            score = (1 - FACE_WEIGHT) * score + FACE_WEIGHT * fv
        row["score"] = round(score, 3)
        rows.append(row)
    key.parent.mkdir(parents=True, exist_ok=True)
    key.write_text(json.dumps(rows), encoding="utf-8")
    return pd.DataFrame(rows)


def best_moment(path, seconds: float, *, step: float = STEP, avoid_edges: float = 0.3,
                faces: bool = False) -> tuple[float, float]:
    """(start_s, score): the start of the `seconds`-long stretch with the best mean score, keeping
    `avoid_edges` seconds clear of the clip's ends (camera start and stop wobble)."""
    s = clip(path, step, faces=faces)
    if s.empty:
        return 0.0, 0.0
    from ._probe import av_fields
    dur = av_fields(Path(path).expanduser())["dur_s"] or float(s.t_s.iloc[-1] + step)
    lo, hi = min(avoid_edges, max(0.0, dur - seconds)), max(0.0, dur - seconds - avoid_edges)
    if hi <= lo:
        return round(max(0.0, (dur - seconds) / 2), 3), float(s.score.mean())
    n = max(1, int(round(seconds / step)))
    best, best_t = -1.0, lo
    first = float(np.ceil(lo / step - 1e-9) * step)          # start on the sampling grid, so a window holds whole samples
    for t0 in (np.arange(first, hi + 1e-9, step) if first <= hi else [lo]):
        win = s[(s.t_s >= t0 - 1e-6) & (s.t_s < t0 + n * step - 1e-6)]
        if len(win) and float(win.score.mean()) > best:
            best, best_t = float(win.score.mean()), float(t0)
    return round(best_t, 3), round(best, 3)


def photo(path, *, faces: bool = False) -> dict:
    """sharp, exposure, (faces,) and score (steady counts as 1) of a still."""
    path = Path(path).expanduser()
    if faces:
        _detector()
    key = _key(path, "photo" + ("faces" if faces else ""))
    if key.exists():
        return json.loads(key.read_text(encoding="utf-8"))
    from PIL import Image

    from . import _decode
    a = _decode.image(path)
    im = Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).convert("L")
    im.thumbnail((SIDE, SIDE), Image.Resampling.BOX)
    g = np.asarray(im, np.float32) / 255.0
    sharp, expo = _sharp(g), _exposure(g, np.ones_like(g, bool))
    score = WEIGHTS["sharp"] * sharp + WEIGHTS["exposure"] * expo + WEIGHTS["steady"]
    out = {"sharp": round(sharp, 3), "exposure": round(expo, 3)}
    if faces:
        rgb = Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).convert("RGB")
        rgb.thumbnail((FACE_SIDE * 2, FACE_SIDE * 2), Image.Resampling.BOX)
        fv = _face_value(np.asarray(rgb), rgb.width * rgb.height)
        out["faces"] = round(fv, 3)
        score = (1 - FACE_WEIGHT) * score + FACE_WEIGHT * fv
    out["score"] = round(score, 3)
    key.parent.mkdir(parents=True, exist_ok=True)
    key.write_text(json.dumps(out), encoding="utf-8")
    return out

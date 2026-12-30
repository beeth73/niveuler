#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Reference frames (#5): take frames from a film at fixed times and compare them with stored ones by SSIM.

    python scripts/reference_frames.py refs/ --film film.mp4 --times 0.5 2 3.5 --update   # store, then look at them
    python scripts/reference_frames.py refs/ --film film.mp4                              # compare
    python scripts/reference_frames.py refs/ --update                                     # without --film, a small
                                                                                          # film from nl.example

Exit status 1 when a frame falls under the tolerance. SSIM is measured over 8 x 8 windows on each of red, green and
blue, and the worst channel counts, so a colour shift shows. Frames depend on the FFmpeg that made them: store and
compare on one machine, or widen --tolerance and say why.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

TOLERANCE = 0.98


def _means(x: np.ndarray, k: int) -> np.ndarray:
    """The mean of every k x k window."""
    s = np.pad(x, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    return (s[k:, k:] - s[:-k, k:] - s[k:, :-k] + s[:-k, :-k]) / (k * k)


def ssim(a: np.ndarray, b: np.ndarray, k: int = 8) -> float:
    """Structural similarity of two H x W x 3 pictures (0 to 255): 1 is identical; the worst channel counts."""
    if a.shape != b.shape:
        return 0.0
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    scores = []
    for ch in range(3):
        x, y = a[..., ch].astype(np.float64), b[..., ch].astype(np.float64)
        mx, my = _means(x, k), _means(y, k)
        vx, vy = _means(x * x, k) - mx * mx, _means(y * y, k) - my * my
        cov = _means(x * y, k) - mx * my
        m = ((2 * mx * my + c1) * (2 * cov + c2)) / ((mx * mx + my * my + c1) * (vx + vy + c2))
        scores.append(float(m.mean()))
    return min(scores)


def frame(film: Path, t: float, out: Path) -> np.ndarray:
    """The frame at t seconds, written to `out` and returned as an array."""
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-ss", f"{t:.3f}", "-i", str(film), "-frames:v", "1",
                    str(out)], check=True)
    if not out.is_file():
        raise SystemExit(f"{film.name} has no frame at {t:g} s")
    with Image.open(out) as im:
        return np.asarray(im.convert("RGB"))


def demo_film(folder: Path) -> Path:
    """Two stills and a title from niveuler\x27s own examples: nothing to download."""
    import niveuler as nl
    tl = nl.Timeline(size=(640, 360), fps=25).add(nl.example("photo"), seconds=2).add(nl.example("portrait"), seconds=2)
    tl.title("reference", at=0.5, seconds=1.5)
    out = folder / "demo.mp4"
    tl.plan(out).apply()
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("refs", type=Path, help="folder of stored frames")
    ap.add_argument("--film", type=Path, help="the film to check; without it, a small demo film is rendered")
    ap.add_argument("--times", type=float, nargs="+", help="seconds (with --update)")
    ap.add_argument("--tolerance", type=float, help=f"lowest SSIM that passes (default {TOLERANCE})")
    ap.add_argument("--update", action="store_true", help="store the frames instead of comparing")
    args = ap.parse_args(argv)
    index = args.refs / "frames.json"
    stored = json.loads(index.read_text(encoding="utf-8")) if index.is_file() else {}
    if not stored and not args.update:
        print(f"no stored frames in {args.refs}: run with --update first, and look at what it stores")
        return 1
    times = args.times or stored.get("times") or [0.5, 1.0, 3.0]
    if not args.update and args.times and args.times != stored["times"]:
        print("--times differ from the stored ones; use --update to change them")
        return 1
    tolerance = args.tolerance if args.tolerance is not None else stored.get("tolerance", TOLERANCE)
    failed = 0
    with tempfile.TemporaryDirectory() as tmp:
        film = args.film or demo_film(Path(tmp))
        if args.update:
            args.refs.mkdir(parents=True, exist_ok=True)
        for i, t in enumerate(times):
            name = f"frame{i:02d}.png"
            if args.update:
                frame(film, t, args.refs / name)
                print(f"stored {name} at {t:g} s")
                continue
            got = frame(film, t, Path(tmp) / name)
            with Image.open(args.refs / name) as im:
                score = ssim(np.asarray(im.convert("RGB")), got)
            ok = score >= tolerance
            failed += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {t:g} s: SSIM {score:.4f} (needs {tolerance:g})")
    if args.update:
        index.write_text(json.dumps({"times": times, "tolerance": tolerance}), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

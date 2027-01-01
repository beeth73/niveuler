# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Throwaway diagnostic: render the byte-for-byte test's cut many times under load, in one variant, and count
distinct films. Variants: base; matrix (scale converts the matrix only, not primaries/transfer); onethread
(filter graphs on one thread, so the scaler does not split frames into slices)."""
import hashlib
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path


def burn(stop):
    x = 0
    while not os.path.exists(stop):
        for _ in range(200000):
            x = (x * 7 + 3) % 1000003


def worker(args):
    wid, rounds, out, variant = args
    out = Path(out).resolve() / f"w{wid}"
    out.mkdir(parents=True, exist_ok=True)
    os.environ["NIVEULER_CACHE"] = str(out / "cache")
    os.environ["NIVEULER_CONFIG"] = str(out / "cfg")
    import niveuler as nl
    from niveuler import _color, _ff
    if variant == "matrix":
        _color.to709 = lambda: _color.MATRIX_709
    if variant == "onethread":
        real = _ff.run
        def run(cmd, **kw):
            cmd = list(cmd)
            if cmd and cmd[0] == "ffmpeg" and "-filter_complex" in cmd:
                cmd[1:1] = ["-filter_complex_threads", "1"]
            return real(cmd, **kw)
        _ff.run = run
    from PIL import Image
    Image.new("RGBA", (40, 40), (255, 0, 0, 200)).save(out / "dot.png")
    shas = []
    for r in range(rounds):
        tl = nl.Timeline(size=(320, 180), fps=25).song(nl.example("song")).add(nl.example("photo"), seconds=2)
        tl.add(nl.example("clip"), seconds=2).dissolve([1]).title("Same", at=0.5, seconds=1.5)
        tl.layer(out / "dot.png", 1, 2, x=([0, 2], [0.2, 0.8]), blend="screen")
        f = out / f"r{r}.mp4"
        tl.plan(f, overwrite=True).apply()
        shas.append(hashlib.sha256(f.read_bytes()).hexdigest()[:12])
    return shas


def main():
    out, variant, workers, rounds = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    Path(out).mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(workers + 4) as ex:
        stop = str(Path(out).resolve() / "stop")
        burners = [ex.submit(burn, stop) for _ in range(4)]       # a busy machine, as in the full suite
        shas = [s for ss in ex.map(worker, [(w, rounds, out, variant) for w in range(workers)]) for s in ss]
        Path(stop).touch()
        for b in burners:
            b.result()
    from collections import Counter
    c = Counter(shas)
    print(f"RESULT {variant}: {len(c)} distinct in {len(shas)}: {dict(c)}")


if __name__ == "__main__":
    main()

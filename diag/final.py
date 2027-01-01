# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Throwaway diagnostic: run the final join-and-encode of a cut many times on the very same pieces, under load,
with one part at a time on a single thread, and count the distinct videos each way gives."""
import hashlib
import os
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

VARIANTS = {
    "base": lambda c: c,
    "dec1": lambda c: _before(c, "-f", ["-threads", "1"]),
    "filt1": lambda c: c[:1] + ["-filter_complex_threads", "1"] + c[1:],
    "enc1": lambda c: c[:-1] + ["-threads", "1"] + c[-1:],
    "x264t1": lambda c: c[:-1] + ["-x264-params", "threads=1:lookahead-threads=1"] + c[-1:],
}


def _before(c, flag, extra):
    k = c.index(flag)                                   # the concat input: "-f concat -safe 0 -i pieces.txt"
    return c[:k] + extra + c[k:]


def burn(stop):
    x = 0
    while not os.path.exists(stop):
        for _ in range(200000):
            x = (x * 7 + 3) % 1000003


def video_md5(f):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-map", "0:v", "-f", "md5", "-"],
                       capture_output=True, text=True)
    return r.stdout.strip()[-12:]


def worker(args):
    wid, reps, out = args
    out = Path(out).resolve() / f"w{wid}"
    out.mkdir(parents=True, exist_ok=True)
    os.environ["NIVEULER_CACHE"] = str(out / "cache")
    os.environ["NIVEULER_CONFIG"] = str(out / "cfg")
    import niveuler as nl
    import niveuler._render as T
    from niveuler import _ff
    T.ONE_GRAPH, T.PIECE = 3, 3
    real = _ff.run
    got = defaultdict(list)

    def run(cmd, **kw):
        cmd = list(cmd)
        if cmd and cmd[0] == "ffmpeg" and "concat" in cmd and any(str(x).endswith("pieces.txt") for x in cmd):
            for name, change in VARIANTS.items():
                for k in range(reps):
                    f = out / f"{name}-{k}{Path(cmd[-1]).suffix}"
                    c = change(cmd[:-1] + [str(f)])
                    r = real(c, **kw)
                    got[name].append(video_md5(f) if r.returncode == 0 else f"error {r.returncode}")
        return real(cmd, **kw)
    _ff.run = run
    tl = nl.Timeline(size=(96, 54), fps=25)
    for k in range(6):
        if k % 3 == 2:
            tl.add(nl.example("clip"), start=0.1 * k, seconds=0.4 + 0.04 * k)
        else:
            tl.add(nl.example("photo" if k % 2 else "portrait"), seconds=0.4 + 0.04 * k)
    tl.plan(out / "film.mp4", overwrite=True).apply()
    return dict(got)


def main():
    out, workers, reps = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    Path(out).mkdir(parents=True, exist_ok=True)
    stop = str(Path(out).resolve() / "stop")
    with ProcessPoolExecutor(workers + 4) as ex:
        burners = [ex.submit(burn, stop) for _ in range(4)]
        results = list(ex.map(worker, [(w, reps, out) for w in range(workers)]))
        Path(stop).touch()
        for b in burners:
            b.result()
    for name in VARIANTS:
        per = [Counter(r.get(name, [])) for r in results]
        print(f"RESULT {name:7s}: distinct within each worker {[len(c) for c in per]}  {[dict(c) for c in per]}")


if __name__ == "__main__":
    main()

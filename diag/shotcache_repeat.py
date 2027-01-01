# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Diagnostic (throwaway branch, not for main): render test_shotcache014's cut many times and record which layer varies.

Each worker renders the cut with the shot cache on (the cache cleared first, so every piece is made) and off, and
records a hash of each piece, of the final file and of its decoded video and audio, frame by frame. Workers run at
once, as pytest -n auto does, since the difference was only ever seen under load.

    python diag/shotcache_repeat.py OUT_DIR [workers] [rounds]
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def framemd5(p: Path, stream: str) -> list[str]:
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-map", f"0:{stream}", "-f", "framemd5", "-"],
                       capture_output=True, text=True, check=True)
    return [ln for ln in r.stdout.splitlines() if ln and not ln.startswith("#")]


def worker(args):
    wid, rounds, out = args
    out = Path(out).resolve() / f"w{wid}"          # a full path: a relative NIVEULER_CACHE breaks the join (found here)
    out.mkdir(parents=True, exist_ok=True)
    os.environ["NIVEULER_CACHE"] = str(out / "cache")
    import niveuler as nl
    import niveuler._render as T
    from niveuler import _shotcache
    T.ONE_GRAPH, T.PIECE = 3, 3                      # as the test: every shot is its own piece
    from niveuler import _ff
    _ff.explain = lambda what, err, tail=0: f"{what}\n--- full stderr ---\n{err}"   # the whole stderr

    def cut():
        tl = nl.Timeline(size=(96, 54), fps=25)
        for k in range(6):
            if k % 3 == 2:
                tl.add(nl.example("clip"), start=0.1 * k, seconds=0.4 + 0.04 * k)
            else:
                tl.add(nl.example("photo" if k % 2 else "portrait"), seconds=0.4 + 0.04 * k)
        tl.replace(3, nl.example("portrait"), seconds=0.52)
        return tl

    rows = []
    for r in range(rounds):
        for mode in ("cache", "fresh"):
            shutil.rmtree(_shotcache.folder(), ignore_errors=True)
            nl.set_theme(shot_cache=(mode == "cache"))
            f = out / f"r{r}_{mode}.mp4"
            tl = cut()
            tl.plan(f, overwrite=True).apply()
            row = {"worker": wid, "round": r, "mode": mode, "file": sha(f)}
            if mode == "cache":
                row["pieces"] = {p.name[:12]: hashlib.sha256("\n".join(framemd5(p, "v")).encode()).hexdigest()[:16]
                                for p in sorted(_shotcache.folder().glob("*.mkv"))}   # decoded: MKV writes a random ID
            v, a = framemd5(f, "v"), framemd5(f, "a")
            row["video"] = hashlib.sha256("\n".join(v).encode()).hexdigest()[:16]
            row["audio"] = hashlib.sha256("\n".join(a).encode()).hexdigest()[:16]
            (out / f"r{r}_{mode}.v.txt").write_text("\n".join(v), encoding="utf-8")
            (out / f"r{r}_{mode}.a.txt").write_text("\n".join(a), encoding="utf-8")
            rows.append(row)
    return rows


def main():
    out, workers, rounds = Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 4, \
        int(sys.argv[3]) if len(sys.argv) > 3 else 8
    out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(workers) as ex:
        rows = [row for rs in ex.map(worker, [(w, rounds, str(out)) for w in range(workers)]) for row in rs]
    (out / "rows.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout.splitlines()[0])
    for key in ("file", "video", "audio"):
        for mode in ("cache", "fresh"):
            vals = [r[key] for r in rows if r["mode"] == mode]
            print(f"{key:5} {mode:5}: {len(set(vals))} distinct in {len(vals)}  {sorted(set(vals))}")
        both = {r[key] for r in rows}
        print(f"{key:5} both : {len(both)} distinct")
    for w in sorted({r["worker"] for r in rows}):               # piece names are fingerprints: compare within a worker
        mine = [r["pieces"] for r in rows if r["worker"] == w and "pieces" in r]
        for n in sorted(mine[0]):
            vals = [m.get(n) for m in mine]
            if len(set(vals)) > 1:
                print(f"worker {w} piece {n}: {len(set(vals))} distinct in {len(vals)}")
        print(f"worker {w}: {len(mine[0])} pieces, same names every round: {all(set(m) == set(mine[0]) for m in mine)}")


if __name__ == "__main__":
    main()

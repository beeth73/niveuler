# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The shot cache (0.1.4): a long cut's lossless pieces kept between renders, so after an edit only the pieces whose
shots changed are rendered again.

A long cut is rendered in FFV1 pieces that are joined and encoded once (_render.plan). Each piece is decided by
one FFmpeg command, so its fingerprint is that command with every input file replaced by what identifies it (its
resolved path, size, modification time and a hash of its first and last megabyte), plus the FFmpeg build and FORMAT.
Everything that decides a piece's pixels is in the command: the shots' starts and lengths, the stills, LUT files
(named by their content's hash), the fit and its focus, the frame, the frame rate, dissolves inside the piece,
still motion and trimmed borders. Nothing is left to a hand-kept list of fields that a new option could slip past.
The command is written relative to the piece's first shot, so a piece that moves in the cut is found again.

The pieces are lossless and the join and the encode are the same either way, so a film made from cached pieces is
byte for byte the film made without them. Measured on a 16 GB laptop with a 30-shot cut of 1-second shots (the
example photos and clips, 5 pieces), other work running beside it, so the totals wander by a second or two:

    1280x720           pieces made   whole render (apply)
    no cache           3.0 - 3.5 s   10.8 - 12.3 s
    nothing changed    0 s            7.1 - 7.6 s
    one shot replaced  1.2 - 1.6 s    9.1 s          (18 of 30 shots from the cache)
    320x180: pieces 0.7 s, 0 s, 0.2 s; whole render 2.9 - 3.0 s, 1.9 s, 2.0 s

The encode of the finished film and its check cannot be cached; they are the film.

Turn it off with `nl.set_theme(shot_cache=False)`. The cache keeps at most NIVEULER_SHOT_CACHE_GB (8 by default)
and forgets the pieces used least recently first, but none used or written in the last few minutes.
"""
from __future__ import annotations

import functools
import hashlib
import os
import stat
import subprocess
import time
from collections.abc import Iterable
from pathlib import Path

from . import cache

FORMAT = 1                 # bump when the way pieces are made changes in a way the command does not show
LIMIT_GB = 8.0             # NIVEULER_SHOT_CACHE_GB overrides it
GRACE_S = 15 * 60          # a piece this fresh may be one another render has just found and not yet read
EDGE = 1 << 20             # bytes hashed at each end of an input file


def folder() -> Path:
    """Where pieces are kept: shots/ under niveuler's cache root."""
    return cache.root() / "shots"


def limit() -> int:
    """The most the shot cache may hold, in bytes."""
    env = os.environ.get("NIVEULER_SHOT_CACHE_GB")
    try:
        gb = float(env) if env else LIMIT_GB
    except ValueError:
        gb = LIMIT_GB
    return int(max(0.0, gb) * 1e9)


@functools.lru_cache(maxsize=1)
def _ffmpeg_build() -> str:
    """FFmpeg's whole version line: a new build may scale or encode a hair differently, so its pieces are not reused."""
    try:
        r = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, timeout=20, encoding="utf-8",
                           errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    return (r.stdout.splitlines() or ["unknown"])[0]


def _identity(path: str) -> str:
    """A file as niveuler recognises it: resolved path, size, modification time and a hash of its first and last
    megabyte. A coarse filesystem clock can leave the time unchanged after a same-size edit, and reading both ends
    is still cheap for a long clip (audit, 0.1.4)."""
    p = Path(path).resolve()
    try:
        st = p.stat()
        h = hashlib.sha256()
        if stat.S_ISREG(st.st_mode):
            with p.open("rb") as f:
                h.update(f.read(EDGE))
                f.seek(max(0, st.st_size - EDGE))
                h.update(f.read(EDGE))
    except OSError:
        return f"{p}|missing"
    return f"{p}|{st.st_size}|{st.st_mtime_ns}|{h.hexdigest()[:16]}"


def fingerprint(inputs: list[str], graph: list[str], settings: list[str]) -> str:
    """The fingerprint of one piece: its FFmpeg inputs (files by identity), its filter graph, the output settings,
    the FFmpeg build and FORMAT."""
    parts = [f"niveuler shot cache {FORMAT}", _ffmpeg_build()]
    after_i = False
    for a in inputs:
        parts.append(_identity(a) if after_i else a)
        after_i = a == "-i"
    parts += graph + settings
    return hashlib.sha256("\n".join(parts).encode("utf-8", "surrogateescape")).hexdigest()[:32]


def find(key: str) -> Path | None:
    """The kept piece with this fingerprint, marked as just used, or None."""
    p = folder() / f"{key}.mkv"
    try:
        if p.stat().st_size > 0:
            os.utime(p)                        # least recently used goes first when the cache is full
            return p
    except OSError:
        pass
    return None


def slot(key: str) -> tuple[Path, Path]:
    """Where a new piece is written (a unique temporary name beside it) and its final name. The piece is renamed
    into place only once FFmpeg has finished, so a render that stops half way never leaves a broken piece to reuse,
    and two renders writing the same piece both end with a whole one."""
    from .config import new_temp
    d = folder()
    d.mkdir(parents=True, exist_ok=True)
    return new_temp(d, f".{key}.", ".part.mkv"), d / f"{key}.mkv"


def keep(tmp: Path, final: Path) -> Path:
    """Rename a finished piece into place. The cache is trimmed once the film is made (trim), never during a
    render, so no piece this render still has to read is forgotten under it."""
    os.replace(tmp, final)
    return final


def trim(keep: Iterable[Path] = ()) -> int:
    """Forget the least recently used pieces until the cache is under its limit; returns the bytes freed. The pieces
    in `keep` (the film just made from them) stay even when they alone are over the limit, and so do pieces used or
    written in the last GRACE_S seconds, which another render may be about to read (audit, 0.1.4). A limit of 0
    means keep nothing, so there is no grace then."""
    d = folder()
    kept = {Path(k) for k in keep}
    files = []
    for f in d.glob("*.mkv") if d.is_dir() else []:
        try:
            st = f.stat()
        except OSError:
            continue
        files.append((st.st_mtime, st.st_size, f))
    total, cap, freed = sum(s for _, s, _ in files), limit(), 0
    fresh = time.time() - GRACE_S if cap else float("inf")
    for used, size, f in sorted(files, key=lambda t: t[0]):
        if total <= cap or used > fresh:     # oldest first, so every piece after a fresh one is fresh too
            break
        if f in kept or f.name.startswith("."):   # a piece being written by another render is left to it
            continue
        try:
            f.unlink()
            total -= size
            freed += size
        except OSError:
            pass
    return freed


def boundary(name: str, start: float, seconds: float, still: bool, every: int) -> bool:
    """Whether a piece may end after this shot: decided by the shot alone (about one shot in `every`), so inserting
    or removing a shot moves only the boundaries next to it and the pieces after it are found in the cache again.
    Fixed counts would shift every later piece by one shot."""
    h = hashlib.sha256(f"{name}|{start:.4f}|{seconds:.4f}|{still}".encode("utf-8", "surrogateescape")).digest()
    return int.from_bytes(h[:4], "big") % max(1, every) == 0

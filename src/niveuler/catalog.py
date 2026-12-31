# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Turn a media folder into a pandas DataFrame with one row per file.

    >>> lib = scan("~/Movies/MyYear/media")
    >>> lib[lib.kind == "photo"].sort_values("taken_at")

The folder is only read (decision D2). The table is cached as JSON in niveuler's cache, and a
rescan rehashes only files whose size or modification time changed (decisions D3, D4).
"""
from __future__ import annotations

import hashlib
import json
import os
import warnings
from pathlib import Path

import pandas as pd

from . import _probe, cache, plan
from ._progress import progress

# What a person reads first leads (0.1.2): with the 64-character hash first, pandas showed `print(lib)` as a
# column of hashes (and pandas shows both ends of a wide table, so the hash sits in the middle), "..." and "error", which told a newcomer nothing.
COLUMNS = [
    "path", "kind", "taken_at", "w", "h", "dur_s", "fps", "id", "mtime", "orientation", "vcodec",
    "acodec", "sample_rate", "channels", "timecode", "reel", "camera", "ext", "bytes", "error",
]
_CACHE_NAME = "catalog.json"
_FORMAT = 2  # bump when the cached record layout changes; old caches are then ignored (2: timecode, reel, camera)


def sha256(path: Path, chunk: int = 1 << 20) -> str:
    """The SHA-256 of a file's contents, read in 1 MiB pieces: a file's id in the media table."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def _walk(folder: Path):
    """Every regular file under folder, skipping hidden files and folders (.DS_Store, .git, ...)."""
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for name in sorted(filenames):
            if not name.startswith("."):
                p = Path(dirpath) / name
                if p.is_file() and not p.is_symlink():
                    yield p


def _load_cache(path: Path) -> dict[str, dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    if data.get("format") != _FORMAT:
        return {}
    return {r["path"]: r for r in data.get("records", [])}


def _describe(p: Path, kind: str, probe: bool) -> dict:
    """Media fields for one file. Errors are recorded in the row, never raised."""
    try:
        if kind == "photo":
            return _probe.photo_fields(p)
        if kind in ("video", "audio") and probe:
            return _probe.av_fields(p)
    except Exception as e:  # a corrupt or unsupported file must not stop the scan
        return {"error": f"{type(e).__name__}: {e}"[:300]}
    return {}


def scan(folder: str | os.PathLike, *, probe: bool = True, rehash: bool = False) -> pd.DataFrame:
    """Scan a folder into the media table.

    probe:  read width, height, duration and so on with ffprobe (video and audio).
    rehash: ignore the cache and hash every file again.

    Returns a DataFrame with COLUMNS. `path` is relative to the folder, with forward slashes.
    The folder's absolute path is in `df.attrs["root"]`.
    """
    folder = Path(folder).expanduser().resolve()
    if not folder.exists():
        raise FileNotFoundError(f"{folder} is not a folder here: nothing by that name")
    if not folder.is_dir():
        raise NotADirectoryError(f"{folder} is not a folder: give the folder that holds the files")
    cdir = cache.folder_dir(folder, create=False)
    if cache.inside(cdir, folder):
        raise RuntimeError(f"niveuler's cache ({cdir}) is inside the folder being scanned; "
                           "set NIVEULER_CACHE to somewhere else")
    cdir.mkdir(parents=True, exist_ok=True)
    plan.protect(folder)  # a scanned folder holds originals: no niveuler plan may write into it (D13)
    if probe and not _probe.have_ffprobe():
        warnings.warn("ffprobe not found: video and audio rows will have no size or duration", stacklevel=2)
        probe = False

    old = {} if rehash else _load_cache(cdir / _CACHE_NAME)
    rows = []
    files = list(_walk(folder))
    for p in progress(files, total=len(files), desc=f"scan {folder.name}"):
        rel = p.relative_to(folder).as_posix()
        st = p.stat()
        prev = old.get(rel)
        if prev and prev["bytes"] == st.st_size and prev["mtime_ns"] == st.st_mtime_ns and \
                (prev.get("probed", False) or not probe):
            rows.append(prev)
            continue
        kind = _probe.kind_of(p, probe=probe)
        row = {"path": rel, "kind": kind, "ext": p.suffix.lower(), "bytes": st.st_size,
               "mtime_ns": st.st_mtime_ns, "id": sha256(p), "probed": probe}
        row.update(_describe(p, kind, probe))
        rows.append(row)

    from . import config
    # never leave half a cache under the real name, and never share a temporary name with another scan
    config.write_text_atomic(cdir / _CACHE_NAME, json.dumps({"format": _FORMAT, "root": str(folder), "records": rows}))
    return _frame(rows, folder)


def _frame(rows: list[dict], folder: Path) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    for c in COLUMNS:
        if c not in df.columns:
            df[c] = None
    if len(df):
        df["mtime"] = pd.to_datetime(df["mtime_ns"], unit="ns", utc=True)
        df["taken_at"] = pd.to_datetime(df["taken_at"], errors="coerce", format="ISO8601")
    df = df[COLUMNS].astype({"bytes": "int64"}) if len(df) else df[COLUMNS]
    for c in ("w", "h", "orientation", "sample_rate", "channels"):
        df[c] = df[c].astype("Int64")
    for c in ("fps", "dur_s"):
        df[c] = df[c].astype("float64")
    df.attrs["root"] = str(folder)
    return df.reset_index(drop=True)


def absolute(df: pd.DataFrame, row) -> Path:
    """Absolute path of a row (a Series or an index label) from a scanned table."""
    if not isinstance(row, pd.Series):
        row = df.loc[row]
    return Path(df.attrs["root"]) / row["path"]

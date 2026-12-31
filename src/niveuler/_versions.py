# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Versions of a cut with their lineage (0.1.4): Timeline.save_version, Timeline.versions and Timeline.version.

Each version is a timeline file named like an editor names them, trip_v013_2026-12-29.json, and records the
version it was made from. So "what changed since the one the producer saw" is one call, and an edit never
overwrites the cut it came from.
"""
from __future__ import annotations

import datetime as _dt
import re
from pathlib import Path

import pandas as pd

from .result import Result

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
FILE = re.compile(r"(?P<name>.+)_v(?P<n>\d{3,})_(?P<date>\d{4}-\d{2}-\d{2})\.json")


def _check_name(name: str) -> str:
    if not isinstance(name, str) or not NAME.fullmatch(name) or "_v" in name:
        raise ValueError("a version name is 1 to 64 letters, digits, dots, dashes or underscores, starting with a "
                         f"letter or digit, without \"_v\" (that marks the number), not {name!r}")
    return name


def found(folder, name: str | None = None) -> list[tuple[str, int, Path]]:
    """(name, number, path) of every version file in `folder`, oldest first; of one name when given."""
    out = []
    for p in Path(folder).expanduser().glob("*_v*_*.json"):
        m = FILE.fullmatch(p.name)
        if m and (name is None or m["name"] == name):
            out.append((m["name"], int(m["n"]), p))
    return sorted(out, key=lambda r: (r[0], r[1]))


def save(tl, folder, name: str | None = None) -> Path:
    """Write `tl` as the next version of `name` in `folder` and remember it as the parent of the next."""
    lin = dict(tl.lineage or {})
    name = _check_name(name if name is not None else lin.get("name") or "cut")
    folder = Path(folder).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    have = found(folder, name)
    n = (have[-1][1] if have else 0) + 1
    path = folder / f"{name}_v{n:03d}_{_dt.date.today().isoformat()}.json"
    parent = lin.get("file") if lin.get("name") == name else None
    tl.lineage = {"name": name, "version": n, "file": path.name, "parent": parent,
                  "saved": _dt.datetime.now().isoformat(timespec="seconds")}
    try:
        tl.save(path)
    except BaseException:
        tl.lineage = lin or None
        raise
    return path


def load(cls, folder, name: str, version: int | None = None):
    have = found(folder, _check_name(name))
    if not have:
        raise FileNotFoundError(f"no versions of {name!r} in {folder}: save one first, or check the folder")
    if version is None:
        return cls.load(have[-1][2])
    for _, n, p in have:
        if n == version:
            return cls.load(p)
    raise FileNotFoundError(f"{name!r} has versions {', '.join(str(n) for _, n, _ in have)}, not {version}: ask for one of those")


class Versions(Result):
    """Every version of the cuts in a folder: number, file, the version it came from, when, shots and length."""

    kind = "versions"

    def __init__(self, folder, name: str | None = None):
        import json
        rows = []
        for nm, n, p in found(folder, name):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                lin = d.get("lineage") or {}
                shots, secs = len(d.get("shots", [])), float(d.get("duration_s") or 0.0)
            except (OSError, ValueError, AttributeError):
                lin, shots, secs = {}, None, None
            rows.append({"name": nm, "version": n, "file": p.name, "parent": lin.get("parent"),
                         "saved": lin.get("saved"), "shots": shots, "seconds": secs})
        self.folder = str(folder)
        self.table = pd.DataFrame(rows, columns=["name", "version", "file", "parent", "saved", "shots", "seconds"])

    def __str__(self) -> str:
        if self.table.empty:
            return f"no versions in {Path(self.folder).name}"
        lines = []
        for r in self.table.itertuples():
            came = f" from {r.parent}" if isinstance(r.parent, str) else ""
            size = f"{r.shots} shots, {r.seconds:.1f} s" if r.shots is not None else "unreadable"
            lines.append(f"  {r.file}: {size}{came}")
        return f"{len(self.table)} version(s)\n" + "\n".join(lines)

    def _fields(self) -> dict:
        return {"folder": Path(self.folder).name, "versions": self.table.to_dict(orient="records")}

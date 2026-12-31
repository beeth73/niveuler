# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""A written record of a cut: which files, which parts, where on the timeline, and what came out.

    >>> m = Manifest("v1")
    >>> m.add_shot(lib.loc[12], at_s=24.0, in_s=0.0, out_s=2.6, note="5.01 KM selfie")
    >>> m.add_output("out/gene_ig.mp4", preset="instagram")
    >>> m.save("cuts/v1.json")
    >>> Manifest.load("cuts/v1.json").verify()      # [] when every output is unchanged
    >>> diff(Manifest.load("cuts/v37.json"), m)      # what changed between versions

Shots point at files by content hash (`file_id`), so renaming or moving a file does not break a
cut. `resolve(lib)` finds each shot's current path in a fresh scan. The fields map onto
OpenTimelineIO clips (source, in point, out point, record start) for a later export (decision D5).
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .catalog import sha256
from .result import Result

FORMAT = 1


@dataclass
class Shot:
    file_id: str
    path: str                  # where the file was when the cut was made (a hint; file_id is the truth)
    at_s: float                # where the shot starts on the film's timeline
    in_s: float = 0.0          # start within the source (0 for a still)
    out_s: float | None = None  # end within the source; for a still, the hold length
    track: str = "picture"     # "picture", "sound", or "layer" (a picture over the cut, with its settings; 0.1.4)
    recipe: dict = field(default_factory=dict)  # grade, framing, effect: whatever made the shot
    note: str = ""

    @property
    def length_s(self) -> float | None:
        return None if self.out_s is None else self.out_s - self.in_s


@dataclass
class Output:
    path: str
    sha256: str
    bytes: int
    preset: str = ""
    made_at: str = ""


@dataclass(repr=False)
class Manifest(Result):
    """A cut: its shots (by file fingerprint) and its outputs (with checksums)."""
    name: str
    shots: list[Shot] = field(default_factory=list)
    outputs: list[Output] = field(default_factory=list)
    notes: str = ""
    accepted: list[dict] = field(default_factory=list)    # notes accepted with a reason (tl.accept, 0.1.4)
    altered: list[str] = field(default_factory=list)      # every way the cut changes what was filmed (0.1.4)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))
    restorations: list[dict] = field(default_factory=list)  # what was done to old files (nl.archive, 0.1.5)
    consent: list[dict] = field(default_factory=list)       # who in the cut agreed (nl.consent, 0.1.5)
    vow: dict = field(default_factory=dict)                 # the cut's vow, checked when the record was made (0.1.5)
    masks: list[dict] = field(default_factory=list)         # what made each mask in the cut (nl.masks.record, 0.1.5)

    def add_shot(self, row, *, at_s: float, in_s: float = 0.0, out_s: float | None = None,
                 track: str = "picture", recipe: dict | None = None, note: str = "") -> Shot:
        """Add a shot from a media-table row (a pandas Series with `id` and `path`) or a dict."""
        s = Shot(file_id=row["id"], path=row["path"], at_s=float(at_s), in_s=float(in_s),
                 out_s=None if out_s is None else float(out_s), track=track, recipe=dict(recipe or {}), note=note)
        self.shots.append(s)
        return s

    def add_restoration(self, record) -> dict:
        """Write what was done to an old file into the manifest: a record from `nl.archive.restoration`."""
        entry = record.to_dict()
        entry = {k: entry[k] for k in ("original", "restored", "done")}
        self.restorations.append(entry)
        return entry

    def add_output(self, path: str | os.PathLike, *, preset: str = "") -> Output:
        """Record a rendered file with its checksum. Replaces an earlier record of the same path."""
        p = Path(path)
        o = Output(path=str(p), sha256=sha256(p), bytes=p.stat().st_size, preset=preset,
                   made_at=datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"))
        self.outputs = [x for x in self.outputs if x.path != o.path] + [o]
        return o

    def verify(self, allowed=None) -> list[str]:
        """Re-hash every recorded output. Returns one line per output that is missing or changed.

        `allowed(path) -> (ok, why)` limits which files may be read at all (agent tools pass
        config.allowed_for_agents). A refused path is reported as "not checked" without looking at it, so
        the answer says nothing about whether it exists (review finding 4). Only regular files are read,
        and a size that differs from the record counts as changed before any hashing."""
        problems = []
        for o in self.outputs:
            p = Path(o.path)
            if allowed is not None and not allowed(p)[0]:
                problems.append(f"{o.path}: not checked (outside the folders that may be read)")
                continue
            if not p.exists():
                problems.append(f"{o.path}: missing")
            elif not p.is_file():
                problems.append(f"{o.path}: not checked (not a regular file)")
            elif p.stat().st_size != o.bytes or sha256(p) != o.sha256:
                problems.append(f"{o.path}: changed since it was recorded")
        return problems

    def resolve(self, lib: pd.DataFrame) -> pd.DataFrame:
        """Each shot with the file's current path in a scanned table, found by content hash.

        Columns: the shot's fields plus `now_path` (None if the file is no longer in the folder)
        and `moved` (True if it is there under a different path).
        """
        where = dict(zip(lib["id"], lib["path"]))
        df = self.table()
        df["now_path"] = df.file_id.map(where)
        df["moved"] = df.now_path.notna() & (df.now_path != df.path)
        return df

    def table(self) -> pd.DataFrame:
        """The recorded shots as a DataFrame, one row per shot."""
        cols = list(Shot.__dataclass_fields__)
        return pd.DataFrame([asdict(s) for s in self.shots], columns=cols)

    kind = "manifest"

    def __str__(self) -> str:
        pic = [s for s in self.shots if s.track == "picture"]
        end = max((s.at_s + (s.length_s or 0) for s in self.shots), default=0.0)
        lines = [f"cut {self.name}: {len(pic)} picture shots, {len(self.shots) - len(pic)} sound, "
                 f"{end:.1f} s, {len(self.outputs)} output(s)"]
        lines += [f"  output {Path(o.path).name}  sha256 {o.sha256[:12]}  {o.bytes / 1e6:.1f} MB" for o in self.outputs]
        return "\n".join(lines)

    def _fields(self) -> dict:
        return self._data()

    def to_dict(self) -> dict:
        """The manifest as saved on disk (no summary line, so save/load round-trips exactly)."""
        return self._data()

    def _data(self) -> dict:
        return {"kind": "manifest", "format": FORMAT, "name": self.name, "created_at": self.created_at, "notes": self.notes,
                "shots": [asdict(s) for s in self.shots], "outputs": [asdict(o) for o in self.outputs],
                **({"accepted": self.accepted} if self.accepted else {}),
                **({"altered": self.altered} if self.altered else {}),
                **({"restorations": self.restorations} if self.restorations else {}),
                **({"consent": self.consent} if self.consent else {}),
                **({"vow": self.vow} if self.vow else {}),
                **({"masks": self.masks} if self.masks else {})}

    def save(self, path: str | os.PathLike, *, overwrite: bool = False) -> Path:
        """Write the manifest. Never inside a folder of originals; replaces an earlier manifest, any other
        existing file only with overwrite=True."""
        from . import config
        from .plan import check_write, json_with
        p = check_write(path, overwrite=overwrite, ours=json_with("format", "outputs"))
        config.write_text_atomic(p, json.dumps(self.to_dict(), indent=1, ensure_ascii=False))
        return p

    @classmethod
    def load(cls, path: str | os.PathLike) -> Manifest:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        if d.get("format") != FORMAT:
            raise ValueError(f"{path}: manifest format {d.get('format')!r}, this niveuler reads {FORMAT}: open it with the niveuler that wrote it, or make it again with tl.manifest()")
        return cls(name=d["name"], created_at=d.get("created_at", ""), notes=d.get("notes", ""),
                   shots=[Shot(**s) for s in d["shots"]], outputs=[Output(**o) for o in d["outputs"]],
                   accepted=[dict(r) for r in d.get("accepted", []) if isinstance(r, dict)][:500],
                   altered=[str(a)[:300] for a in d.get("altered", []) if isinstance(a, str)][:200],
                   restorations=[dict(r) for r in d.get("restorations", []) if isinstance(r, dict)][:200],
                   consent=[dict(r) for r in d.get("consent", []) if isinstance(r, dict)][:500],
                   vow=_vow_record(d.get("vow")), masks=_mask_records(d.get("masks")))


def diff(a: Manifest, b: Manifest) -> pd.DataFrame:
    """What changed from cut a to cut b, one row per change: change, file_id, path, detail.

    Shots are matched by file (and track). A file used several times is matched in timeline order.
    """
    def keyed(m):
        out = {}
        for s in sorted(m.shots, key=lambda s: s.at_s):
            k = (s.track, s.file_id)
            n = sum(1 for x in out if x[:2] == k)
            out[k + (n,)] = s
        return out

    ka, kb = keyed(a), keyed(b)
    rows = []
    for k in sorted(kb.keys() - ka.keys(), key=lambda k: kb[k].at_s):
        s = kb[k]
        rows.append(("added", s.file_id, s.path, f"at {s.at_s:.2f} s"))
    for k in sorted(ka.keys() - kb.keys(), key=lambda k: ka[k].at_s):
        s = ka[k]
        rows.append(("removed", s.file_id, s.path, f"was at {s.at_s:.2f} s"))
    for k in sorted(ka.keys() & kb.keys(), key=lambda k: kb[k].at_s):
        x, y = ka[k], kb[k]
        bits = []
        if abs(x.at_s - y.at_s) > 1e-3:
            bits.append(f"moved {x.at_s:.2f} -> {y.at_s:.2f} s")
        if x.length_s != y.length_s and x.length_s is not None and y.length_s is not None:
            bits.append(f"length {x.length_s:.2f} -> {y.length_s:.2f} s")
        if x.recipe != y.recipe:
            bits.append("recipe changed")
        if bits:
            rows.append(("changed", y.file_id, y.path, "; ".join(bits)))
    return pd.DataFrame(rows, columns=["change", "file_id", "path", "detail"])


def _vow_record(raw) -> dict:
    """A saved vow record, bounded: its rules and each one kept or broken, with the reason given."""
    if not isinstance(raw, dict) or not isinstance(raw.get("rows"), list):
        return {}
    rows = [{"rule": str(r.get("rule", ""))[:200], "kept": bool(r.get("kept")), "found": str(r.get("found", ""))[:500],
             "reason": str(r.get("reason", ""))[:500]} for r in raw["rows"][:100] if isinstance(r, dict)]
    return {"kept": all(r["kept"] for r in rows), "rows": rows}


def _mask_records(raw) -> list[dict]:
    """Saved mask records, bounded: at most 500, each at most 4000 characters as JSON."""
    if not isinstance(raw, list):
        return []
    return [dict(r) for r in raw[:500] if isinstance(r, dict) and len(json.dumps(r)) <= 4100]

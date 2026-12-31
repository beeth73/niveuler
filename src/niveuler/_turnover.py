# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Turnovers (#17): what a colourist or a sound editor is handed. Each shot's source with handles, a list that
says which piece is which, and the changes against the list of an earlier turnover."""
from __future__ import annotations

import csv
import io
import os
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import _ff, _probe, config
from .plan import Plan, Step

if TYPE_CHECKING:
    from .timeline import Timeline

KINDS = ("color", "sound")
CODECS = {"ffv1": (".mkv", ["-c:v", "ffv1"]), "prores": (".mov", ["-c:v", "prores_ks", "-profile:v", "3"])}
COLUMNS = ("id", "shot", "file", "source", "source_in_s", "source_out_s", "handle_in_s", "handle_out_s",
           "record_in_s", "seconds")


def pieces(shots: list[Any], durations: list[float | None], handles_s: float) -> list[dict[str, Any]]:
    """Which stretch of each source to hand over, as rows with the columns of the turnover list.

    - `shots`: the cut's shots, in order.
    - `durations`: each source's length in seconds, None for a still.
    - `handles_s`: seconds wanted before and after, given as far as the clip has them.
    """
    rows: list[dict[str, Any]] = []
    record = 0.0
    for n, (s, dur) in enumerate(zip(shots, durations, strict=True), 1):
        row: dict[str, Any] = {"id": s.id, "shot": n, "file": "", "source": Path(s.source).name,
                               "record_in_s": round(record, 3), "seconds": round(float(s.seconds), 3)}
        if s.still or dur is None:
            row.update(source_in_s=0.0, source_out_s=0.0, handle_in_s=0.0, handle_out_s=0.0)
        else:
            used = 0.04 if s.freeze else float(s.seconds) * float(s.speed)
            end = min(float(dur), float(s.start) + used)
            a, b = max(0.0, float(s.start) - handles_s), min(float(dur), end + handles_s)
            row.update(source_in_s=round(a, 3), source_out_s=round(b, 3), handle_in_s=round(float(s.start) - a, 3),
                       handle_out_s=round(b - end, 3))
        record += float(s.seconds)
        rows.append(row)
    return rows


def changes(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What changed between two turnover lists, shot by shot (matched by id): "added", "removed", "moved" (another
    place in the cut) or "retimed" (another stretch of the source, or another length)."""
    old = {str(r["id"]): r for r in before}
    new = {str(r["id"]): r for r in after}
    out: list[dict[str, Any]] = [{"id": k, "shot": r["shot"], "source": r["source"], "change": "removed"}
                                 for k, r in old.items() if k not in new]
    kept_before = [k for k in old if k in new]
    kept_after = [k for k in new if k in old]
    moved = {a for a, b in zip(kept_after, kept_before, strict=True) if a != b}
    for k, r in new.items():
        if k not in old:
            said = "added"
        else:
            o = old[k]
            retimed = any(abs(float(o[c]) - float(r[c])) > 0.002 for c in ("seconds", "source_in_s", "source_out_s"))
            said = "retimed" if retimed else "moved" if k in moved else ""
        if said:
            out.append({"id": k, "shot": r["shot"], "source": r["source"], "change": said})
    return out


def _table(path: Path, columns: tuple[str, ...], rows: list[dict[str, Any]]) -> None:
    text = io.StringIO()
    w = csv.DictWriter(text, columns, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    config.write_text_atomic(path, text.getvalue())


def _cut(command: list[str], out: Path, what: str) -> Callable[[], None]:
    def run() -> None:
        part = out.with_name(f".{out.stem}.part{out.suffix}")
        try:
            done = _ff.run([*command, str(part)], capture_output=True, text=True)
            if done.returncode != 0:
                raise RuntimeError(_ff.explain(f"could not write {what}", done.stderr))
            os.replace(part, out)
        finally:
            part.unlink(missing_ok=True)
    return run


def _copy(source: Path, out: Path) -> Callable[[], None]:
    def run() -> None:
        part = out.with_name(f".{out.stem}.part{out.suffix}")
        shutil.copyfile(source, part)
        os.replace(part, out)
    return run


def turnover(tl: Timeline, kind: str, folder: str | os.PathLike[str], *, handles: int = 12, codec: str = "ffv1",
             previous: str | os.PathLike[str] | None = None, overwrite: bool = False) -> Plan:
    """A plan for a picture or sound turnover of the cut (0.1.5).

    - `kind`: "color" writes each shot's source picture, ungraded, with handles (a still is copied), and cut.edl;
      "sound" writes each sounding shot's own sound as 48 kHz 24-bit WAV with handles, and guide.mp4, the cut.
    - `handles`: frames before and after each shot, at the film's frame rate, as far as the clip has them.
    - `codec`: for "color", "ffv1" (lossless, .mkv) or "prores" (ProRes 422 HQ, .mov).
    - `previous`: turnover.csv of an earlier turnover; changes.csv then lists what was added, removed, moved
      or retimed since.

    Both write turnover.csv, a row for each shot. Speed changes, grades and titles are not baked into the pieces.

        >>> nl.turnover(tl, "color", "to_grade", handles=12).apply()
    """
    from .theme import get
    if kind not in KINDS:
        raise ValueError(f"kind is \"color\" or \"sound\", not {kind!r}")
    if codec not in CODECS:
        raise ValueError(f"codec is \"ffv1\" or \"prores\", not {codec!r}")
    if isinstance(handles, bool) or not isinstance(handles, int) or not 0 <= handles <= 1000:
        raise ValueError(f"handles is a number of frames from 0 to 1000, not {handles!r}")
    if not tl.shots:
        raise ValueError("there is no cut to turn over: add shots first")
    earlier: list[dict[str, Any]] | None = None
    if previous is not None:
        text = Path(previous).expanduser().read_text(encoding="utf-8")
        earlier = list(csv.DictReader(io.StringIO(text)))
        if not earlier or not set(COLUMNS) <= set(earlier[0]):
            raise ValueError(f"{Path(previous).name} is not a turnover list: pass the turnover.csv of an earlier one")
    folder = Path(folder).expanduser()
    info = [None if s.still else _probe.av_fields(s.source) for s in tl.shots]
    rows = pieces(tl.shots, [None if i is None else i["dur_s"] for i in info], handles / float(get().fps))
    steps: list[Step] = []
    notes: list[str] = []
    refusals: list[str] = []
    for shot, row, known in zip(tl.shots, rows, info, strict=True):
        source = Path(shot.source)
        stem = f"{row['shot']:03d}_{source.stem[:60]}"
        head = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-ss", f"{row['source_in_s']:.3f}", "-i", str(source),
                "-t", f"{row['source_out_s'] - row['source_in_s']:.3f}"]
        if kind == "color":
            suffix, video = (source.suffix, []) if known is None else CODECS[codec]
            out = folder / f"{stem}{suffix}"
            row["file"] = out.name
            run = (_copy(source, out) if known is None else
                   _cut([*head, "-map", "0:v:0", "-map", "0:a?", *video, "-c:a", "pcm_s24le"], out, out.name))
        elif known is None or not shot.sound or not known["acodec"]:
            continue
        else:
            out = folder / f"{stem}.wav"
            row["file"] = out.name
            run = _cut([*head, "-vn", "-ar", "48000", "-c:a", "pcm_s24le"], out, out.name)
        steps.append(Step(f"shot {row['shot']}: {out.name}", [str(out)], run=run))
    if any(s.speed != 1.0 or s.reverse or s.freeze for s in tl.shots):
        notes.append("shots with a speed change, reverse or freeze are handed over at their own speed")
    if kind == "color":
        edl = folder / "cut.edl"
        steps.append(Step("write cut.edl", [str(edl)],
                          run=lambda: tl.to_edl(edl, handles=handles, overwrite=overwrite)))
    else:
        guide = tl.plan(folder / "guide.mp4", overwrite=overwrite, draft=True)
        steps += guide.steps
        notes += guide.notes
        refusals += guide.refusals
    listing = folder / "turnover.csv"
    steps.append(Step("write turnover.csv", [str(listing)], run=lambda: _table(listing, COLUMNS, rows)))
    if earlier is not None:
        changed = folder / "changes.csv"
        found = changes(earlier, rows)
        steps.append(Step(f"write changes.csv ({len(found)} changes)", [str(changed)],
                          run=lambda: _table(changed, ("id", "shot", "source", "change"), found)))
    return Plan(f"{kind} turnover of {len(rows)} shots into {folder.name}", overwrite=overwrite, steps=steps,
                notes=notes, refusals=refusals)

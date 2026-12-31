# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Delivery to a spec (#17). The spec is yours, typed from what the festival or broadcaster sent: niveuler ships
none and claims none. `check` reads a finished file against it; `deliver` renders to it and checks the result."""
from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import _probe, audio, config
from .plan import Plan, Step
from .result import Result

if TYPE_CHECKING:
    from .timeline import Timeline

NUMBERS = ("width", "height", "fps", "sample_rate", "channels", "loudness_lufs", "loudness_tolerance_lu",
           "true_peak_max_dbtp", "min_seconds", "max_seconds")
WORDS = ("container", "video_codec", "audio_codec")
LEADER = ("bars", "tone_db", "slate", "slate_s", "black")


def load_spec(spec: str | os.PathLike[str] | Mapping[str, Any]) -> dict[str, Any]:
    """A delivery spec from a dict or a JSON file, checked. Keys, all optional:

    - numbers: width, height, fps, sample_rate, channels, loudness_lufs, loudness_tolerance_lu (1 if not given),
      true_peak_max_dbtp, min_seconds, max_seconds.
    - words: container ("mp4", "mov", "mkv"), video_codec and audio_codec as ffprobe names them ("h264", "aac").
    - leader: a dict of bars, tone_db, slate, slate_s, black, as `tl.deliver` takes them.
    """
    if not isinstance(spec, Mapping):
        path = Path(spec).expanduser()
        try:
            spec = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as e:
            raise ValueError(f"{path.name} is not JSON ({e}): fix that line") from None
        if not isinstance(spec, Mapping):
            raise ValueError(f"{path.name} holds no spec: write one JSON object, such as {{\"width\": 1920}}")
    known = (*NUMBERS, *WORDS, "leader")
    unknown = sorted(str(k) for k in spec if k not in known)
    if unknown:
        raise ValueError(f"a spec cannot ask for {', '.join(unknown)}: it takes {', '.join(known)}")
    for k in NUMBERS:
        if k in spec and (isinstance(spec[k], bool) or not isinstance(spec[k], (int, float))):
            raise ValueError(f"{k} in the spec must be a number, not {spec[k]!r}")
    for k in WORDS:
        if k in spec and (not isinstance(spec[k], str) or not spec[k].isascii() or
                          not spec[k].replace("_", "").isalnum()):
            raise ValueError(f"{k} in the spec must be a short name such as \"h264\", not {spec[k]!r}")
    leader = spec.get("leader")
    if leader is not None and (not isinstance(leader, Mapping) or any(k not in LEADER for k in leader)):
        raise ValueError(f"leader in the spec is a dict of {', '.join(LEADER)}")
    return dict(spec)


def compare(found: Mapping[str, Any], spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    """A row (what, asked, got, ok) for each thing the spec asks, from what was found in a file."""
    rows: list[dict[str, Any]] = []

    def row(what: str, asked: Any, got: Any, ok: bool) -> None:
        rows.append({"what": what, "asked": asked, "got": got, "ok": bool(ok)})

    for k in ("width", "height", "sample_rate", "channels", *WORDS):
        if k in spec:
            row(k, spec[k], found.get(k), found.get(k) == spec[k])
    if "fps" in spec:
        got = found.get("fps")
        row("fps", spec["fps"], got, got is not None and abs(got - spec["fps"]) < 0.01)
    if "loudness_lufs" in spec:
        got, room = found.get("loudness_lufs"), spec.get("loudness_tolerance_lu", 1.0)
        row("loudness_lufs", spec["loudness_lufs"], got,
            got is not None and abs(got - spec["loudness_lufs"]) <= room + 1e-9)
    if "true_peak_max_dbtp" in spec:
        got = found.get("true_peak_dbtp")
        row("true_peak_max_dbtp", spec["true_peak_max_dbtp"], got,
            got is None or got <= spec["true_peak_max_dbtp"] + 1e-9)
    got = found.get("seconds")
    if "min_seconds" in spec:
        row("min_seconds", spec["min_seconds"], got, got is not None and got >= spec["min_seconds"])
    if "max_seconds" in spec:
        row("max_seconds", spec["max_seconds"], got, got is not None and got <= spec["max_seconds"])
    return rows


class SpecCheck(Result):
    """A file read against a delivery spec: `rows` (what, asked, got, ok) and `ok`."""

    kind = "spec_check"

    def __init__(self, film: str, rows: list[dict[str, Any]]):
        self.film, self.rows = film, rows

    @property
    def ok(self) -> bool:
        """Whether everything the spec asks was found."""
        return all(r["ok"] for r in self.rows)

    def _fields(self) -> dict[str, Any]:
        return {"film": self.film, "ok": self.ok, "rows": self.rows}

    def __str__(self) -> str:
        lines = [f"{self.film}: {'meets the spec' if self.ok else 'does not meet the spec'}"]
        lines += [f"  {'ok  ' if r['ok'] else 'FAIL'} {r['what']}: asked {r['asked']}, got {r['got']}"
                  for r in self.rows]
        return "\n".join(lines)


def _found(film: Path, spec: Mapping[str, Any]) -> dict[str, Any]:
    av = _probe.av_fields(film)
    found: dict[str, Any] = {"width": av["w"], "height": av["h"], "fps": av["fps"], "seconds": av["dur_s"],
                             "video_codec": av["vcodec"], "audio_codec": av["acodec"],
                             "sample_rate": av["sample_rate"], "channels": av["channels"],
                             "container": film.suffix.lower().lstrip(".")}
    if av["acodec"] and ("loudness_lufs" in spec or "true_peak_max_dbtp" in spec):
        layout = {6: "5.1", 8: "7.1"}.get(av["channels"])
        x = audio.read(film, layout=layout) if layout else audio.read(film, channels=min(2, av["channels"] or 2))
        m = audio.loudness(x)
        found.update(loudness_lufs=m["integrated_lufs"], true_peak_dbtp=m["true_peak_db"])
    return found


def check(film: str | os.PathLike[str], spec: str | os.PathLike[str] | Mapping[str, Any]) -> SpecCheck:
    """Read a finished file against a spec (see `load_spec`). The file is only read (0.1.5).

        >>> print(nl.delivery.check("film.mp4", {"width": 1920, "loudness_lufs": -23}))
    """
    wanted = load_spec(spec)
    path = Path(film).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"{path}: no such film; render it first, or check the path")
    return SpecCheck(path.name, compare(_found(path, wanted), wanted))


def deliver(tl: Timeline, folder: str | os.PathLike[str], spec: str | os.PathLike[str] | Mapping[str, Any], *,
            name: str = "film", overwrite: bool = False) -> Plan:
    """`tl.deliver` to a spec (0.1.5): the film at the spec's frame rate and loudness, the textless version, the
    leader if the spec asks for one, the narration's captions if the cut has them, and spec_check.json, the
    finished film read against the spec. The frame size is the cut's own: a spec that asks another is noted now.

        >>> nl.delivery.deliver(tl, "out", "festival.json", name="hamlet").apply()
    """
    from .theme import theme
    wanted = load_spec(spec)
    suffix = "." + wanted.get("container", "mp4")
    style: dict[str, Any] = {}
    if "fps" in wanted:
        style["fps"] = float(wanted["fps"])
    if "loudness_lufs" in wanted:
        style["loudness"] = float(wanted["loudness_lufs"])
    leader = dict(wanted.get("leader") or {})
    folder = Path(folder).expanduser()
    film = folder / f"{name}{suffix}"
    report = folder / "spec_check.json"
    if "fps" in wanted:                 # the cut carries its own frame rate, which wins over the theme's: a copy at
        tl = tl.copy()                  # the spec's rate is delivered instead, the cut itself unchanged
        tl.fps = float(wanted["fps"])
    with theme(**style):
        plan = tl.deliver(folder, name=name, suffix=suffix, overwrite=overwrite,
                          leader="leader" in wanted, **leader)
        extra: list[Step] = []
        if tl.captions:
            extra += tl.subtitles_plan(folder / f"{name}.srt", overwrite=overwrite).steps

    def write() -> None:
        config.write_text_atomic(report, json.dumps(check(film, wanted).to_dict(), indent=1, default=str))

    plan.steps = [*plan.steps, *extra, Step("check the film against the spec", [str(report)], run=write)]
    for k, mine in (("width", tl.size[0]), ("height", tl.size[1])):
        if k in wanted and wanted[k] != mine:
            plan.notes.append(f"the spec asks {k} {wanted[k]} and the cut is {mine}: build the timeline at that size")
    return plan

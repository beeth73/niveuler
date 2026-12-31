# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The show report (issue #14): the cue sheet set against what the film, or the night, did.

A stage manager's report numbers the cues and says which went as planned. Here the plan is `tl.cue_sheet()` and the
evidence is either the review of the rendered film or the times cues were actually called at a live showing:

- missed: its anchor is gone, the film ends before it, or it was never called.
- held: the picture is frozen at the cue (a freeze the review measured).
- late / early: more than the tolerance after or before its time.
- went: none of those. From a review alone this means nothing against it was found, not that someone saw it.

Acts, the interval and the curtain call are data too: `acts` turns act boundaries into chapter cues and a card to
show in the interval. Nothing here renders or reads media."""
from __future__ import annotations

import json
import math
import os
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from .result import Result

LOOK_AHEAD_S = 2.0          # how far after a cue on a shot's start its cut is looked for


def _number(value: Any, what: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{what} is a number of seconds, not {value!r}")
    try:
        out = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{what} is a number of seconds, not {value!r}") from None
    if not math.isfinite(out):
        raise ValueError(f"{what} is a number of seconds, not {value!r}")
    return out


class ShowReport(Result):
    """A show report: `cues` (number, name, kind, at_s, actual_s, status, note) and `issues` (the review's, numbered,
    each with its basis and the cue it follows)."""

    kind = "show_report"

    def __init__(self, title: str, cues: list[dict[str, Any]], issues: list[dict[str, Any]]):
        self.title, self.cues, self.issues = title, cues, issues

    def _fields(self) -> dict[str, Any]:
        return {"title": self.title, "counts": self.counts, "cues": self.cues, "issues": self.issues}

    @property
    def counts(self) -> dict[str, int]:
        """How many cues went, and how many were held, late, early or missed."""
        return {s: sum(c["status"] == s for c in self.cues) for s in ("went", "held", "late", "early", "missed")}

    def __str__(self) -> str:
        said = ", ".join(f"{n} {s}" for s, n in self.counts.items() if n) or "no cues"
        lines = [f"Show report: {self.title}", f"{len(self.cues)} cues: {said}", ""]
        for c in self.cues:
            at = "   --   " if c["at_s"] is None else f"{c['at_s']:8.2f}"
            note = f"  ({c['note']})" if c["note"] else ""
            lines.append(f"{c['number']:3d}. {at}  {c['status']:6s}  {c['name']}{note}")
        if self.issues:
            lines += ["", f"{len(self.issues)} note(s) from the review"]
            for i in self.issues:
                after = f", after cue {i['after_cue']}" if i["after_cue"] else ""
                lines.append(f"{i['number']:3d}. {i['start_s']:8.2f}  {i['severity']} {i['kind']}: {i['detail']} "
                             f"[{i['basis']}]{after}")
        return "\n".join(lines)

    def save(self, path: str | os.PathLike[str], *, overwrite: bool = False) -> str:
        """Write the report: .json for the data, .txt for the page. An existing file only with overwrite=True."""
        from . import config
        from .plan import check_write, json_with
        out = Path(path).expanduser()
        if out.suffix.lower() == ".json":
            body = json.dumps({"niveuler_show_report": 1, **self._fields()}, indent=1, ensure_ascii=False) + "\n"
            out = check_write(out, overwrite=overwrite, ours=json_with("niveuler_show_report"))
        elif out.suffix.lower() == ".txt":
            body = str(self) + "\n"
            out = check_write(out, overwrite=overwrite)
        else:
            raise ValueError(f"a show report is saved as .json or .txt, not {out.name!r}")
        config.write_text_atomic(out, body)
        return str(out)


def report(review: Any, cues: Any, *, called: Mapping[str, float] | None = None, tolerance: float = 0.1,
           title: str | None = None) -> ShowReport:
    """The show report of a film's review and its cue sheet.

    - `review`: what `nl.critique.review` (or `tl.review`) returned for the rendered film.
    - `cues`: `tl.cue_sheet()`, or a list of dicts with name, at_s and, if wanted, kind, on, note.
    - `called`: at a live showing, the seconds each cue was actually called, by name; a cue not in it was missed.
      Without it the review is the evidence: a freeze holds a cue, and a cue on a shot's start whose cut comes
      after its time is late.
    - `tolerance`: seconds a cue may be off and still count as on time.

        >>> nl.showreport.report(tl.render("play.mp4").review(), tl.cue_sheet())"""
    tolerance = _number(tolerance, "the tolerance")
    if tolerance < 0:
        raise ValueError("the tolerance is not negative: pass 0 or more")
    rows = cues.to_dict("records") if hasattr(cues, "to_dict") else list(cues)
    duration = review.duration_s
    issues = review.by_basis.to_dict("records")
    freezes = [(float(i["start_s"]), float(i["end_s"])) for i in issues if i["kind"] == "freeze"]
    cuts = sorted(float(c) for c in review.cuts)
    actual = None if called is None else {str(k): _number(v, f"the time of {k!r}") for k, v in called.items()}
    if actual is not None:
        unknown = sorted(set(actual) - {str(r.get("name")) for r in rows})
        if unknown:
            raise ValueError(f"called names cues that are not on the sheet: {', '.join(unknown[:5])}")
    out: list[dict[str, Any]] = []
    for row in rows:
        raw = row.get("at_s")
        at = None if raw is None or raw != raw else _number(raw, "at_s")          # raw != raw: a missing time
        name, on = str(row.get("name", "")), str(row.get("on") or "")
        status, note = "went", ""
        when: float | None = None
        if at is None:
            status, note = "missed", str(row.get("note") or "it has no time")
        elif actual is not None:
            when = actual.get(name)
            if when is None:
                status, note = "missed", "never called"
            elif when - at > tolerance:
                status, note = "late", f"{when - at:.2f} s late"
            elif at - when > tolerance:
                status, note = "early", f"{at - when:.2f} s early"
        elif duration is not None and at > duration + tolerance:
            status, note = "missed", f"the film ends at {duration:.2f} s"
        else:
            if on.startswith("shot ") and not on.endswith("end") and at > 0:
                offset = _number(row.get("frames") or 0, "frames")
                near = [c for c in cuts if -tolerance <= c - at <= LOOK_AHEAD_S]
                if not offset and near:
                    when = min(near, key=lambda c: abs(c - at))
                    if when - at > tolerance:
                        status, note = "late", f"the cut comes {when - at:.2f} s after"
            if any(a < at < b for a, b in freezes):
                status, note = "held", "the picture is frozen here"
        out.append({"name": name, "kind": str(row.get("kind") or "cue"), "at_s": None if at is None else round(at, 3),
                    "actual_s": None if when is None else round(when, 3), "status": status, "note": note})
    out.sort(key=lambda c: (c["at_s"] is None, c["at_s"] or 0.0))
    for n, c in enumerate(out, 1):
        c["number"] = n
    listed: list[dict[str, Any]] = []
    for n, i in enumerate(sorted(issues, key=lambda r: float(r["start_s"])), 1):
        start = float(i["start_s"])
        before = [c["number"] for c in out if c["at_s"] is not None and c["at_s"] <= start]
        listed.append({"number": n, "start_s": round(start, 3), "severity": str(i["severity"]), "kind": str(i["kind"]),
                       "detail": str(i["detail"]), "basis": str(i["basis"]),
                       "after_cue": before[-1] if before else None})
    return ShowReport(title or Path(review.path).name, out, listed)


def _starts(boundaries: Iterable[float], duration: float | None) -> list[float]:
    """The acts' starting times: 0, then each boundary, rising and inside the film."""
    starts = [_number(b, "an act boundary") for b in boundaries]
    if starts[:1] != [0.0]:
        starts.insert(0, 0.0)
    if any(b <= a for a, b in zip(starts, starts[1:])):
        raise ValueError("act boundaries rise, each later than the one before: sort them")
    if duration is not None and starts[-1] >= duration:
        raise ValueError(f"an act starts at {starts[-1]:g} s and the film is {duration:g} s long: give starts before the end")
    return starts


def acts(boundaries: Iterable[float], *, names: Iterable[str] | None = None, duration: float | None = None,
         interval_after: int | None = None, interval_text: str = "Interval", interval_seconds: float = 6.0,
         bows: Iterable[str] | None = None) -> dict[str, Any]:
    """Acts, the interval and the curtain call as data.

    - `boundaries`: the seconds each later act starts (0 is taken as the first).
    - `names`: one per act; "Act 1", "Act 2", ... when not given.
    - `interval_after`: the number of the act the interval follows.
    - `bows`: the names taken at the curtain call, in order; needs `duration`.

    Returns a dict: `chapters` (each ready for `tl.cue(**chapter)`), `interval` (None, or the card's text, at_s and
    seconds) and `bows` (a card for each name: text, after_s).

        >>> plan = nl.showreport.acts([95.0, 210.5], duration=300, interval_after=1)
        >>> for chapter in plan["chapters"]:
        ...     tl.cue(**chapter)"""
    if duration is not None:
        duration = _number(duration, "the duration")
    starts = _starts(boundaries, duration)
    titles = [f"Act {i}" for i in range(1, len(starts) + 1)] if names is None else [str(n) for n in names]
    if len(titles) != len(starts) or not all(0 < len(t) <= 200 for t in titles):
        raise ValueError(f"one name of 1 to 200 characters for each of the {len(starts)} acts")
    interval = None
    if interval_after is not None:
        if isinstance(interval_after, bool) or not isinstance(interval_after, int) \
                or not 1 <= interval_after < len(starts):
            raise ValueError(f"the interval follows an act that has one after it: 1 to {len(starts) - 1}")
        seconds = _number(interval_seconds, "the interval card")
        if not 0 < seconds <= 3600 or not 0 < len(interval_text) <= 200:
            raise ValueError("the interval card has 1 to 200 characters and shows for up to an hour: shorten it")
        interval = {"text": interval_text, "at_s": round(starts[interval_after], 3), "seconds": seconds}
    calls: list[dict[str, Any]] = []
    if bows is not None:
        if duration is None:
            raise ValueError("bows need the film's duration: they come after it: pass duration=")
        calls = [{"text": str(who), "after_s": round(duration + 3.0 * i, 3)} for i, who in enumerate(bows)]
    return {"chapters": [{"name": t, "on": f"t {s:.3f}", "kind": "chapter"} for t, s in zip(titles, starts)],
            "interval": interval, "bows": calls}

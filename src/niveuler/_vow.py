# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The vow (0.1.5, #9): rules you set yourself before cutting, and whether the cut kept them.

    >>> v = nl.vow("no generated sound", "no shot under 4 s", "no dissolves")
    >>> print(v.check(tl))                                    # each rule kept, or where it was broken
    >>> v.check(tl, reasons={"no dissolves": "one, for the night passing"})
    >>> v.save("vow.json")

Only rules niveuler can check are taken. A vow binds nothing by itself: ask it before you render. "No generated
sound" sees the sound effects niveuler made (`nl.sfx`), not a made song or voice you bring in as a file.
"""
from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .result import Result

if TYPE_CHECKING:
    from .timeline import Timeline

FORMAT = 1
RULES = ("no generated sound", "no layers", "no titles", "no dissolves", "no grade", "no music",
         "no speed changes", "no shot under N s", "no shot over N s")


def _numbers(shots: list[int]) -> str:
    more = f" and {len(shots) - 10} more" if len(shots) > 10 else ""
    return f"shot{'s' if len(shots) > 1 else ''} {', '.join(map(str, shots[:10]))}{more}" if shots else ""


def _checker(rule: str) -> Callable[[Timeline], str]:
    """What the rule finds against a cut, in words; empty when it is kept."""
    bound = re.fullmatch(r"no shot (under|over) (\d+(?:\.\d+)?) ?s", rule)
    if bound:
        under, limit = bound[1] == "under", float(bound[2])
        return lambda tl: _numbers([i for i, s in enumerate(tl.shots, 1)
                                    if (s.seconds < limit - 1e-6 if under else s.seconds > limit + 1e-6)])
    checks: dict[str, Callable[[Timeline], str]] = {
        "no generated sound": lambda tl: "; ".join(x for x in tl._not_filmed() if x.startswith(("sound at", "and "))
                                                   and "picture layer" not in x),
        "no layers": lambda tl: f"{len(tl.layers)} picture layer(s)" if tl.layers else "",
        "no titles": lambda tl: f"{len(tl.titles)} title(s)" if tl.titles else "",
        "no dissolves": lambda tl: f"dissolves at cut(s) {', '.join(map(str, sorted(tl.dissolves)))}"
                                   if tl.dissolves else "",
        "no grade": lambda tl: "; ".join(x for x in tl.altered() if x.startswith(("graded", "a LUT"))),
        "no music": lambda tl: "the cut has a song" if tl.music is not None or tl.songs else "",
        "no speed changes": lambda tl: _numbers([i for i, s in enumerate(tl.shots, 1)
                                                 if getattr(s, "speed", 1.0) != 1.0 or getattr(s, "reverse", False)
                                                 or getattr(s, "freeze", False)]),
    }
    if rule not in checks:
        raise ValueError(f"niveuler cannot check {rule!r}; a vow takes: {', '.join(RULES)}")
    return checks[rule]


class VowCheck(Result):
    """Each rule of a vow against a cut: rows of rule, kept, found (where it was broken) and reason (yours, for a
    break). `kept` is True only when no rule was broken."""

    kind = "vow_check"

    def __init__(self, rows: list[dict[str, Any]]):
        self.rows = rows

    @property
    def kept(self) -> bool:
        """True when every rule was kept."""
        return all(r["kept"] for r in self.rows)

    def _fields(self) -> dict[str, Any]:
        return {"kept": self.kept, "rows": [dict(r) for r in self.rows]}

    def __str__(self) -> str:
        head = "the vow was kept" if self.kept else "the vow was broken"
        rows = [f"  {r['rule']}: " + ("kept" if r["kept"] else f"broken, {r['found']}"
                + (f" (because {r['reason']})" if r["reason"] else " (no reason given)")) for r in self.rows]
        return "\n".join([head, *rows])


class Vow(Result):
    """Rules to cut by, made with `nl.vow`."""

    kind = "vow"

    def __init__(self, rules: list[str]):
        self.rules = rules

    def check(self, tl: Timeline, reasons: Mapping[str, str] | None = None) -> VowCheck:
        """Hold the cut to every rule.

        - `reasons`: why a rule was broken, by rule. It is recorded beside the break, which stays a break."""
        why = {" ".join(k.lower().split()): v for k, v in (reasons or {}).items()}
        unknown = sorted(set(why) - set(self.rules))
        if unknown:
            raise ValueError(f"a reason for a rule that is not in the vow: {', '.join(unknown)}: use the rule as the vow words it")
        rows = []
        for rule in self.rules:
            found = _checker(rule)(tl)
            rows.append({"rule": rule, "kept": not found, "found": found,
                         "reason": str(why.get(rule, "")).strip()[:500] if found else ""})
        return VowCheck(rows)

    def save(self, path: str | os.PathLike[str], *, overwrite: bool = False) -> Path:
        """Write the vow as JSON, to share or reuse. Never inside a folder of originals."""
        from . import config
        from .plan import check_write, json_with
        p = check_write(path, overwrite=overwrite, ours=json_with("vow_format", "rules"))
        config.write_text_atomic(p, json.dumps({"vow_format": FORMAT, "rules": self.rules}, indent=1))
        return p

    @classmethod
    def load(cls, path: str | os.PathLike[str]) -> Vow:
        """Read a saved vow; every rule is checked again."""
        d = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
        if not isinstance(d, dict) or d.get("vow_format") != FORMAT or not isinstance(d.get("rules"), list):
            raise ValueError(f"{path}: not a vow this niveuler reads: save it again with vow.save()")
        return vow(*d["rules"])

    def _fields(self) -> dict[str, Any]:
        return {"rules": list(self.rules)}

    def __str__(self) -> str:
        return "\n".join(["a vow:", *(f"  {r}" for r in self.rules)])


def refusal(tl: Timeline) -> str:
    """Why an agent may not hand over or render this cut: the rules of its vow that are broken and have no reason,
    and what to do; empty when there is no vow or nothing stands against it."""
    if tl.vow is None:
        return ""
    broken = [f"\"{r['rule']}\" ({r['found']})" for r in tl.vow.check(tl, tl.vow_reasons).rows
              if not r["kept"] and not r["reason"]]
    if not broken:
        return ""
    return (f"the cut breaks its vow: {'; '.join(broken)}. Change the cut so the rule is kept. Only the person who "
            f"made the vow may let a rule go: ask them, and put their words in tl.vow_reasons.")


def vow(*rules: str) -> Vow:
    """A vow of one or more rules: "no generated sound", "no layers", "no titles", "no dissolves", "no grade",
    "no music", "no speed changes", "no shot under 4 s", "no shot over 30 s".

        >>> nl.vow("no shot under 4 s").check(tl).kept"""
    if not rules or len(rules) > 50 or not all(isinstance(r, str) for r in rules):
        raise ValueError("a vow is 1 to 50 rules, each in words")
    clean = list(dict.fromkeys(" ".join(r.lower().split()) for r in rules))
    for r in clean:
        _checker(r)                                   # refused now, not when the cut is checked
    return Vow(clean)

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Plan, then apply: anything that writes files first says what it will do (decision D13).

    >>> p = sheet.plan_save("contact.png")
    >>> print(p)        # what, where, how big; any reason it would be refused
    >>> p.apply()       # only now is anything written

A plan is refused, before anything runs, if it would
  - write inside a protected folder (every folder niveuler has scanned holds originals),
  - overwrite an existing file without `overwrite=True`,
  - need more disk than is free (with a 10 % margin).

People read the plan and decide. Agents check it against their goal, and can never be talked into
writing over originals: the check is in code, not in a prompt.
"""
from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import cache
from .result import Result

_PROTECTED: set[Path] = set()


def _store() -> Path:
    from . import config
    return config.root() / "protected.json"


def _saved() -> dict:
    f = _store()
    try:
        d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except ValueError:
        d = {}
    return {"protected": d.get("protected", []), "released": d.get("released", [])}


def protect(folder) -> None:
    """Mark a folder as originals: no plan may write inside it. `scan()` calls this for you.
    Saved in niveuler's config folder, so it survives a cleared cache and holds in every session."""
    from . import config
    p = Path(folder).expanduser().resolve()
    _PROTECTED.add(p)
    try:
        with config.locked(_store()):
            d = _saved()
            if str(p) not in d["protected"] or str(p) in d["released"]:
                d["protected"] = sorted(set(d["protected"]) | {str(p)})
                d["released"] = [r for r in d["released"] if r != str(p)]
                config.write_json(_store(), d)
    except OSError:
        pass  # a read-only config folder still leaves the in-process protection


def unprotect(folder) -> None:
    """Let plans write inside a folder again (for example after scanning a whole home folder by mistake)."""
    from . import config
    p = Path(folder).expanduser().resolve()
    _PROTECTED.discard(p)
    with config.locked(_store()):
        d = _saved()
        d["protected"] = [x for x in d["protected"] if x != str(p)]
        d["released"] = sorted(set(d["released"]) | {str(p)})
        config.write_json(_store(), d)


def check_write(path, *, overwrite: bool = False, ours=None) -> Path:
    """The rules every plan applies, for writes that are not plans (saving a timeline, an .otio, a manifest):
    never inside a folder of originals, and never over an existing file unless `overwrite=True` or `ours(path)`
    says it is niveuler's own file of the same kind (review finding 6). Returns the resolved path."""
    p = Path(path).expanduser().resolve()
    hit = next((r for r in protected() if cache.inside(p, r)), None)
    if hit:
        raise PlanRefused([f"{p} is inside {hit}, which holds originals (protected)"])
    if p.exists() and not overwrite and not (ours is not None and p.is_file() and ours(p)):
        raise PlanRefused([f"{p} already exists and is not a file this would replace (pass overwrite=True)"])
    return p


def json_with(*keys: str) -> Callable[[Path], bool]:
    """A test for check_write's `ours`: the file is a JSON object holding all of `keys`."""
    def test(p: Path) -> bool:
        try:
            if p.stat().st_size > 64 * 1024 * 1024:
                return False
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return isinstance(d, dict) and all(k in d for k in keys)
    return test


def protected() -> set[Path]:
    """Protected folders: those marked in this process, those saved in the config folder, and every folder
    in niveuler's catalog cache (older caches), minus any the person released with `unprotect`."""
    d = _saved()
    roots = set(_PROTECTED) | {Path(x) for x in d["protected"]}
    folders = cache.root() / "folders"
    if folders.is_dir():
        for f in folders.glob("*/catalog.json"):
            try:
                roots.add(Path(json.loads(f.read_text(encoding="utf-8"))["root"]))
            except (OSError, ValueError, KeyError):
                continue
    released = {Path(x) for x in d["released"]}
    return {r for r in roots if r not in released or r in _PROTECTED}


def _what_to_do(problems: list[str]) -> str:
    """The one line a refusal ends with: what to do about what is listed."""
    said = " ".join(problems)
    if "holds originals" in said:
        return "What to do: give an output path outside the folder of originals."
    if "already exists" in said:
        return "What to do: pass overwrite=True, or give a different path."
    if "GB is free" in said:
        return "What to do: free some disk space, or write to a disk with more room."
    return "What to do: fix the problem listed above, then make the plan again."


class PlanRefused(RuntimeError):
    """A plan failed its checks; nothing was written. `.problems` lists why."""

    def __init__(self, problems: list[str]):
        super().__init__("plan refused, nothing written: " + "; ".join(problems) + "\n" + _what_to_do(problems))
        self.problems = problems


@dataclass
class Step:
    what: str
    outputs: list[str] = field(default_factory=list)
    est_bytes: int | None = None
    est_seconds: float | None = None
    run: Callable[[], object] | None = field(default=None, repr=False)


@dataclass(repr=False)
class Plan(Result):
    """What an action would do: its steps, outputs, estimated size and time, and any problems.
    Nothing has happened yet; call `apply()` to do it.

    A plan keeps the theme in force when it was made (0.1.4), and `apply()` runs under it, so a plan applied later,
    after the theme changed, still makes what it described."""
    action: str
    steps: list[Step] = field(default_factory=list)
    overwrite: bool = False
    applied: bool = False
    check: object = field(default=None, repr=False)        # a check run after apply(), when an action has one
    command: list | None = field(default=None, repr=False)  # the FFmpeg command, for actions that run one
    notes: list[str] = field(default_factory=list)          # what the result will differ from what was asked
    refusals: list[str] = field(default_factory=list)       # reasons known when planning (problems() adds them)
    theme: Any = field(default=None, repr=False)            # the theme in force when planned; apply() runs under it
    kind = "plan"

    def __post_init__(self):
        if self.theme is None:
            from .theme import get
            self.theme = get()

    @property
    def outputs(self) -> list[Path]:
        return [Path(o).expanduser().resolve() for s in self.steps for o in s.outputs]

    def problems(self) -> list[str]:
        """Reasons this plan would be refused, as sentences. Empty means it may run."""
        out = list(self.refusals)
        roots = protected()
        for o in self.outputs:
            hit = next((r for r in roots if cache.inside(o, r)), None)
            if hit:
                out.append(f"{o} is inside {hit}, which holds originals (protected): write it somewhere else")
            if o.exists() and not self.overwrite:
                out.append(f"{o} already exists (pass overwrite=True to replace it)")
        need = sum(s.est_bytes or 0 for s in self.steps)
        if need and self.outputs:
            probe = next((p for p in [self.outputs[0], *self.outputs[0].parents] if p.exists()), Path("/"))
            free = shutil.disk_usage(probe).free
            if need > free * 0.9:
                out.append(f"needs about {need / 1e9:.2f} GB but only {free / 1e9:.2f} GB is free")
        return out

    def apply(self) -> Plan:
        """Check, then run every step in order. Raises PlanRefused (writing nothing) if a check fails."""
        if self.applied:
            raise RuntimeError("this plan has already been applied: make the plan again")
        probs = self.problems()
        if probs:
            raise PlanRefused(probs)
        for o in self.outputs:
            o.parent.mkdir(parents=True, exist_ok=True)
        from .theme import theme as using
        with using(self.theme):                              # as planned, whatever the theme is now (0.1.4)
            for s in self.steps:
                if s.run:
                    s.run()
        missing = [str(o) for o in self.outputs if not o.exists()]
        if missing:
            raise RuntimeError(f"plan ran but did not produce: {', '.join(missing)}: run it again, and report it if it repeats")
        self.applied = True
        return self

    def _fields(self) -> dict:
        return {"action": self.action, "applied": self.applied, "overwrite": self.overwrite,
                "problems": self.problems(), "notes": list(self.notes),
                "steps": [{"what": s.what, "outputs": s.outputs, "est_bytes": s.est_bytes,
                           "est_seconds": s.est_seconds} for s in self.steps]}

    def __str__(self) -> str:
        state = "done" if self.applied else "plan, nothing written yet"
        lines = [f"{self.action} ({state})"]
        for i, s in enumerate(self.steps, 1):
            size = f", about {s.est_bytes / 1e6:.1f} MB" if s.est_bytes else ""
            secs = f", about {s.est_seconds:.0f} s" if s.est_seconds else ""
            lines.append(f"  {i}. {s.what}{size}{secs}")
            lines += [f"     -> {o}" for o in s.outputs]
        lines += [f"  note: {n}" for n in self.notes]       # promise 5: a note on the result (QA round 3)
        if not self.applied:
            probs = self.problems()
            lines += [f"  refused: {p}" for p in probs] or ["  ready: call apply()"]
        return "\n".join(lines)

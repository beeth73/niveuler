# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Consent (0.1.5, #9): who agreed to be shown, written down per person or source, and checked before a render.

    >>> people = nl.consent.Register()
    >>> people.record("A", True, sources=["a_interview.mp4"], note="said yes on camera, 2 May")
    >>> people.record("B", False, sources=["b_dance.mp4"])
    >>> people.plan(tl, "film.mp4").apply()          # refused while a file marked "no" is in the cut
    >>> people.manifest(tl, "film.mp4").save("film.json")

niveuler knows only what you list: it does not recognise faces or voices, and a copy of a file that was edited or
re-encoded is a different file to it. `tl.plan()` on its own does not ask the register; render through it.
"""
from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterable
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
from PIL import Image

from .catalog import sha256
from .notes import Note
from .result import Result

if TYPE_CHECKING:
    import pandas as pd

    from .manifest import Manifest
    from .plan import Plan
    from .timeline import Timeline

FORMAT = 1


class ConsentRefused(ValueError):
    """A cut holds a file of someone who said no."""


class Register(Result):
    """Consent records, one per person (or per source, if you name them so): yes or no, the files it covers, and a
    note of how you know. Keep the file with your cut."""

    kind = "consent_register"

    def __init__(self, people: dict[str, dict[str, Any]] | None = None):
        self.people: dict[str, dict[str, Any]] = people or {}

    def record(self, who: str, consent: bool, *, sources: str | os.PathLike[str] | Iterable[str | os.PathLike[str]] = (), note: str = "", on: str = "") -> Register:
        """Write down that `who` said yes (True) or no (False). `sources` are the files they are seen or heard in,
        added to any already listed; each is remembered by its content, so renaming it changes nothing."""
        if not isinstance(who, str) or not who.strip() or len(who) > 200:
            raise ValueError("who is a name of 1 to 200 characters")
        if not isinstance(consent, bool):
            raise ValueError("consent is True (they said yes) or False (they said no)")
        if len(note) > 500:
            raise ValueError("a note is at most 500 characters")
        if isinstance(sources, str | os.PathLike):
            sources = [sources]
        files = {f["id"]: f for f in self.people.get(who.strip(), {}).get("files", [])}
        for s in sources:
            p = Path(s).expanduser()
            if not p.is_file():
                raise FileNotFoundError(f"{p}: no such file: check the path of the source")
            digest = sha256(p)
            files[digest] = {"id": digest, "path": str(p.resolve())}
        self.people[who.strip()] = {"consent": "yes" if consent else "no", "on": on or date.today().isoformat(),
                                    "note": note, "files": list(files.values())}
        return self

    def check(self, timeline: Timeline) -> list[Note]:
        """A note for every person marked "no" whose file is in the cut: its shots, songs, sounds, narration and
        layers. An empty list means none of the files you listed as "no" is used."""
        used = _used(timeline)
        return [Note(f"{who} said no, and {Path(f['path']).name} is in the cut", "consent.refused", who=who)
                for who, r in self.people.items() if r["consent"] == "no" for f in r["files"] if f["id"] in used]

    def faces_without_consent(self, timeline: Timeline, *,
                              has_face: Callable[[Path], bool] | None = None) -> list[Note]:
        """A note for each picture or clip in the cut that shows a face and that nobody recorded as "yes" lists
        (0.1.5). Faces are found, not recognised: it cannot tell who is in the frame, so a file with two people
        needs only one "yes" to pass. Clips are searched in five frames."""
        agreed = {f["id"] for r in self.people.values() if r["consent"] == "yes" for f in r["files"]}
        paths = dict.fromkeys(Path(x.source) for x in [*timeline.shots, *timeline.layers])
        look = has_face
        if look is None:
            from . import scoring
            usable, why = scoring.faces_status()
            if not usable:
                return [Note(f"faces were not checked for consent: {why}", "consent.faces_unchecked")]
            look = _has_face
        return [Note(f"a face is in {p.name} and nobody recorded as agreeing lists that file: record their consent, "
                     f"or take it out", "consent.face", file=p.name)
                for p in paths if p.is_file() and sha256(p) not in agreed and look(p)]

    def require(self, timeline: Timeline) -> None:
        """Raise ConsentRefused if `check` finds anything."""
        found = self.check(timeline)
        if found:
            raise ConsentRefused("; ".join(map(str, found)) + ". Take the file out, or record a new answer from them.")
        note = getattr(timeline, "_note", None)
        if note is not None and self.people:                # the export says which faces nobody agreed to
            for n in self.faces_without_consent(timeline):
                if n not in timeline._kept:
                    note(n)

    def plan(self, timeline: Timeline, *args: Any, **kwargs: Any) -> Plan:
        """`timeline.plan(...)`, refused if the cut uses a file of someone who said no. The check is made when the
        plan is made: plan again after changing the cut."""
        self.require(timeline)
        return timeline.plan(*args, **kwargs)

    def manifest(self, timeline: Timeline, film: str | os.PathLike[str] | None = None, **kwargs: Any) -> Manifest:
        """`timeline.manifest(...)` with the consent records of everyone whose files are in the cut. Refused as
        `plan` is."""
        self.require(timeline)
        m: Manifest = timeline.manifest(film, **kwargs)
        m.consent = self.records(timeline, m)
        return m

    def records(self, timeline: Timeline, m: Manifest) -> list[dict[str, Any]]:
        """The consent records of everyone whose files are in the cut, as the manifest keeps them (0.1.5)."""
        used = {s.file_id for s in m.shots} | _used(timeline)
        return [{"who": who, "consent": r["consent"], "on": r["on"], "note": r["note"],
                 "file_ids": [f["id"] for f in r["files"] if f["id"] in used]}
                for who, r in self.people.items() if any(f["id"] in used for f in r["files"])]

    def mark(self, table: pd.DataFrame) -> pd.DataFrame:
        """A copy of a media table (from `nl.scan`) with a `consent` column: "no" where the file is listed for
        anyone who said no, "yes" where it is listed only for people who said yes, and empty where nobody has been
        recorded for it. Empty is not a yes.

            >>> media = people.mark(nl.scan("shoot"))
            >>> media[media.consent != "yes"]"""
        if "id" not in table.columns:
            raise ValueError("the table has no id column: pass the media table that nl.scan returns")
        said: dict[str, str] = {}
        for r in self.people.values():
            for f in r["files"]:
                if said.get(f["id"]) != "no":
                    said[f["id"]] = r["consent"]
        out = table.copy()
        out["consent"] = [said.get(i, "") for i in out["id"]]
        return out

    def save(self, path: str | os.PathLike[str], *, overwrite: bool = False) -> Path:
        """Write the register as JSON. It names people: keep it private. Never inside a folder of originals."""
        from . import config
        from .plan import check_write, json_with
        p = check_write(path, overwrite=overwrite, ours=json_with("consent_format", "people"))
        config.write_text_atomic(p, json.dumps({"consent_format": FORMAT, "people": self.people}, indent=1,
                                               ensure_ascii=False))
        return p

    @classmethod
    def load(cls, path: str | os.PathLike[str]) -> Register:
        """Read a saved register. Anything that is not clearly a yes is read as a no."""
        d = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
        if not isinstance(d, dict) or d.get("consent_format") != FORMAT or not isinstance(d.get("people"), dict):
            raise ValueError(f"{path}: not a consent register this niveuler reads: give the file that Register.save wrote")
        return cls.from_people(d["people"])

    @classmethod
    def from_people(cls, raw: object) -> Register:
        """A register from its `people` mapping, as saved (also inside a timeline, 0.1.5). Anything that is not
        clearly a yes is read as a no."""
        if not isinstance(raw, dict) or len(raw) > 10000:
            raise ValueError("consent people must be an object of at most 10000 people")
        people = {}
        for who, r in raw.items():
            if not isinstance(r, dict) or not isinstance(r.get("files", []), list) or len(r.get("files", [])) > 10000:
                raise ValueError(f"consent for {str(who)[:40]!r} must be an object with a list of files")
            files = [{"id": str(f["id"]), "path": str(f.get("path", ""))} for f in r.get("files", [])
                     if isinstance(f, dict) and "id" in f]
            people[str(who)[:200]] = {"consent": "yes" if r.get("consent") == "yes" else "no",
                                      "on": str(r.get("on", ""))[:100], "note": str(r.get("note", ""))[:2000],
                                      "files": files}
        return cls(people)

    def _fields(self) -> dict[str, Any]:
        return {"people": self.people}

    def __str__(self) -> str:
        rows = [f"  {who}: {r['consent']} ({len(r['files'])} files, {r['on']})" for who, r in self.people.items()]
        return "\n".join([f"consent recorded for {len(self.people)}", *rows])


def _has_face(path: Path) -> bool:
    """Whether a face is found in a still, or in five frames of a clip; a file that is neither has none."""
    from . import _probe, scoring
    kind = _probe.kind_of(path)
    if kind == "video":
        from ._performance import _faces_in
        from .effects import _video_info
        info = _video_info(path)
        return any(_faces_in(path, info["dur"], info["w"], info["h"]))
    if kind != "photo":
        return False
    detector = scoring._detector()  # type: ignore[no-untyped-call]
    with Image.open(path) as im:
        rgb = im.convert("RGB")
    rgb.thumbnail((640, 640))
    detector.setInputSize(rgb.size)
    _, found = detector.detect(np.ascontiguousarray(np.asarray(rgb)[..., ::-1]))
    return found is not None and len(found) > 0


def _used(timeline: Timeline) -> set[str]:
    """The content fingerprint of every file the cut uses."""
    items: list[Any] = [*timeline.shots, *timeline.songs, *timeline.cues, *timeline.voices, *timeline.layers]
    if timeline.music is not None:
        items.append(timeline.music)
    paths = {Path(x.source) for x in items}
    return {sha256(p) for p in paths if p.is_file()}

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Notes as data (0.1.4): what a result had to compromise on, in words a person reads and a kind code matches.

A `Note` is a string, so everything that printed, compared or searched notes before still works, and saved cuts
from earlier versions load as plain notes. It also carries a `kind` (a short dotted name such as "mix.limited")
and any numbers behind the words, so code asks `nl.notes.of(tl.notes, "mix.quiet")` instead of searching for
wording that a later edit might change (the 0.1.3 code review). `to_dict()` gives an agent both.

    >>> n = nl.notes.Note("limited peaks by up to 1.2 dB to stay under -1 dBFS", "mix.limited", depth_db=1.2)
    >>> n.kind, n.data["depth_db"], "dBFS" in n
    ('mix.limited', 1.2, True)
"""
from __future__ import annotations

from collections.abc import Iterable

PLAIN = "note"      # the kind of a note written as a bare string


class Note(str):
    """A note's words, with a kind and the numbers behind them. Compares and prints as its words."""

    kind: str
    data: dict

    def __new__(cls, words: str, kind: str = PLAIN, **data) -> Note:
        if not isinstance(kind, str) or not kind:
            raise ValueError("a note's kind is a short name such as \"mix.limited\"")
        n = super().__new__(cls, words)
        n.kind, n.data = kind, dict(data)
        return n

    def __reduce__(self):                               # copies and pickles keep the kind
        return (_rebuild, (str(self), self.kind, self.data))

    def to_dict(self) -> dict:
        """The note for code and agents: {"kind", "words"}, and "data" when it has numbers."""
        return {"kind": self.kind, "words": str(self), **({"data": self.data} if self.data else {})}


def _rebuild(words, kind, data):
    return Note(words, kind, **data)


def kind_of(note) -> str:
    """A note's kind; "note" for a plain string."""
    return getattr(note, "kind", PLAIN)


def of(notes: Iterable, *kinds: str) -> list:
    """The notes of these kinds, in order. A kind ending in "." matches a family: of(notes, "mix.")."""
    return [n for n in notes if _match(kind_of(n), kinds)]


def without(notes: Iterable, *kinds: str) -> list:
    """The notes not of these kinds, in order."""
    return [n for n in notes if not _match(kind_of(n), kinds)]


def _match(kind: str, kinds: tuple) -> bool:
    return any(kind == k or (k.endswith(".") and kind.startswith(k)) for k in kinds)


def load(raw) -> Note:
    """A note from a saved cut: a string (any version) or {"kind", "words", "data"} (0.1.4)."""
    if isinstance(raw, dict):
        words, kind, data = raw.get("words"), raw.get("kind", PLAIN), raw.get("data", {})
        if not isinstance(words, str) or not isinstance(kind, str) or not kind or not isinstance(data, dict):
            raise ValueError("a saved note is a string or {\"kind\": ..., \"words\": ...}")
        return Note(words[:2000], kind[:100], **{str(k)[:100]: v for k, v in list(data.items())[:20]})
    return Note(str(raw)[:2000])


def save(note) -> str | dict:
    """A note as a saved cut keeps it: plain notes as strings, so earlier versions can read them."""
    return note.to_dict() if kind_of(note) != PLAIN else str(note)


KIND = __import__("re").compile(r"[a-z][a-z0-9_]*(\.[a-z0-9_]+)+")


def accepts(rule: dict, note) -> bool:
    """Whether an acceptance matches a note: a kind ("layer.safe", or a family "layer."), or the exact words."""
    m = rule["match"]
    if rule.get("by") == "kind":
        return _match(kind_of(note), (m,))
    return str(note) == m


class NoteList(list):
    """A timeline's notes (0.1.4): a list like any other, except that a note the person has accepted with a reason
    (`tl.accept`) is held back from it and kept in `silenced` with that reason, so nothing is lost or hidden."""

    def __init__(self, rules, items: Iterable = ()):
        super().__init__()
        self.rules = rules              # a callable giving the timeline's current acceptances
        self.silenced: list[dict] = []
        self.extend(items)

    def _why(self, note):
        return next((r["why"] for r in self.rules() if accepts(r, note)), None)

    def append(self, note) -> None:
        """Add a note, or hold it back in `silenced` when it has been accepted."""
        why = self._why(note)
        if why is None:
            super().append(note)
        elif not any(s["words"] == str(note) for s in self.silenced):
            self.silenced.append({"kind": kind_of(note), "words": str(note), "why": why})

    def extend(self, notes: Iterable) -> None:
        """Add notes, holding back the accepted ones."""
        for n in notes:
            self.append(n)

    def __iadd__(self, notes):  # type: ignore[misc]
        self.extend(notes)
        return self

    def insert(self, i, note) -> None:
        """Insert a note, or hold it back when it has been accepted."""
        if self._why(note) is None:
            super().insert(i, note)
        else:
            self.append(note)

    def __setitem__(self, i, value) -> None:
        """`notes[:] = [...]` replaces them all, still holding back accepted notes; one item set as usual."""
        if isinstance(i, slice) and i == slice(None):
            self.clear()
            self.extend(value)
        else:
            super().__setitem__(i, value)

    def refilter(self) -> None:
        """Apply acceptances made after these notes were written."""
        kept = list(self)
        self.clear()
        self.extend(kept)

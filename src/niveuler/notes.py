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

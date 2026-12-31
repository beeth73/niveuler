# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Where a word may be broken (issue #8): between grapheme clusters, never inside one, and never inside a conjunct
of an Indic script. The rules of Unicode's clusters that matter for captions, from `unicodedata` alone."""
from __future__ import annotations

import unicodedata

JOINERS = "\u200c\u200d"


def _extends(c: str) -> bool:
    """Marks, joiners, Thai and Lao sara am, emoji skin tones and tag characters belong to what is before them."""
    return (unicodedata.category(c).startswith("M") or c in JOINERS or c in "\u0e33\u0eb3"
            or "\U0001f3fb" <= c <= "\U0001f3ff" or "\U000e0020" <= c <= "\U000e007f")


def clusters(text: str) -> list[str]:
    """The text as its clusters, in order. A virama (halant) keeps the consonant after it, so a conjunct stays whole."""
    out: list[str] = []
    flags = 0                                              # regional indicators in the cluster: a flag is two
    for c in text:
        flag = "\U0001f1e6" <= c <= "\U0001f1ff"
        if out:
            prev = out[-1]
            bare = prev.rstrip(JOINERS)
            joined = (bool(bare) and unicodedata.combining(bare[-1]) == 9 and unicodedata.category(c) == "Lo")
            emoji = prev.endswith("\u200d") and unicodedata.category(c) == "So"
            if _extends(c) or joined or emoji or (flag and flags == 1):
                out[-1] += c
                flags += flag
                continue
        out.append(c)
        flags = int(flag)
    return out

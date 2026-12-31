# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Critic tiers (0.1.5, the outside review's ask): each review issue says whether it was measured, is an editorial rule
a film may break, or is a model's opinion."""
import niveuler as nl
from niveuler.critique import BASES, basis_of


def test_each_kind_rests_on_one_basis():
    assert basis_of("loudness") == basis_of("freeze") == basis_of("flash") == "measured"
    assert basis_of("jump cut") == basis_of("repeat") == basis_of("wall of music") == "rule"
    assert basis_of("model: pacing") == "model"
    assert basis_of("something new") == "rule"
    assert set(BASES) == {"measured", "rule", "model"}


def test_a_review_shows_the_basis_of_each_issue():
    tl = nl.Timeline(size=(320, 180), fps=25)
    tl.add(nl.example("photo"), seconds=0.2)                       # a flash: measured
    tl.add(nl.example("photo"), seconds=2.0)                       # the same still again: a jump cut, a rule
    r = tl.review()
    b = dict(zip(r.by_basis.kind, r.by_basis.basis))
    assert b["flash"] == "measured" and b["jump cut"] == "rule"
    assert "[measured]" in str(r) and "[rule]" in str(r)
    assert list(r.issues.columns) == ["start_s", "end_s", "severity", "kind", "detail"]   # the table itself unchanged

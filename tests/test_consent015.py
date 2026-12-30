# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Consent per person or source, checked before a render (0.1.5, #9)."""
import shutil

import pytest

import niveuler as nl
from niveuler import consent


@pytest.fixture
def cut():
    return nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=2)


def test_a_no_refuses_the_render_and_the_manifest(cut, tmp_path):
    people = consent.Register().record("B", False, sources=nl.example("photo"))
    assert [n for n in people.check(cut) if "B said no" in str(n)]
    with pytest.raises(consent.ConsentRefused):
        people.plan(cut, tmp_path / "f.mp4")
    with pytest.raises(consent.ConsentRefused):
        people.manifest(cut)
    assert not (tmp_path / "f.mp4").exists()


def test_a_renamed_copy_is_still_refused(tmp_path):
    original = nl.example("photo")
    copy = tmp_path / ("other name" + original.suffix)
    shutil.copy(original, copy)
    people = consent.Register().record("B", False, sources=original)
    assert people.check(nl.Timeline(size=(320, 180)).add(copy, seconds=2))


def test_a_yes_is_written_into_the_manifest_and_kept(cut, tmp_path):
    people = consent.Register().record("A", True, sources=[nl.example("photo")], note="asked")
    people.record("C", False, sources=[nl.example("portrait")])           # not in this cut
    m = people.manifest(cut)
    assert [c["who"] for c in m.consent] == ["A"]
    assert nl.Manifest.load(m.save(tmp_path / "m.json")).consent == m.consent
    again = consent.Register.load(people.save(tmp_path / "c.json"))
    assert again.people == people.people and "A: yes" in str(again)


def test_anything_but_a_clear_yes_is_a_no(tmp_path):
    f = tmp_path / "c.json"
    f.write_text('{"consent_format": 1, "people": {"D": {"consent": "maybe", "files": []}}}', encoding="utf-8")
    assert consent.Register.load(f).people["D"]["consent"] == "no"
    with pytest.raises(ValueError):
        consent.Register().record("D", "yes")

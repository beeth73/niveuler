# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""What 0.1.5 keeps on a timeline beside its shots, wired in: consent asked by tl.plan itself (#9), client notes
(#17) and consent saved and read back with the cut."""
import shutil

import pytest

import niveuler as nl
from niveuler.consent import ConsentRefused, Register


def _tl(tmp_path):
    p = tmp_path / "dance.jpg"
    shutil.copy(nl.example("photo"), p)
    tl = nl.Timeline(size=(320, 180), fps=25)
    tl.add(str(p), seconds=2.0)
    return tl, p


def test_tl_plan_itself_refuses_a_file_of_someone_who_said_no(tmp_path):
    tl, p = _tl(tmp_path)
    tl.consent = Register().record("B", False, sources=[str(p)])
    with pytest.raises(ConsentRefused):
        tl.plan(tmp_path / "f.mp4")
    tl.consent = Register().record("B", True, sources=[str(p)])
    tl.plan(tmp_path / "f.mp4")                                    # a yes: planned


def test_consent_and_client_notes_are_saved_with_the_cut(tmp_path):
    tl, p = _tl(tmp_path)
    tl.consent = Register().record("B", False, sources=[str(p)])
    notes = tmp_path / "client.csv"
    notes.write_text("time,note,who\n0:01,warmer here,R\n", encoding="utf-8")
    tl.notes_import(notes)
    tl.decline(1, "the night is meant to be cold")
    back = nl.Timeline.load(tl.save(tmp_path / "cut.json"))
    assert back.client_notes == tl.client_notes and back.client_notes[0]["status"] == "declined"
    with pytest.raises(ConsentRefused):
        back.plan(tmp_path / "f.mp4")


def test_a_cut_without_them_saves_as_before(tmp_path):
    tl, _ = _tl(tmp_path)
    d = tl.to_dict()
    assert "cues" not in d and "client_notes" not in d and "consent" not in d


def test_the_manifest_records_the_vow_and_the_consent_kept_with_the_cut(tmp_path):
    tl, p = _tl(tmp_path)
    tl.add(str(p), seconds=2.0)
    tl.dissolve([1], seconds=0.4)
    tl.vow = nl.vow("no dissolves")
    tl.vow_reasons = {"no dissolves": "one memory melts"}
    tl.consent = Register().record("B", True, sources=[str(p)])
    m = tl.manifest()
    assert m.vow["kept"] is False and m.vow["rows"][0]["reason"] == "one memory melts"
    assert m.consent[0]["who"] == "B" and m.consent[0]["consent"] == "yes"
    back = nl.Manifest.load(m.save(tmp_path / "cut.manifest.json"))
    assert back.vow == m.vow and back.consent == m.consent

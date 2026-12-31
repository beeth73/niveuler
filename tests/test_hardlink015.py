# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""A hard link to an original, saved over with overwrite=True, leaves the original alone (0.1.5).

Found by the path tests on the second machine: the contact sheet and the grade preview opened the existing file and
wrote into it, so the bytes went through the link into the original in a protected folder. Every save now writes a
new file beside it and renames it into place, which replaces the link and never touches the other name."""
import os

import pytest

import niveuler as nl


@pytest.fixture
def linked(tmp_path):
    originals = tmp_path / "originals"
    originals.mkdir()
    from PIL import Image
    Image.new("RGB", (32, 24), (200, 30, 30)).save(originals / "a.png")
    nl.scan(originals)
    link = tmp_path / "out" / "link.png"
    link.parent.mkdir()
    try:
        os.link(originals / "a.png", link)
    except OSError:
        pytest.skip("this filesystem cannot make hard links")
    before = (originals / "a.png").read_bytes()
    yield link
    assert (originals / "a.png").read_bytes() == before, "the original changed through the hard link"
    nl.plan.unprotect(originals)


def test_contact_sheet_does_not_write_through_a_hard_link(linked):
    ex = nl.scan(nl.example("folder"))
    nl.look(ex[ex.kind == "photo"]).save(str(linked), overwrite=True)
    assert linked.stat().st_nlink == 1


def test_grade_preview_does_not_write_through_a_hard_link(linked):
    nl.grade.make("noir").preview(nl.example("photo")).save(str(linked), overwrite=True)
    assert linked.stat().st_nlink == 1

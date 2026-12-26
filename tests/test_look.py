# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import io
import json

import pytest
from PIL import Image

import niveuler as nl
from niveuler.plan import PlanRefused


def test_sheet_lists_every_item_with_number_and_id(media):
    lib = nl.scan(media)
    sheet = nl.look(lib)
    assert len(sheet.items) == len(lib) and list(sheet.items.n) == list(range(1, len(lib) + 1))
    assert (sheet.items.short_id == lib.id.str[:6].values).all()
    text = str(sheet)
    assert "#1" in text and lib.id.iloc[0][:6] in text
    json.dumps(sheet.to_dict())


def test_a_filtered_slice_keeps_its_root(media):
    lib = nl.scan(media, probe=False)
    photos = lib[lib.kind == "photo"]
    sheet = nl.look(photos)
    assert set(sheet.items.kind) == {"photo"} and (sheet.items.note == "").all()


def test_png_for_notebooks_and_agents(media):
    sheet = nl.look(nl.scan(media, probe=False), size=120, cols=3)
    im = Image.open(io.BytesIO(sheet._repr_png_()))
    assert im.format == "PNG" and im.width == 3 * 130 + 10


def test_unreadable_files_get_a_placeholder_and_a_note(media):
    (media / "broken.jpg").write_bytes(b"nope")
    sheet = nl.look(nl.scan(media, probe=False))
    row = sheet.items.set_index("path").loc["broken.jpg"]
    assert row.note == "CannotDecode"


def test_limit_counts_what_is_left_out(media):
    sheet = nl.look(nl.scan(media, probe=False), limit=2)
    assert len(sheet.items) == 2 and sheet.truncated > 0 and "more not shown" in str(sheet)


def test_save_is_planned_and_cannot_touch_originals(media, tmp_path):
    lib = nl.scan(media, probe=False)
    sheet = nl.look(lib)
    with pytest.raises(PlanRefused, match="holds originals"):
        sheet.save(media / "sheet.png")
    assert not (media / "sheet.png").exists()
    p = sheet.plan_save(tmp_path / "sheet.png")
    assert "nothing written yet" in str(p) and not (tmp_path / "sheet.png").exists()
    p.apply()
    with Image.open(tmp_path / "sheet.png") as im:
        assert im.size == sheet.image.size
    assert sheet.to_dict()["saved_to"] == str((tmp_path / "sheet.png").resolve())


def test_empty_selection(media):
    lib = nl.scan(media, probe=False)
    sheet = nl.look(lib[lib.kind == "nothing"])
    assert len(sheet.items) == 0 and "0 items" in str(sheet)

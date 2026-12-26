# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import json

import pytest

import niveuler as nl
from niveuler.manifest import Manifest, diff


def make_cut(lib, name="v1"):
    lib = lib.set_index("path", drop=False)
    m = Manifest(name)
    m.add_shot(lib.loc["trip/fort.jpg"], at_s=0.0, out_s=2.4, recipe={"grade": "natural"}, note="opening")
    m.add_shot(lib.loc["portrait.jpg"], at_s=2.4, out_s=1.8)
    return m


def test_save_load_roundtrip(media, tmp_path):
    lib = nl.scan(media, probe=False)
    m = make_cut(lib)
    p = m.save(tmp_path / "cuts" / "v1.json")
    back = Manifest.load(p)
    assert back.to_dict() == m.to_dict()
    assert json.loads(p.read_text())["format"] == 1


def test_outputs_are_verified_by_checksum(media, tmp_path):
    out = tmp_path / "film.bin"
    out.write_bytes(b"render")
    m = make_cut(nl.scan(media, probe=False))
    m.add_output(out, preset="instagram")
    assert m.verify() == []
    out.write_bytes(b"render, re-exported")
    assert m.verify() == [f"{out}: changed since it was recorded"]
    out.unlink()
    assert m.verify() == [f"{out}: missing"]


def test_add_output_replaces_the_same_path(media, tmp_path):
    out = tmp_path / "film.bin"
    out.write_bytes(b"a")
    m = Manifest("x")
    m.add_output(out)
    out.write_bytes(b"b")
    m.add_output(out)
    assert len(m.outputs) == 1 and m.verify() == []


def test_resolve_follows_renamed_files(media):
    m = make_cut(nl.scan(media, probe=False))
    (media / "trip" / "fort.jpg").rename(media / "fort_final.jpg")
    (media / "portrait.jpg").unlink()
    r = m.resolve(nl.scan(media, probe=False)).set_index("note")
    assert r.at["opening", "now_path"] == "fort_final.jpg" and r.at["opening", "moved"]
    assert r.loc[r.index != "opening", "now_path"].isna().all()


def test_diff_between_versions(media):
    lib = nl.scan(media, probe=False)
    a = make_cut(lib, "v1")
    b = make_cut(lib, "v2")
    b.shots[0].recipe = {"grade": "natural", "glint": "260,0"}
    b.shots[1].at_s = 3.0
    b.add_shot(lib.set_index("path", drop=False).loc["black.png"], at_s=5.0, out_s=1.0)
    d = diff(a, b).set_index("path")
    assert d.at["black.png", "change"] == "added"
    assert "recipe changed" in d.at["trip/fort.jpg", "detail"]
    assert "moved 2.40 -> 3.00 s" in d.at["portrait.jpg", "detail"]
    assert diff(a, a).empty


def test_load_refuses_unknown_format(tmp_path):
    p = tmp_path / "m.json"
    p.write_text(json.dumps({"format": 99, "name": "x", "shots": [], "outputs": []}))
    with pytest.raises(ValueError, match="format 99"):
        Manifest.load(p)

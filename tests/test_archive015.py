# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Restoration records and museum labels (0.1.5, #19)."""
import pytest
from PIL import Image

import niveuler as nl
from niveuler import archive


def test_a_restoration_is_written_into_the_manifest(tmp_path):
    a, b = tmp_path / "old.wav", tmp_path / "clean.wav"
    a.write_bytes(b"old")
    b.write_bytes(b"clean")
    record = archive.restoration(a, b, "hiss reduced at 40%", "speed corrected")
    assert "hiss reduced" in str(record) and record.to_dict()["kind"] == "restoration"
    m = nl.Manifest("cut")
    m.add_restoration(record)
    again = nl.Manifest.load(m.save(tmp_path / "m.json"))
    assert again.restorations == m.restorations and again.restorations[0]["done"] == list(record.done)
    assert "restorations" not in nl.Manifest("bare").to_dict()


def test_a_record_of_nothing_is_refused(tmp_path):
    a = tmp_path / "old.wav"
    a.write_bytes(b"old")
    with pytest.raises(ValueError, match="what was done"):
        archive.restoration(a, a)
    with pytest.raises(ValueError, match="byte for byte"):
        archive.restoration(a, a, "cleaned")
    with pytest.raises(FileNotFoundError):
        archive.restoration(a, tmp_path / "none.wav", "cleaned")


def test_the_label_sits_under_the_photograph_not_on_it(tmp_path):
    p = tmp_path / "p.png"
    Image.new("RGB", (400, 300), (200, 30, 30)).save(p)
    got = archive.label("A red print", p, date="1930", place="Bombay", source="album", frame=(640, 480))
    assert got.size == (640, 480) and got.mode == "RGB"
    red = [y for y in range(480) if got.getpixel((320, y)) == (200, 30, 30)]
    dark = [y for y in range(480) for x in range(0, 640, 2) if sum(got.getpixel((x, y))) < 200]
    assert red and dark and min(dark) > max(red)
    assert len(red) <= 300                                  # never enlarged


def test_labels_without_a_picture_and_bad_labels():
    assert archive.label("Only words", frame=(320, 320)).size == (320, 320)
    with pytest.raises(ValueError):
        archive.label("   ")
    with pytest.raises(ValueError):
        archive.label("x" * 201)

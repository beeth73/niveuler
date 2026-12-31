# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Compositing passes (#18), on drawn pictures."""
import pytest
from PIL import Image

from niveuler import masks


def test_the_passes_go_back_together(tmp_path):
    Image.new("RGB", (60, 40), (200, 200, 200)).save(tmp_path / "plate.png")
    m = masks.shape((60, 40), "rect", box=(10, 10, 30, 30))
    masks.apply(Image.new("RGB", (60, 40), (10, 90, 10)), m).save(tmp_path / "cut.png")
    plan = masks.passes(tmp_path / "plate.png", tmp_path / "cut.png", tmp_path / "out", offset=(10, 0), softness=0)
    assert not (tmp_path / "out").exists()
    plan.apply()
    got = Image.open(tmp_path / "out" / "composite.png")
    assert got.getpixel((20, 20)) == (10, 90, 10)                 # the figure
    assert got.getpixel((35, 20)) == (100, 100, 100)              # its shadow, half as bright
    assert got.getpixel((50, 5)) == (200, 200, 200)               # the plate
    with pytest.raises(Exception, match="already exists"):
        masks.passes(tmp_path / "plate.png", tmp_path / "cut.png", tmp_path / "out").apply()


def test_sizes_must_agree(tmp_path):
    Image.new("RGB", (8, 8)).save(tmp_path / "a.png")
    Image.new("RGBA", (9, 8)).save(tmp_path / "b.png")
    with pytest.raises(ValueError, match="resize one"):
        masks.passes(tmp_path / "a.png", tmp_path / "b.png", tmp_path / "o")

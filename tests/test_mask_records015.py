# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Masks are written down (#18): with the cut-out, and in the manifest."""
import numpy as np
import pytest

import niveuler as nl
from niveuler import masks


def test_a_cutout_carries_its_record_into_a_manifest(tmp_path):
    m = masks.shape((40, 30), "rect", box=(5, 5, 20, 20))
    made = masks.record(m, "shape", kind="rect", box=[5, 5, 20, 20])
    picture = masks.apply(np.zeros((30, 40, 3), np.uint8), m)
    out = masks.save(picture, tmp_path / "figure.png", made)
    found = masks.records_of([out, tmp_path / "missing.png", "clip.mp4"])
    assert found == [{**made, "file": "figure.png"}]
    cut = nl.Manifest("cut")
    cut.masks = found
    assert nl.Manifest.load(cut.save(tmp_path / "m.json")).masks == found
    assert "masks" not in nl.Manifest("bare").to_dict()


def test_errors_say_the_fix(tmp_path):
    with pytest.raises(ValueError, match="name its file"):
        masks.record(np.zeros((2, 2)), "x", picture=np.zeros(2))
    with pytest.raises(ValueError, match="name it so"):
        masks.save(None, tmp_path / "a.jpg", {})

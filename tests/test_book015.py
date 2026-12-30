# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""A parallax move over a still, the minimum viable #18 (0.1.5): levels cut from one picture laid as layers, nearer
ones moving further, all added or none, rendered."""
import numpy as np
import pytest
from PIL import Image

import niveuler as nl

from .conftest import needs_ffmpeg


def _levels(tmp_path):
    rng = np.random.default_rng(2)
    photo = rng.integers(0, 255, (180, 320, 3), np.uint8)
    p0 = tmp_path / "back.png"
    Image.fromarray(photo).save(p0)
    m = nl.masks.shape((320, 180), "ellipse", box=(110, 50, 210, 130), feather=4)
    p1 = tmp_path / "front.png"
    nl.masks.apply(Image.fromarray(photo), m).save(p1)
    return [(str(p0), 3.0), (str(p1), 1.0)]


@needs_ffmpeg
def test_a_book_lays_levels_that_move_apart_and_renders(tmp_path):
    tl = nl.Timeline(size=(320, 180), fps=25)
    tl.add(nl.example("photo"), seconds=3.0)
    tl.book(1, _levels(tmp_path), shift=(60, 0))
    assert [x.name for x in tl.layers] == ["book 3", "book 1"]
    near, far = tl.layers[1], tl.layers[0]
    travel = lambda L: abs(L.x[1][1] - L.x[1][0])                 # noqa: E731
    assert travel(near) > 2 * travel(far)
    assert any("second copy" in str(n) for n in tl.notes)
    tl.plan(tmp_path / "b.mp4", draft=True).apply()
    assert (tmp_path / "b.mp4").stat().st_size > 0


def test_a_book_is_added_whole_or_not_at_all(tmp_path, monkeypatch):
    from niveuler import _layers
    tl = nl.Timeline(size=(320, 180), fps=25)
    tl.add(nl.example("photo"), seconds=3.0)
    monkeypatch.setattr(_layers, "MAX_LAYERS", 1)
    with pytest.raises(ValueError, match="room for"):
        tl.book(1, _levels(tmp_path))
    assert tl.layers == []

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Keyframed masks and a cut from a still (#18), on drawn pictures."""
import numpy as np
import pytest

import niveuler as nl


def test_a_shape_follows_its_keyframes():
    frames = list(nl.masks.moving_shape((100, 60), "rect", 1.0, 5, x=[[0, 1], [20, 80]], y=30, width=20, height=20))
    centres = [np.nonzero(f > 0.5)[1].mean() for f in frames]
    assert len(frames) == 5 and centres == sorted(centres)
    assert centres[0] == pytest.approx(19.5, abs=1) and centres[-1] == pytest.approx(67.5, abs=1)


def test_a_key_keeps_the_figure_and_drops_a_speck():
    picture = np.zeros((40, 40, 3), np.uint8)
    picture[..., 1] = 255
    picture[10:30, 10:30] = (200, 40, 40)
    picture[2, 2] = (200, 40, 40)
    m = nl.masks.cut(picture, background="#00ff00", feather=0)
    assert m[20, 20] == 1 and m[2, 2] == 0 and m[0, 39] == 0


@pytest.mark.parametrize("call, said", [
    (lambda: nl.masks.cut(np.zeros((4, 4))), "one of the two"),
    (lambda: nl.masks.moving_shape((10, 10), "polygon", 1, 5, x=1, y=1, width=1, height=1), "use shape"),
    (lambda: nl.masks.moving_shape((10, 10), "rect", 900, 25, x=1, y=1, width=1, height=1), "in parts"),
])
def test_errors_say_the_fix(call, said):
    with pytest.raises(ValueError, match=said):
        call()

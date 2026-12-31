# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Which way things move (#12): frames drawn in numpy, without OpenCV."""
import numpy as np
import pytest

from niveuler import _proposals as pr


def _noise():
    return np.random.default_rng(0).random((pr.FH, pr.FW))


@pytest.mark.parametrize("step, way", [((0, 4), (1.0, 0.0)), ((0, -4), (-1.0, 0.0)), ((3, 0), (0.0, 1.0))])
def test_a_pan_is_read_as_a_shift(step, way):
    base = _noise()
    frames = [np.roll(base, (step[0] * k, step[1] * k), axis=(0, 1)) for k in range(4)]
    assert np.allclose(pr._direction(frames), way, atol=0.05)


def test_a_thing_crossing_a_still_frame():
    frames = []
    for k in range(4):
        f = np.zeros((pr.FH, pr.FW))
        f[30:42, 20 + 12 * k:30 + 12 * k] = 1.0
        frames.append(f)
    got = pr._direction(frames)
    assert got is not None and got[0] > 0.9


def test_nothing_moving_has_no_direction():
    assert pr._direction([_noise()] * 4) is None

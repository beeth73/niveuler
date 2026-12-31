# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Multicam angle choice by sound (#7): made-up envelopes, no media."""
import numpy as np

from niveuler import _sync

R = _sync.ENV_RATE


def _envelope(loud, seconds=12, soft=0.05, strong=0.5):
    e = np.full(seconds * R, soft)
    for a, b in loud:
        e[a * R:b * R] = strong
    return _sync._activity(e)


def test_an_accompanists_solo_gets_their_angle():
    shots = _sync._choose(np.stack([_envelope([(0, 5), (9, 12)]), _envelope([(5, 9)])]), 2 * R)
    assert [a for a, _, _ in shots] == [0, 1, 0]
    assert abs(shots[1][1] - 5 * R) <= R and abs(shots[2][1] - 9 * R) <= R
    assert shots[0][1] == 0 and shots[-1][2] == 12 * R
    assert all(b - a >= 2 * R for _, a, b in shots)


def test_angles_that_sound_alike_give_one_shot():
    same = _envelope([(3, 6)])
    assert len(_sync._choose(np.stack([same, same]), 2 * R)) == 1

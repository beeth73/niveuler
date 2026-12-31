# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Call and answer among three (#16), on made-up loudness."""
import numpy as np

from niveuler import _sync


def test_three_voices_take_turns_and_a_blip_is_absorbed():
    env = np.full((3, 900), 0.1)
    env[0, :300] = env[1, 300:600] = env[2, 600:] = 1.0
    env[1, 100:110] = 2.0
    shots = _sync._turns(env, 150)
    assert [s[0] for s in shots] == [0, 1, 2] and shots[0][1] == 0 and shots[-1][2] == 900
    assert _sync._exchanges(shots, ["a", "b", "c"]) == "b answers a 1x, c answers b 1x"
    assert "no one answers" in _sync._exchanges(shots[:1], ["a"])

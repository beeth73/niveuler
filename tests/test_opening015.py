# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""An empty opening (#17), from made-up frames and sound."""
import numpy as np

from niveuler._opening import SR, judge_opening


def test_only_a_still_silent_untitled_start_is_noted():
    still, silent = np.zeros((12, 36, 64)), np.zeros(3 * SR)
    moving = still.copy()
    moving[6:] = 1.0
    assert judge_opening(still, silent)[3] == "empty opening"
    assert judge_opening(still, None, titles_at=[5.0]) is not None
    assert judge_opening(still, None, titles_at=[1.0]) is None
    assert judge_opening(moving, silent) is None
    assert judge_opening(still, 0.3 * np.sin(np.arange(3 * SR))) is None

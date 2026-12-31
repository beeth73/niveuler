# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Burned-in cues honour their place (#15). Geometry only; no media."""
from niveuler import text


def test_top_and_bottom_stay_inside_the_frame():
    frame, cue = (1080, 1920), (600, 100)
    top, bottom = text._cue_at(frame, cue, "top"), text._cue_at(frame, cue, "bottom")
    assert top[0] == bottom[0] and top[1] < 1920 // 2 < bottom[1] and bottom[1] + 100 <= 1920

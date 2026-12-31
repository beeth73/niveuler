# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""FFmpeg failures say the cause and the fix (0.1.5)."""
from niveuler import _ff


def test_known_failures_name_a_cause_and_a_fix_and_keep_ffmpegs_words():
    m = _ff.explain("FFmpeg could not render the cut", "x.mp4: No space left on device")
    assert "the disk is full" in m and "Fix: free some space" in m and "FFmpeg said: x.mp4" in m
    m = _ff.explain("FFmpeg could not render the cut", "Decoder (codec foo) not found for input stream #0:0")
    assert "cannot read one of the source formats" in m
    m = _ff.explain("FFmpeg could not render the cut", "[in#0] moov atom not found")
    assert "damaged or not finished copying" in m


def test_an_unknown_failure_points_to_doctor_and_the_tracker():
    m = _ff.explain("FFmpeg could not lay the title", "something new")
    assert "niveuler doctor" in m and "issues" in m and m.endswith("something new")
    assert "FFmpeg said" not in _ff.explain("FFmpeg could not lay the title", "")

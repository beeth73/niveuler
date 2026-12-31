# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Tapping verse times (#15), with a made-up clock and keyboard."""
import pytest

import niveuler as nl


def test_each_enter_is_a_time_and_verses_takes_them():
    ticks = iter([100.0, 101.5, 104.0, 104.0])
    shown = []
    taps = nl.captions.tap(["one", "two"], clock=lambda: next(ticks), ask=lambda p: shown.append(p) or "")
    assert taps == [1.5, 4.0, 4.001] and "one" in shown[1]
    assert list(nl.captions.verses(["one", "two"], taps).start_s) == [1.5, 4.0]


def test_stopping_says_what_to_do():
    def stop(_):
        raise EOFError

    with pytest.raises(ValueError, match="run tap again"):
        nl.captions.tap(["one"], ask=stop)

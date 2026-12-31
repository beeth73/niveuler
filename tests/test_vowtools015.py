# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The vow binds the agent tools (#9). No media: shots made by hand."""
import pytest

import niveuler as nl
from niveuler._vow import refusal
from niveuler.timeline import Shot
from niveuler.tools import ToolError, _keeps_vow


def test_a_broken_vow_is_refused_with_the_rule_and_the_fix():
    tl = nl.Timeline()
    tl.shots = [Shot("a.png", 0.0, 2.0, still=True, sound=False)]
    assert refusal(tl) == ""
    tl.vow = nl.vow("no shot under 4 s")
    with pytest.raises(ToolError, match="no shot under 4 s.*Change the cut"):
        _keeps_vow(tl)
    tl.vow_reasons = {"no shot under 4 s": "one flash, meant"}
    _keeps_vow(tl)

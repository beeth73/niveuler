# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""CI fails on a rising skip count (0.1.5, #22)."""
from .conftest import too_many_skips


def test_more_skips_than_the_limit_fail_and_no_limit_never_does():
    assert too_many_skips(9, "12") == ""
    assert "over NIVEULER_MAX_SKIPS=12" in too_many_skips(13, "12")
    assert too_many_skips(500, None) == ""

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""A refusal ends with what to do (#6). No media."""
import pytest

from niveuler.plan import PlanRefused


@pytest.mark.parametrize("problem, said", [("x already exists", "overwrite=True"),
                                           ("x is inside y, which holds originals", "outside the folder"),
                                           ("needs about 2 GB but only 1 GB is free", "free some disk space"),
                                           ("ffmpeg is missing", "make the plan again")])
def test_a_refused_plan_says_what_to_do(problem, said):
    assert said in str(PlanRefused([problem])).split("\n")[-1]

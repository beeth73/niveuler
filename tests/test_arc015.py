# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The grade arc (#12)."""
import pytest

from niveuler._arc import grade_arc


def test_arcs():
    assert [r["level"] for r in grade_arc("valley", 5)] == [1.0, 0.5, 0.0, 0.5, 1.0]
    assert [r["warmth"] for r in grade_arc("rise", 3, warmth=0.5)] == [-0.5, 0.0, 0.5]
    assert [r["level"] for r in grade_arc([0, 1, 1], 3)] == [0.0, 1.0, 1.0]
    assert len(grade_arc("fall", 1)) == 1


@pytest.mark.parametrize("args, said", [(("wave", 3), "use one of"), (("rise", 0), "len"), (([2, 3], 3), "such as")])
def test_errors_say_the_fix(args, said):
    with pytest.raises(ValueError, match=said):
        grade_arc(*args)

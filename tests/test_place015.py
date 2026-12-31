# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Verses kept off faces (#8, #15): boxes given by hand."""
import pandas as pd
import pytest

import niveuler as nl


def test_top_only_when_a_face_is_at_the_bottom():
    table = pd.DataFrame({"start_s": [0, 2, 4], "end_s": [2, 4, 6], "text": ["a", "b", "c"]})
    got = nl.captions.place(table, [[], [(0.4, 0.7, 0.2, 0.3)], [(0.4, 0.1, 0.2, 0.3)]])
    assert list(got.position) == ["bottom", "top", "bottom"] and "position" not in table


@pytest.mark.parametrize("kwargs, said", [({}, "pass faces="), ({"faces": [[]]}, "one list per row"),
                                          ({"faces": [], "band": 0.9}, "at most 0.5")])
def test_errors_say_the_fix(kwargs, said):
    with pytest.raises(ValueError, match=said):
        nl.captions.place(pd.DataFrame({"start_s": [0, 1], "end_s": [1, 2], "text": ["a", "b"]}), **kwargs)

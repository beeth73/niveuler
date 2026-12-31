# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Clusters are never broken (#8); two weights are compared."""
import numpy as np
import pytest

import niveuler as nl
from niveuler._graphemes import clusters


@pytest.mark.parametrize("text, parts", [
    ("\u0928\u092e\u0938\u094d\u0915\u093e\u0930", ["\u0928", "\u092e", "\u0938\u094d\u0915\u093e", "\u0930"]),
    ("\u0915\u094d\u200d\u0937", ["\u0915\u094d\u200d\u0937"]),
    ("e\u0301a", ["e\u0301", "a"]),
    ("\U0001f469\u200d\U0001f3a4!", ["\U0001f469\u200d\U0001f3a4", "!"]),
    ("\U0001f1ee\U0001f1f3\U0001f1ee\U0001f1f3", ["\U0001f1ee\U0001f1f3"] * 2),
])
def test_clusters(text, parts):
    assert clusters(text) == parts


def test_a_heavier_stroke_is_measured_heavier():
    thin, thick = np.zeros((100, 100), bool), np.zeros((100, 100), bool)
    thin[10:90, 20:28] = thick[10:90, 20:36] = True
    assert nl.captions._stem(thick) == pytest.approx(2 * nl.captions._stem(thin))
    with pytest.raises(ValueError, match="pass a sample"):
        nl.captions._stem(np.zeros((5, 5), bool))

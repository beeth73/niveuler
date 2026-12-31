# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The intensity curve (#11), on made-up shots and sound."""
import numpy as np
import pytest

from niveuler._intensity import SR, intensity_curve


def test_quick_loud_cutting_peaks_and_the_still_stretch_is_flattest():
    mix = np.concatenate([np.full(20 * SR, 0.01), np.full(4 * SR, 0.8), np.zeros(6 * SR)])
    got = intensity_curve([20.0, 1.0, 1.0, 1.0, 1.0, 6.0], mix=mix,
                          colours=[(0.5, 0.5, 0.5)] + [(1.0, 0.1, 0.1)] * 4 + [(0.2, 0.2, 0.2)])
    assert 20 <= got["peak_s"] < 24 and len(got["curve"]) == 30
    assert got["flattest"]["end_s"] <= 20 and got["series"]["sound_on"][-1] == 0.0
    assert set(intensity_curve([3.0, 1.0])["series"]) == {"cuts"}


@pytest.mark.parametrize("kwargs, said", [({"lengths": []}, "pass"), ({"lengths": [2.0], "window": 1}, "at least 2"),
                                          ({"lengths": [2.0], "colours": []}, "for each of the 1"),
                                          ({"lengths": [2.0], "mix": np.zeros(10)}, "leave mix out")])
def test_errors_say_the_fix(kwargs, said):
    with pytest.raises(ValueError, match=said):
        intensity_curve(**kwargs)

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Rhythm per act (#11): numbers worked out by hand."""
import pytest

from niveuler._actrhythm import act_rhythm


def test_two_acts():
    first, second = act_rhythm([4.0, 4.0, 4.0, 1.0, 1.0, 2.0], [12.0])
    assert (first["shots"], first["seconds"], first["median_s"], first["cuts_per_min"]) == (3, 12.0, 4.0, 15.0)
    assert (second["shots"], second["mean_s"], second["shortest_s"], second["longest_s"]) == (3, 1.333, 1.0, 2.0)
    assert (first["against_film"], second["against_film"]) == (1.333, 0.333)


def test_a_shot_belongs_to_the_act_it_starts_in():
    rows = act_rhythm([10.0, 1.0], [2.0, 5.0])
    assert [a["shots"] for a in rows] == [1, 0, 1]          # the 10 s shot is act 1's, the last starts at 10 s
    assert rows[1]["median_s"] is None and rows[1]["seconds"] == 0.0


@pytest.mark.parametrize("lengths, boundaries, said", [([], [], "positive"), ([1.0, -1.0], [], "positive"),
                                                       ([5.0], [3.0, 2.0], "rise"), ([5.0], [5.0], "the shots run")])
def test_what_cannot_be_is_refused(lengths, boundaries, said):
    with pytest.raises(ValueError, match=said):
        act_rhythm(lengths, boundaries)

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Two nights lined up, and the self-tape checks (#16). Sound is made in numpy; no file is read."""
import numpy as np
import pytest

from niveuler import _performance as pf

SR = pf.ALIGN_SR
SCALE = [220.0, 246.9, 277.2, 293.7, 329.6, 370.0, 415.3]


def _tune(lengths, gain=None):
    parts = []
    for k, (hz, s) in enumerate(zip(SCALE, lengths)):
        t = np.arange(int(s * SR)) / SR
        g = 0.3 if gain is None else gain(k, t)
        parts.append((g * np.sin(2 * np.pi * hz * t)).astype(np.float32))
    return np.concatenate(parts)


def test_a_slower_night_is_followed():
    a, b = _tune([1.0] * 7), _tune([1.0, 1.0, 1.0, 2.0, 1.0, 1.0, 1.0])
    got = pf.align_nights(a, b)
    assert not got.notes
    for t_a, t_b in ((0.5, 0.5), (2.5, 2.5), (4.5, 5.5), (6.5, 7.5)):
        assert got.at(t_a) == pytest.approx(t_b, abs=0.35), t_a
    assert got.a_s == sorted(got.a_s) and got.b_s == sorted(got.b_s)


def test_another_piece_is_noted():
    t = np.arange(6 * SR) / SR
    got = pf.align_nights(_tune([1.0] * 6), (0.3 * np.sin(2 * np.pi * 311.1 * t)).astype(np.float32))
    assert got.notes and "same piece" in got.notes[0]


def test_weave_takes_the_steadier_night_for_each_section():
    def wobble(sections):
        return lambda k, t: 0.3 * (1 - 0.9 * ((t * 1.0) % 1 > 0.5)) if k in sections else 0.3

    a, b = _tune([2.0] * 6, wobble({0, 1, 2})), _tune([2.0] * 6, wobble({3, 4, 5}))
    rows = pf.weave(pf.align_nights(a, b), [6.0]).rows
    assert [r["pick"] for r in rows] == ["b", "a"]
    assert rows[0]["seconds"] == pytest.approx(6.0, abs=0.4)
    with pytest.raises(ValueError, match="sections rise"):
        pf.weave(pf.align_nights(a, b), [50.0])


def _checks(**change):
    given = {"width": 1920, "height": 1080, "seconds": 60.0, "sound": (0.2 * np.sin(np.arange(8 * SR))), "sr": SR,
             "faces": [[(0.4, 0.2, 0.2, 0.35)]] * 5, "why_no_faces": "", "transcript": None, "name": "",
             "max_seconds": 90.0}
    given.update(change)
    return {c["check"]: c for c in pf._judge_tape(**given)}


def test_a_good_tape_and_what_is_wrong_with_a_bad_one():
    good = _checks()
    assert all(good[k]["ok"] for k in ("length", "picture", "sound level", "framing")) and good["slate"]["ok"] is None
    bad = _checks(width=640, height=360, seconds=120.0, sound=0.001 * np.ones(4 * SR),
                  faces=[[(0.0, 0.7, 0.1, 0.1)]] * 5)
    assert [bad[k]["ok"] for k in ("length", "picture", "sound level", "framing")] == [False] * 4
    assert "off to one side" in bad["framing"]["detail"]
    assert _checks(faces=None, why_no_faces="OpenCV is not installed")["framing"]["ok"] is None
    assert _checks(sound=None)["sound level"]["ok"] is False

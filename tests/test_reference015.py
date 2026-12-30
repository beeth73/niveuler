# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The reference-frame harness (#5): its SSIM, and storing then comparing frames."""
import importlib.util
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location("reference_frames",
                                              Path(__file__).parents[1] / "scripts" / "reference_frames.py")
rf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rf)


def test_ssim_is_one_for_the_same_picture_and_lower_for_a_changed_one():
    rng = np.random.default_rng(1)
    a = rng.integers(0, 200, (40, 60, 3)).astype(np.uint8)
    assert rf.ssim(a, a) == 1.0
    shifted = a.copy()
    shifted[..., 2] += 40                                               # one channel: a colour shift
    assert rf.ssim(a, shifted) < 0.98
    assert rf.ssim(a, a[:20]) == 0.0


def test_stored_frames_pass_and_another_film_fails(tmp_path, capsys):
    refs = tmp_path / "refs"
    assert rf.main([str(refs)]) == 1                                    # nothing stored yet
    assert rf.main([str(refs), "--update"]) == 0
    assert rf.main([str(refs)]) == 0
    import niveuler as nl
    other = tmp_path / "other.mp4"
    nl.Timeline(size=(640, 360), fps=25).add(nl.example("portrait"), seconds=4).plan(other).apply()
    assert rf.main([str(refs), "--film", str(other)]) == 1
    assert "FAIL" in capsys.readouterr().out

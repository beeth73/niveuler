# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""NIVEULER_REQUIRE (0.1.5, #22): what a CI job says it installed must be there, or the run fails instead of skipping."""
from pathlib import Path

from . import conftest


def test_nothing_asked_nothing_missing():
    assert conftest.missing_requirements("") == []


def test_what_is_not_here_and_what_nobody_knows_are_both_missing(monkeypatch):
    monkeypatch.setattr(conftest, "_can_shape", lambda: False)
    monkeypatch.setattr(conftest, "_imports", lambda module: module == "h5py")
    assert conftest.missing_requirements("shaping, h5py,cv2,shapping") == ["shaping", "cv2", "shapping"]


def test_the_weekly_blender_run_is_the_same_job():
    flows = Path(__file__).parent.parent / ".github" / "workflows"
    ci = (flows / "ci.yml").read_text(encoding="utf-8")
    weekly = (flows / "blender-weekly.yml").read_text(encoding="utf-8")
    steps = ci[ci.index("  blender:\n"):ci.index("  audit:\n")].split("    steps:\n")[1]
    assert weekly.split("    steps:\n")[1] == steps                        # the same checksum check and tests
    assert 'BLENDER: "5.3.1"' in weekly and 'BLENDER: "5.3.1"' in ci
    assert "schedule:" in weekly and "schedule:" not in ci

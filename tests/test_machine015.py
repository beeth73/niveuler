# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The hardware lines of doctor (#6): what each system's answer is read as. No program is needed."""
import json

from niveuler import _machine, integrations


def test_the_systems_answers_are_read():
    assert _machine.parse_cpuinfo("processor : 0\nmodel name\t: Some  CPU @ 2GHz\n") == "Some CPU @ 2GHz"
    said = "00:02.0 VGA compatible controller: Maker One (rev 0c)\n01:00.0 3D controller: Maker Two\n00:1f.3 Audio: x\n"
    assert _machine.parse_lspci(said) == ["Maker One", "Maker Two"]
    assert _machine.parse_displays(json.dumps({"SPDisplaysDataType": [{"sppci_model": "Chip"}]})) == ["Chip"]
    assert _machine.parse_displays("not json") == []


def test_a_computer_that_says_nothing_still_reports(monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("no")

    monkeypatch.setattr(_machine, "_processor", broken)
    monkeypatch.setattr(_machine, "_graphics", broken)
    monkeypatch.setattr(_machine, "_memory_gb", broken)
    found = _machine.machine()
    assert found["processor"] == "" and found["graphics"] == [] and found["memory_gb"] is None
    assert "not known" in "\n".join(_machine.lines(found))


def test_doctor_carries_the_machine():
    box = integrations.Toolbox([], [], [], {"system": "Linux", "processor": "P", "cores": 4, "memory_gb": 16.0,
                                            "graphics": []})
    assert "this computer:" in str(box) and "16 GB" in str(box) and box.to_dict()["machine"]["cores"] == 4

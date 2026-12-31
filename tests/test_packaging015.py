# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The extras pyproject.toml declares (0.1.5)."""
import sys
from pathlib import Path

import pytest

import niveuler as nl


def test_a_sofa_file_without_h5py_names_the_extra(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "h5py", None)                   # importing it now raises ImportError
    f = tmp_path / "head.sofa"
    f.write_bytes(b"not read")
    with pytest.raises(ImportError, match=r"niveuler\[sofa\]"):
        nl.spatial.hrirs(f)


def test_h5py_is_declared_as_the_sofa_extra_and_is_part_of_all():
    tomllib = pytest.importorskip("tomllib")                         # Python 3.11 and later; CI checks it on 3.13
    text = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    extras = tomllib.loads(text)["project"]["optional-dependencies"]
    assert [r for r in extras["sofa"] if r.startswith("h5py")]
    assert set(extras["sofa"]) <= set(extras["all"])


def test_the_install_page_gives_each_feature_its_minimum_version():
    root = Path(__file__).resolve().parents[1]
    page = (root / "docs" / "using" / "install.md").read_text(encoding="utf-8")
    table = page.split("## Minimum versions", 1)[1].split("\n## ", 1)[0]
    blender = ".".join(map(str, nl.scene.MIN_BLENDER))
    for need in ("FFmpeg 6.0", "FFmpeg 7.1", "FFmpeg 8", f"Blender {blender}", 'niveuler[sofa]'):
        assert need in table, need
    for name in ("README.md", "docs/using/install.md", "docs/tutorial/index.md"):    # a version, never "6+"
        text = (root / name).read_text(encoding="utf-8")
        assert "6 or later" not in text and "6+" not in text, name

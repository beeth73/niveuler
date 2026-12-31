# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The table of museum labels (#19). No media: empty files, dated by their captions."""
from pathlib import Path

import pytest

import niveuler as nl


def test_the_three_orders(tmp_path):
    for name in ("p10.jpg", "p2.jpg", "p1.jpg"):
        (tmp_path / name).write_bytes(b"")
    given = [tmp_path / n for n in ("p10.jpg", "p2.jpg", "p1.jpg")]
    said = {"p10.jpg": "The harbour, 1921", "p1.jpg": "  A   wedding, 1954 "}

    def names(order):
        return [Path(p).stem for p in nl.archive.table(given, order=order, captions=said).path]

    assert names("added") == ["p10", "p2", "p1"]
    assert names("name") == ["p1", "p2", "p10"]
    assert names("year") == ["p10", "p1", "p2"]
    rows = nl.archive.table(given, captions=said)
    assert list(rows.title) == ["The harbour, 1921", "A wedding, 1954", "p2"]
    assert rows.year.isna().tolist() == [False, False, True]


def test_an_unknown_order_is_refused(tmp_path):
    with pytest.raises(ValueError, match="order is"):
        nl.archive.table([], order="size")

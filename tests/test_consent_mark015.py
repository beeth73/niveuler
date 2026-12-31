# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The consent column of the media table (#9). No media: small files told apart by their bytes."""
import pandas as pd
import pytest

import niveuler as nl
from niveuler.catalog import sha256


def test_no_wins_and_nobody_recorded_stays_empty(tmp_path):
    files = [tmp_path / n for n in ("a.bin", "b.bin", "c.bin")]
    for f in files:
        f.write_bytes(f.name.encode())
    people = nl.consent.Register().record("A", True, sources=files[:2]).record("B", False, sources=files[1])
    table = pd.DataFrame({"path": [f.name for f in files], "id": [sha256(f) for f in files]})
    out = people.mark(table)
    assert list(out.consent) == ["yes", "no", ""]
    assert "consent" not in table.columns


def test_a_table_without_ids_is_refused():
    with pytest.raises(ValueError, match="no id column"):
        nl.consent.Register().mark(pd.DataFrame({"path": []}))

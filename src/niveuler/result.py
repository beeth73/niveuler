# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Every niveuler result answers two readers (decision D12).

A person reads `str(result)`: a short, plain verdict.
Code and AI agents read `result.to_dict()`: everything, JSON-safe, no pandas or numpy types.

Subclasses implement `__str__` and `_fields()`; `to_dict()` makes the fields JSON-safe.
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd


def plain(x):
    """Turn pandas, numpy, paths and dates into plain JSON values, recursively."""
    if isinstance(x, Result):
        return x.to_dict()
    if isinstance(x, pd.DataFrame):
        return [plain(r) for r in x.to_dict(orient="records")]
    if isinstance(x, pd.Series):
        return plain(x.to_dict())
    if isinstance(x, dict):
        return {str(k): plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set)):
        return [plain(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    if x is pd.NA or x is pd.NaT or x is None:
        return None
    if isinstance(x, (pd.Timestamp, datetime, date)):
        return x.isoformat()
    if isinstance(x, Path):
        return str(x)
    if isinstance(x, (str, int, float, bool)):
        return x
    return str(x)


class Result:
    """Base for niveuler results: `str()` for people, `to_dict()` for code and agents."""

    kind: str = "result"

    def _fields(self) -> dict:  # pragma: no cover - every subclass overrides
        raise NotImplementedError

    def to_dict(self) -> dict:
        """The result as plain data (numbers, text, lists, dicts) for code and JSON, with its `kind` and the
        same `summary` that `str()` prints.
        """
        d = plain(self._fields())
        return {"kind": self.kind, **d, "summary": str(self)}

    def to_json(self, **kw) -> str:
        """`to_dict()` as JSON text; keyword arguments go to `json.dumps` (such as `indent=2`)."""
        return json.dumps(self.to_dict(), ensure_ascii=False, **kw)

    def __str__(self) -> str:  # pragma: no cover - every subclass overrides
        raise NotImplementedError

    def __repr__(self) -> str:
        first = str(self).splitlines()[0] if str(self) else ""
        return f"<{type(self).__name__}: {first}>"

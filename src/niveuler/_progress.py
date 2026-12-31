# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Progress bars for slow steps, only when a person is watching (decision D16).

tqdm is optional (`pip install niveuler[progress]`). Bars appear only when stderr is a terminal,
so agents, logs and notebooks captured to files get no progress noise.
NIVEULER_PROGRESS=1 forces bars on, NIVEULER_PROGRESS=0 forces them off.
"""
from __future__ import annotations

import os
import sys


def enabled() -> bool:
    flag = os.environ.get("NIVEULER_PROGRESS", "")
    if flag == "0":
        return False
    try:
        import tqdm  # noqa: F401
    except ImportError:
        return False
    return flag == "1" or sys.stderr.isatty() or "ipykernel" in sys.modules   # a terminal, or a notebook (0.1.5)


def progress(iterable, *, total: int | None = None, desc: str = "", unit: str = "file"):
    """Wrap an iterable in a tqdm bar when enabled(), else return it unchanged."""
    if not enabled():
        return iterable
    from tqdm.auto import tqdm
    return tqdm(iterable, total=total, desc=desc, unit=unit, leave=False, dynamic_ncols=True)


class _NoBar:
    def update(self, n: int = 1) -> None:
        pass

    def close(self) -> None:
        pass


def bar(total: int, *, desc: str = "", unit: str = "frame"):
    """A bar to advance by hand (0.1.5, for Blender's frames): tqdm when enabled(), else one that does nothing."""
    if not enabled():
        return _NoBar()
    from tqdm.auto import tqdm
    return tqdm(total=total, desc=desc, unit=unit, leave=False, dynamic_ncols=True)

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The one warning experimental parts give when used (0.1.5). Its own module, so that the MCP client can warn
without importing nl.models, which nothing outside the experimental parts may load (test_review3)."""
import warnings

_warned: set[str] = set()


class ExperimentalWarning(UserWarning):
    """A part of niveuler used that is not yet tested against the real service it talks to (docs/project/API.md,
    "Experimental"). Silence it with `warnings.filterwarnings("ignore", category=nl.models.ExperimentalWarning)`."""


def warn_once(key: str, message: str) -> None:
    """Warn the first time `key` is used this session, never again."""
    if key not in _warned:
        _warned.add(key)
        warnings.warn(message, ExperimentalWarning, stacklevel=4)

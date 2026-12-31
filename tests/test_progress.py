# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import pytest

import niveuler as nl
from niveuler import _progress


def test_off_when_not_a_terminal(monkeypatch):
    monkeypatch.delenv("NIVEULER_PROGRESS", raising=False)
    monkeypatch.setattr(_progress.sys.stderr, "isatty", lambda: False, raising=False)
    items = [1, 2, 3]
    assert _progress.progress(items) is items  # untouched: agents and logs get no bars


def test_forced_on_and_off(monkeypatch):
    monkeypatch.setenv("NIVEULER_PROGRESS", "1")
    wrapped = _progress.progress([1, 2, 3], total=3)
    assert list(wrapped) == [1, 2, 3] and wrapped is not None
    monkeypatch.setenv("NIVEULER_PROGRESS", "0")
    items = [1]
    assert _progress.progress(items) is items


def test_works_without_tqdm(monkeypatch):
    import builtins
    real = builtins.__import__

    def no_tqdm(name, *a, **k):
        if name.startswith("tqdm"):
            raise ImportError
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", no_tqdm)
    monkeypatch.setenv("NIVEULER_PROGRESS", "1")
    assert not _progress.enabled()


def test_scan_measure_look_with_bars_forced(media, monkeypatch):
    monkeypatch.setenv("NIVEULER_PROGRESS", "1")
    lib = nl.scan(media, rehash=True)
    assert len(nl.picture.measure_all(lib)) == len(lib)
    assert len(nl.look(lib).items) == len(lib)


def test_bars_show_in_a_notebook_where_there_is_no_terminal(monkeypatch):
    """0.1.5: bars only on a terminal meant none in Jupyter, where long renders happen."""
    pytest.importorskip("tqdm")
    monkeypatch.delenv("NIVEULER_PROGRESS", raising=False)
    monkeypatch.setattr(_progress.sys.stderr, "isatty", lambda: False, raising=False)
    monkeypatch.setitem(_progress.sys.modules, "ipykernel", object())
    assert _progress.enabled()

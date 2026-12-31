# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""A `with nl.theme(...)` block is the business of the thread or task that opened it (0.1.5).

Before, the theme was one process global, so a block in one thread changed the frame, fps and loudness of a render
running in another (third-party audit, 30 Dec 2026). `set_theme` outside any block still sets the session's style
for everyone, as documented."""
import asyncio
import importlib
import sys
import threading

import pytest

import niveuler as nl

T = importlib.import_module("niveuler.theme")    # nl.theme is the `with` block; the module holds get()


def test_a_block_in_one_thread_does_not_reach_another():
    nl.set_theme()
    inside, seen = threading.Event(), {}
    done = threading.Event()

    def a():
        with nl.theme(fps=24):
            inside.set()
            done.wait(5)
            seen["a"] = T.get().fps

    def b():
        inside.wait(5)
        seen["b"] = T.get().fps
        done.set()

    ta, tb = threading.Thread(target=a), threading.Thread(target=b)
    ta.start(); tb.start(); ta.join(); tb.join()
    assert seen == {"a": 24, "b": nl.Theme().fps}


@pytest.mark.skipif(sys.version_info < (3, 11), reason="asyncio.Barrier is Python 3.11 and later")
def test_asyncio_tasks_keep_their_own_blocks():
    nl.set_theme()

    async def job(fps, both):
        with nl.theme(fps=fps):
            await both.wait()             # both blocks open at once
            fps_seen = T.get().fps
            await both.wait()             # neither closes before both have looked
            return fps_seen

    async def main():
        both = asyncio.Barrier(2)
        return await asyncio.gather(job(24, both), job(50, both))

    assert asyncio.run(main()) == [24, 50]


def test_set_theme_outside_a_block_is_the_session_style_for_every_thread():
    try:
        nl.set_theme(fps=24)
        got = {}
        t = threading.Thread(target=lambda: got.update(fps=T.get().fps))
        t.start(); t.join()
        assert got["fps"] == 24
    finally:
        nl.set_theme()


def test_set_theme_inside_a_block_ends_with_the_block():
    nl.set_theme()
    with nl.theme(fps=24):
        nl.set_theme(fps=30)
        assert T.get().fps == 30
    assert T.get().fps == nl.Theme().fps

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Run Blender headless and watch its frames arrive (0.1.5), for scenes and effects alike.

There is no total time limit unless the caller asks for one. The old limit was a budget guessed from a fast GPU, and
it stopped healthy renders on a laptop with integrated graphics (an Iris Xe at about 18 s a frame) and on machines
pausing for heat. What a limit was for is catching a Blender that hangs (a broken driver, no graphics context): this
watches for that directly, stopping Blender only when no new frame has come for STALL_S seconds or ten times its
slowest frame so far, whichever is longer.
"""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

from . import _ff, _progress

GPU_BACKENDS = ("vulkan", "opengl", "metal")
STALL_S = 600.0                    # no new frame for this long (or 10x the slowest frame) means Blender is stuck


def run(cmd: list[str], work: Path, frames: int, *, timeout: float | None, error: type[Exception],
        what: str = "the scene") -> subprocess.CompletedProcess:
    """Run `cmd`, which writes f_*.png into `work`; return its exit code with stdout and stderr together.

    NIVEULER_BLENDER_GPU picks Blender's GPU backend (vulkan, opengl or metal); unset, Blender chooses. On Iris Xe
    graphics a long carving ran at about the same speed on either. A bar shows the frames and the time left."""
    gpu = os.environ.get("NIVEULER_BLENDER_GPU", "").strip().lower()
    if gpu:
        if gpu not in GPU_BACKENDS:
            raise error(f"NIVEULER_BLENDER_GPU is {gpu!r}: set it to vulkan, opengl or metal, or leave it unset for "
                        "Blender's own choice")
        cmd = [cmd[0], "--gpu-backend", gpu, *cmd[1:]]
    log = work / "blender.log"
    t0 = last = time.time()
    seen, slowest = 0, 0.0
    problem = None
    shown = _progress.bar(frames, desc=f"Blender: {what}", unit="frame")
    with open(log, "w", encoding="utf-8", errors="replace") as out:
        p = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, start_new_session=os.name == "posix")
        try:
            while p.poll() is None:
                time.sleep(0.25)
                now = time.time()
                got = len(list(work.glob("f_*.png")))
                if got > seen:
                    shown.update(got - seen)
                    if seen:
                        slowest = max(slowest, (now - last) / (got - seen))
                    seen, last = got, now
                if timeout is not None and now - t0 > timeout:
                    problem = (f"Blender was stopped at timeout={timeout:g} s, at frame {seen} of {frames} of {what}: "
                               "leave timeout out to let a slow machine finish, or make it shorter")
                    break
                window = max(STALL_S, 10 * slowest)
                if now - last > window:
                    problem = (f"Blender wrote no new frame for {window:.0f} s after frame {seen} of {frames} of "
                               f"{what} and was stopped: it looks stuck. Update the graphics driver and Blender, and "
                               "check that this machine can render with its GPU")
                    break
        finally:
            shown.close()
            if p.poll() is None:
                _ff._kill_tree(p)
                p.wait()
    said = log.read_text(encoding="utf-8", errors="replace")
    if problem:
        tail = "\n".join(said.strip().splitlines()[-8:])
        raise error(problem + (f"\nBlender's last words:\n{tail}" if tail else ""))
    return subprocess.CompletedProcess(cmd, p.returncode, said, "")

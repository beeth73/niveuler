# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""One cut for one destination (Timeline.export; split from timeline.py in 0.1.4)."""
from __future__ import annotations


def export(tl, output, to: str | None = None, *, size=None, fps: float | None = None, video: str | None = None,
           audio: str | None = None, quality: str | None = None, draft: bool = False, overwrite: bool = False):
    import sys
    th = sys.modules["niveuler.theme"]       # the module: nl.theme is the `with` helper
    base = th.get()
    changes: dict = {}
    if to is not None:
        key = str(to).strip().lower()
        if key in th.PRESETS:
            changes.update(th.PRESETS[key])
        elif key in th.SIZES:
            changes.update({k: v for k, v in th.SIZES[key].items() if k != "about"})
        else:
            raise ValueError(f"no destination called {to!r}; presets are {', '.join(th.PRESETS)}, sizes are "
                             f"{', '.join(th.SIZES)}")
    if size is not None:
        named = size.strip().lower() if isinstance(size, str) else ""
        changes.update({k: v for k, v in th.SIZES[named].items() if k != "about"} if named in th.SIZES
                       else {"frame": th.size(size)})
    for k, v in (("fps", fps), ("video_codec", video), ("audio_codec", audio), ("quality", quality)):
        if v is not None:
            changes[k] = v
    with th.theme(base, **changes) as t:
        # only what the destination or the call names changes: a timeline's own size or rate stays otherwise
        resize = "frame" in changes or "fps" in changes
        cut = tl.copy(size=tuple(t.frame) if "frame" in changes else None,
                        fps=t.fps if "fps" in changes else None) if resize else tl
        plan = cut.plan(output, overwrite=overwrite, draft=draft)
    if cut is not tl and plan.steps:          # the render is the copy's: hand its mix and notes back
        last, run = plan.steps[-1], plan.steps[-1].run

        def back(run=run):
            out = run()
            tl.mixed = cut.mixed
            tl.notes[:] = cut.notes
            return out
        last.run = back
    return plan

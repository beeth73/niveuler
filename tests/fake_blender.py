# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""A stand-in for Blender, so the scene code (recipes, the cache, the lock, the encode, every failure) runs where
Blender is not installed, CI included. It answers `--version`, and for `-b ... -P script -- recipe.json` it writes
the frames the recipe asks for, as niveuler's real scripts do: a plain gradient that moves, transparent for a title
and opaque for a drawing or a carving. It renders nothing; the real scripts are tested where Blender is.

FAKE_BLENDER_MODE picks a failure: "fail" (exit 1 with a message), "short" (a frame missing), "stall" (hangs after two frames), "slow" (0.1 s a frame), "silent" (exit 0 with
no done.json). FAKE_BLENDER_CALLS names a file that gets a line for every render, to count them."""
import json
import os
import sys
import time
from pathlib import Path


def main(argv: list[str]) -> int:
    if "--version" in argv:
        print("Blender 9.9.9 (a stand-in for tests)")
        return 0
    recipe = json.loads(Path(argv[argv.index("--") + 1]).read_text(encoding="utf-8"))
    mode = os.environ.get("FAKE_BLENDER_MODE", "")
    if calls := os.environ.get("FAKE_BLENDER_CALLS"):
        with open(calls, "a", encoding="utf-8") as f:
            gpu = argv[argv.index("--gpu-backend") + 1] if "--gpu-backend" in argv else ""
            f.write(recipe.get("kind", "title") + (f" gpu={gpu}" if gpu else "") + "\n")
    if mode == "fail":
        print("Error: the stand-in was told to fail", file=sys.stderr)
        return 1
    import numpy as np
    from PIL import Image
    out, n, w, h = Path(recipe["out"]), int(recipe["frames"]), int(recipe["w"]), int(recipe["h"])
    alpha = recipe.get("kind", "title") not in ("drawing", "carved")
    x = np.linspace(0, 255, w)[None, :].repeat(h, axis=0)
    for k in range(1, n + 1 - (mode == "short")):
        if mode == "stall" and k == 3:
            time.sleep(3600)                                      # hangs after two frames, like a stuck driver
        if mode == "slow":
            time.sleep(0.1)                                       # steady but slow, like a weak GPU
        g = ((x + 8 * k) % 256).astype(np.uint8)
        rgb = np.stack([g, 255 - g, np.full_like(g, 90)], axis=2)
        if alpha:
            a = np.zeros((h, w), np.uint8)
            a[h // 3: 2 * h // 3, w // 4: 3 * w // 4] = 255      # words in the middle, clear around them
            Image.fromarray(np.dstack([rgb, a]), "RGBA").save(out / f"f_{k:04d}.png")
        else:
            Image.fromarray(rgb, "RGB").save(out / f"f_{k:04d}.png")
    if mode != "silent":
        (out / "done.json").write_text(json.dumps({"frames": n}), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

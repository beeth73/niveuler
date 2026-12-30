# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""What a user gets from PyPI (0.1.5): build the wheel, install it alone in a new environment and make a film with
the stable API only (consumer_film.py). It catches what tests on the source tree cannot: a module or data file left
out of the wheel, or a dependency pyproject.toml does not declare.

    python scripts/consumer_test.py          # needs FFmpeg, and the network for the dependencies
"""
import os
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="niveuler-consumer-") as tmp:
        work = Path(tmp)
        dist, env_dir, run = work / "dist", work / "env", work / "run"
        run.mkdir()
        subprocess.run([sys.executable, "-m", "pip", "wheel", "--quiet", "--no-deps", "--wheel-dir", str(dist),
                        str(REPO)], check=True)
        wheel, = dist.glob("niveuler-*.whl")
        venv.create(env_dir, with_pip=True)
        python = env_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        subprocess.run([str(python), "-m", "pip", "install", "--quiet", str(wheel)], check=True)
        # -I and a folder of its own: nothing from the source tree can be imported in place of the wheel
        env = {**os.environ, "NIVEULER_CACHE": str(work / "cache"), "NIVEULER_CONFIG": str(work / "config")}
        subprocess.run([str(python), "-I", str(REPO / "scripts" / "consumer_film.py")], cwd=run, env=env, check=True)
    print("consumer_test.py: the built wheel works")


if __name__ == "__main__":
    main()

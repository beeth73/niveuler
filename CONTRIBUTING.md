# Contributing to niveuler

Thank you for helping. niveuler is a library for making films from your own media, for people and for AI agents. These rules keep it trustworthy.

Start with [docs/project/OVERVIEW.md](docs/project/OVERVIEW.md) (what each part does) and [docs/project/HOW_IT_WORKS.md](docs/project/HOW_IT_WORKS.md) (how they fit, with diagrams). [docs/project/API.md](docs/project/API.md) says which names are stable, provisional or experimental.

## The rules the code keeps

1. **Originals are never touched.** Every write goes through a `Plan` that refuses to write inside a scanned folder. New features that write must use a plan.
2. **One lossy encode.** Intermediate files are lossless; the delivery file is encoded once.
3. **Nothing leaves the machine unless asked.** No network calls by default; media goes to a model only with `allow_media=True`; keys only from environment variables.
4. **FFmpeg goes through `niveuler._ff.run`.** It keeps inputs to local files, outputs absolute, and puts a time limit on every call. Never call `subprocess` with FFmpeg directly.
5. **Colour is sRGB / Rec.709.** Pictures are converted on the way in and tagged on the way out (D43).
6. **Every automatic choice says why**, in a note on the result.
7. **Decisions are written down.** A change of behaviour gets an entry in `docs/project/DECISIONS.md` (what, and why, with the evidence), and a trial on real material gets one in `docs/project/TRIALS.md`.

## Setting up

```bash
git clone <your fork> && cd niveuler
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
niveuler doctor          # what this machine has: FFmpeg is required for most tests
```

The tests run in three tiers:

| When | Run | Takes about |
|---|---|---|
| While working | `pytest -m "not slow" -n 4 --budget 10`, or only the tests you touched | 1 minute |
| Before a commit | `pytest -n 4`, `ruff check src tests`, `mypy`, and `python -m sphinx -W -b html docs docs/_build/html` if you changed the docs | 2 minutes |
| Before a release | the above, the notebooks (`python scripts/build_notebooks.py`), and the critic's review of them | as long as the films take |

Times are for a 16 GB laptop. `-n 4` runs four test workers (pytest-xdist); more than that on a 16 GB machine
fills memory when several tests render at once, and CI uses `-n auto`. Tests over about 4.5 s are marked slow in
one list, `SLOW` in `tests/conftest.py`. `--budget 10` fails any other test that takes over 10 s, so a test that
has quietly grown slow gets marked or made quicker instead of dragging the fast tier.

Tests use only media generated on the machine (`nl.example` and fixtures in `tests/conftest.py`). **Never commit real photos, videos, songs or voices**, your own included: they are personal, and most music is not yours to share. Use placeholder paths such as `~/Movies/MyYear` in examples.

## Sending a change

The full checklist is in [docs/project/QA.md](docs/project/QA.md).

- One topic per pull request, with tests. Bug fixes start with a test that fails without the fix.
- CI runs on Linux, macOS and Windows with FFmpeg installed; a test that only skips there does not count as passing.
- Sign off every commit (Developer Certificate of Origin, as the Linux kernel does):

  ```bash
  git commit -s -m "What changed and why"
  ```

  The `Signed-off-by:` line certifies that you wrote the change or otherwise have the right to submit it under the project's licence, as set out at <https://developercertificate.org>.

## Licence

niveuler is under the Mozilla Public License 2.0 ([LICENSE](LICENSE)); contributions are accepted under the same licence, and the sign-off above records that you agree. Every new source file starts with the notice the other files carry:

```python
# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
```

A test checks this. Code copied from elsewhere needs a licence compatible with MPL-2.0, and an entry in [NOTICE](NOTICE).

## Reporting a security problem

Please do not open a public issue; see [SECURITY.md](SECURITY.md).

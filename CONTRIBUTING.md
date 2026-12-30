# Contributing to niveuler

Thank you for your interest in niveuler. It is a library for making films from your own media, for people and for AI agents.
It is alpha: the core is still settling, so the most useful help right now makes it dependable (clear errors, a
clean install, tests, docs) rather than larger. This page says how the project works, so a change from you lands
smoothly.

## Before you start

Read [docs/project/OVERVIEW.md](docs/project/OVERVIEW.md) (what each part does) and
[docs/project/HOW_IT_WORKS.md](docs/project/HOW_IT_WORKS.md) (how they fit, with diagrams).
[docs/project/API.md](docs/project/API.md) says which names are stable, provisional or experimental: a stable name
does not change without a deprecation, so a change that would break one needs a discussion first.

**Open an issue before a large change.** A bug fix or a small improvement can go straight to a pull request. A
new feature, a new module, or a change to how something behaves should start as an issue, so we agree on the shape
before you spend time on it. Say what you are trying to make and what gets in the way: the issue templates ask for
exactly that.

### Good places to start

- **Errors.** A call that fails with a traceback instead of a sentence saying what to do. niveuler's errors name the
  call that does what was meant; finding one that doesn't is a good first fix.
- **Installing on a clean machine**, especially Windows and Linux: try it, and report or fix what breaks.
- **Documentation.** Every example in the docs is run by the tests; a page that confuses you is worth an issue.
- **Layers and blend modes** (`niveuler/_layers.py`), **Blender recipes** (`niveuler/scene.py`: a new stone, light
  or camera move), and **clips for the critic's test set** (generated, never real media).
- **Make a film with it.** Real films find what tests miss: the demo film of 0.1.4 found ten faults that the
  test suite had not. Report what you hit in an issue, describing your media rather than attaching it.

Contributors who would like to look after one area over time, with its tests and documentation, are welcome
to say so in an issue.

## The rules the code keeps

1. **Originals are never touched.** Every write goes through a `Plan` that refuses to write inside a scanned folder.
   New features that write must use a plan.
2. **One lossy generation.** Intermediate files are lossless and the delivery's picture is encoded once. Lossy sound
   may be encoded again, to hold its peaks, always from the lossless mix and with the picture copied untouched.
3. **Nothing leaves the machine unless asked.** No network calls by default; media goes to a model only with
   `allow_media=True`; keys only from environment variables.
4. **FFmpeg goes through `niveuler._ff.run`.** It keeps inputs to local files, outputs absolute, and puts a time
   limit on every call. Never call `subprocess` with FFmpeg directly. A real frame sequence is read with
   `-pattern_type sequence`, said on purpose.
5. **Colour is sRGB / Rec.709.** Pictures are converted on the way in and tagged on the way out (D43).
6. **Every automatic choice says why**, in a note on the result, and says when it is unsure: a key heard with
   little confidence is reported as unsure, never as certain.
7. **The critic objects and never forbids.** A check that finds something reports it; the person may accept it with
   a reason (`tl.accept`).
8. **Decisions are written down.** A change of behaviour gets an entry in `docs/project/DECISIONS.md` (what, and
   why, with the evidence), and a trial on real material gets one in `docs/project/TRIALS.md`.

## How the code is written

- **Results have two readers.** Every result has `str()` for a person and `to_dict()` for an agent (a `Result`); a
  test checks that each class has both.
- **Plan, then apply.** An action that writes returns a `Plan` that can be printed and checked before `apply()`.
- **Notes are data.** A note is a string with a `kind` and the numbers behind its words (`nl.notes.Note`), so an
  agent can act on it.
- **Errors are sentences.** Refuse a bad input with a `ValueError` that says what was wrong and what to call
  instead, rather than letting it fail deep inside FFmpeg.
- **Style.** Lines up to 120 characters; comments and docstrings explain *why*, not what; British spelling in prose;
  every text file read or written names its encoding (a test checks). `ruff` and `mypy` settle the rest.
- **New public modules** get a reference page in `docs/library/` (a test checks) and an entry in `__init__.py`.
- **Code that runs inside Blender** (`_blender_*.py`) is never imported by niveuler; the recipe it renders is built
  and checked in Python, so it can be tested without Blender.

## Setting up

```bash
git clone https://github.com/<you>/niveuler && cd niveuler
git switch dev
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
niveuler doctor          # what this machine has; FFmpeg 6 or later is needed for most tests
```

Blender (4.2 or later) is needed only for the Blender tests and scenes; they skip without it.

## Testing

Tests use only media generated on the machine (`nl.example` and fixtures in `tests/conftest.py`). **Never commit
real photos, videos, songs or voices**, your own included: they are personal, and most music is not yours to
share. Use placeholder paths such as `~/Movies/MyYear` in examples.

| When | Run | Takes about |
|---|---|---|
| While working | `scripts/check.sh --fast`, or `pytest -m "not slow" -n 4 --budget 10`, or only the tests you touched | 1 minute |
| Before a push | `scripts/check.sh`: lint, types, the whole suite with coverage (at least 84%), and the strict docs build, as CI runs them | 4 minutes |
| Before a release | the above, the notebooks (`python scripts/build_notebooks.py`), and the critic's review of their films | as long as the films take |

Times are for a 16 GB laptop. `check.sh` is a POSIX shell script; on Windows run its four commands by hand.
`-n 4` runs four test workers (pytest-xdist); more than that on a 16 GB machine fills memory when several tests
render at once, and CI uses `-n auto`. Tests over about 4.5 s are marked slow in one list, `SLOW` in
`tests/conftest.py`. `--budget 10` fails any other test that takes over 10 s, so a test that has quietly grown slow
gets marked or made quicker instead of dragging the fast tier.

A bug fix starts with a test that fails without the fix. A new feature brings tests for what it does and for the
inputs it refuses.

**Golden outputs.** `tests/test_golden014.py` compares what niveuler makes (a cleaned record's numbers, a layer's
path, the loudness at a song's handover, a drawing's and a carving's frames) with references in `tests/golden`,
within a tolerance for different FFmpeg builds. A change that keeps every rule but makes a worse picture or sound
fails there. If you changed an output on purpose, look at the new one yourself, then write the references again
with `NIVEULER_UPDATE_GOLDEN=1 pytest tests/test_golden014.py` and commit them with the change, saying why in
the pull request.

**Blender.** CI has no Blender, so `tests/fake_blender.py` stands in for it there: it writes the frames a recipe
asks for, and can fail on request, so the scene code around Blender (the cache, the lock, the encode, every error)
is tested everywhere. The real Blender scripts are tested on machines that have Blender (set `NIVEULER_BLENDER`
to it); the scene tests and the Blender goldens skip without it.

## Sending a change

- **Branches.** Work happens on `dev`; `main` holds what was released. Branch from `dev` in your fork and open your
  pull request against `dev`.
- **One topic per pull request**, with its tests and a line in `CHANGELOG.md` under *Unreleased* (Added, Changed or
  Fixed). Several commits are fine; push when the change is complete, as every push runs the full CI matrix.
- **CI** runs a fast tier first (lint, types and the quick tests on Linux), then the whole suite on Linux, macOS and
  Windows with FFmpeg installed. A test that only skips there does not count as passing.
- **Review.** A maintainer reads every pull request and may ask for changes; a disagreement about design is
  normal, and is settled in the pull request or its issue, with reasons. The checklist a review follows is in
  [docs/project/QA.md](docs/project/QA.md).
- **AI tools** may help you write a change. You are responsible for every line: understand it, test it, and check
  any fact it states. The sign-off below covers it like any other change.
- **Sign off every commit** (Developer Certificate of Origin, as the Linux kernel does):

  ```bash
  git commit -s -m "What changed and why"
  ```

  The `Signed-off-by:` line certifies that you wrote the change or otherwise have the right to submit it under the
  project's licence, as set out at <https://developercertificate.org>.

Releases are made by the maintainer: each has a name and a demo notebook on its theme, and is published only when
its whole list is done and it has been through every step of [how a release is made](docs/project/PROCESS.md):
the independent audit, the reviews of its film, the owner's own look, CI and a pull request. No step is skipped.

## Licence

niveuler is under the Mozilla Public License 2.0 ([LICENSE](LICENSE)); contributions are accepted under the same
licence, and the sign-off above records that you agree. Every new source file starts with the notice the other
files carry:

```python
# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
```

A test checks this. Code copied from elsewhere needs a licence compatible with MPL-2.0, and an entry in
[NOTICE](NOTICE). Media in the notebooks is fetched by the notebook from its source, with its licence, never
committed.

## Reporting a security problem

Please do not open a public issue; see [SECURITY.md](SECURITY.md).

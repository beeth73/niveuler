# Quality criteria

What a change must meet before it goes into `main`, and what a release must meet before it is published. Each line says how it is checked: **CI** means the pipeline fails without it, **review** means a person checks it, **release** means it is checked once per release.

Each rule names what holds it. Where nothing does yet, it says so, in the last section.

## 1. Every change

| # | Criterion | How it is checked |
|---|---|---|
| 1.1 | All tests pass on Linux (Python 3.10 and 3.13), macOS and Windows (3.13), with FFmpeg installed | CI; `NIVEULER_REQUIRE_FFMPEG=1` fails the run if FFmpeg is missing, so tests cannot silently skip |
| 1.2 | Line coverage stays at 84% or above on every CI system (Blender-side script excepted) | CI (`--cov-fail-under=84`). On 2026-12-26: 84.6 to 85.1% on CI, where tests needing Whisper, Blender or the face model skip; about 90% on a machine with all three (D52). The first run with a floor of 88% failed on all four systems, which is how the right floor was found |
| 1.3 | A bug fix comes with a test that fails without the fix | review; shown for S1, S7, the baseline, the colour tags and others in DECISIONS |
| 1.4 | No lint findings (ruff: errors, bugbear, security, simplifications) | CI |
| 1.5 | No type errors (mypy on all modules) | CI |
| 1.6 | No known vulnerability in any dependency, except ones listed by id with a dated reason in DECISIONS | CI (pip-audit); one listed: CVE-2026-137940 (D46, niveuler never calls the affected code, a test keeps it so); and on development machines with Python 3.10 to 3.12 only, CVE-2026-144963 and CVE-2026-144966 in docutils, which builds the docs (D79) |
| 1.7 | The docs site builds with no broken links or missing pages | CI (`sphinx -W`) and `tests/test_docs.py` (every example runs) |
| 1.8 | CI installs the pinned versions in `constraints/ci.txt`, so a failure is the change's, not a new release's | CI |
| 1.9 | The whole suite also passes on a machine without text shaping | manual for now: `NIVEULER_NO_SHAPING=1 pytest`; Windows CI has no FriBiDi, which covers it there |
| 1.10 | A change of behaviour has a decision entry (what, why, the evidence) and a CHANGELOG line | review |
| 1.11 | Commits are signed off (DCO) | review; a DCO check joins CI when outside contributions start |
| 1.12 | Every test runs in CI; the fast tier (`-m "not slow" --budget 10`) has no unmarked test over 10 s | CI runs all, in parallel (`-n auto`); `SLOW` in `tests/conftest.py` lists the slow ones and refuses names that no longer exist; tiers in CONTRIBUTING |

## 2. Rules the code may never break

Each is held by tests; breaking one is a release blocker, whatever else the change does.

| # | Rule | Held by |
|---|---|---|
| 2.1 | Originals are never written: no output inside a scanned or protected folder; protection survives a cache wipe | `test_plan.py` |
| 2.2 | One lossy generation: intermediates are lossless and the picture is encoded once; lossy sound may be encoded again from the lossless mix to hold its peaks; the finished file is checked against its plan | `test_theme_quick.py` (pieces equal one graph frame for frame), `verify` tests |
| 2.3 | FFmpeg reads only local files given to it, with a time limit; no URL, `concat:` or protocol trick | `test_formats.py` |
| 2.4 | Nothing leaves the machine unless asked: no media to a model without `allow_media=True`; keys only from environment variables, never across hosts or over plain http | `test_models_mcp.py` |
| 2.5 | Agents read only media folders; tool results mark file text as data and cap it | `test_tools.py` |
| 2.6 | Colour: sRGB / Rec.709 in, BT.709 tags out, HDR brought to SDR (FFmpeg 8 or later) or refused | `test_formats.py`, `test_critique.py` |
| 2.7 | Text is never drawn wrongly: missing fonts or shaping are refused with the fix named | `test_text.py` |
| 2.8 | Sound meets its loudness target within 1 LU and never exceeds the true-peak ceiling; when material cannot reach the target without passing the ceiling, it stays under the ceiling and a note says so | `test_sound*.py`, `test_theme_quick.py` |
| 2.9 | Every automatic choice says why (notes on results, plan steps) | review, plus the tool-format tests |
| 2.10 | No personal media, names, paths or song titles in the repository | review; `scripts/public_snapshot.sh` checks the whole tree against a private word list before anything goes public |
| 2.11 | Agent input is never trusted: tool arguments, MCP messages and agent-made timelines are checked against their schema and limits; a malformed message gets an error, never a crash | `test_tools.py`, `test_models_mcp.py`, `test_theme_quick.py` (D49) |
| 2.12 | Every write follows the plan rules, including saves and exports outside a plan; `--dry-run` writes nothing | `test_plan.py` (D49) |
| 2.13 | A file name is only a name: `%`, a leading `-`, quotes, new lines and shell characters never change what FFmpeg reads or writes | `test_formats.py` (D49) |
| 2.14 | Programs niveuler starts (connectors) get only the environment they need, never API keys meant for others | `test_models_mcp.py` (D49) |
| 2.15 | Reports state what was measured, not what was hoped: no beats without a pulse, loudness measured after limiting | `test_sound.py` (D49) |
| 2.16 | A folder is the same folder however its name is spelled (letter case, Unicode form) | `test_review2.py` (D50) |
| 2.17 | Text is UTF-8 everywhere, whatever the system's encoding; no `read_text`/`write_text` without it | `test_review2.py` (source check), Windows CI without `PYTHONUTF8` (D50) |
| 2.18 | Publishing never carries history: the public copy is one fresh commit, checked in text, binary files and names against the private word list | `test_review2.py`, `scripts/public_snapshot.sh` (D50) |
| 2.19 | Memory is bounded before anything large is allocated: a title is measured, and refused if it cannot fit, before it is drawn | `test_review3.py` (D52) |
| 2.20 | Every child process is read as UTF-8 and stopped when niveuler is done with it, including after a failed start; its log is drained so it can never freeze | `test_review3.py` (source check and fake servers) (D52) |
| 2.21 | A plan leaves nothing on disk until it is applied, and its temporary files are removed afterwards | `test_review3.py` (D52) |
| 2.22 | Experimental parts (models, outside connectors) stay walled off: no other module imports them, and a broken models config breaks nothing else | `test_review3.py` (D55) |

## 3. Output quality (the film itself)

What niveuler promises about what it makes. The review (`nl.critique.review`) and check (`Timeline.check`) measure these on every render; trials in TRIALS.md measure them on real material.

| # | Criterion | Threshold |
|---|---|---|
| 3.1 | Loudness | the preset's target ± 1 LU (Instagram and YouTube -14 LUFS, broadcast -23 LUFS), or a note saying why not (a quiet song limited by the peak ceiling) |
| 3.2 | True peak | at or below the preset's ceiling (-1 dBTP by default) |
| 3.3 | Cuts on the beat | within 0.02 s of the snapped beat (tested) |
| 3.4 | No flash frames | no shot shorter than 0.6 s unless asked |
| 3.5 | No accidental black or freeze | black runs and freezes reported; dips to black are "look" items, not problems |
| 3.6 | Frame size and rate | exactly the preset's (1080x1920 at 30 fps for Instagram) |
| 3.7 | Colour tags | BT.709 primaries, transfer and matrix on every output |
| 3.8 | Titles | mixed scripts on one baseline within 1 px (tested); placed with an 8% margin from the frame edge |
| 3.9 | Memory | a 40-shot cut under 2 GB peak (1.7 GB measured, T11) |

## 4. Every release

| # | Criterion | How |
|---|---|---|
| 4.1 | Everything in section 1 passes on the release commit | CI |
| 4.2 | A trial on real material, recorded in TRIALS.md with its numbers | release |
| 4.3 | CHANGELOG has the version and date; deprecations listed (docs/project/API.md rules) | release |
| 4.4 | LICENSE (MPL-2.0), NOTICE and a licence notice in every source file; the wheel declares `License-Expression: MPL-2.0` and carries both files | CI (header test); release (wheel check) |
| 4.5 | The published tree passes `scripts/public_snapshot.sh` (no personal words) | release |
| 4.6 | Built in CI and uploaded with PyPI trusted publishing, not from a laptop | `.github/workflows/release.yml`: a `v*` tag builds, checks with `twine check --strict`, installs the wheel in a clean environment, and publishes only after the maintainer approves the `pypi` environment (D58) |
| 4.7 | `pip install niveuler` in a fresh environment, then `niveuler doctor` and the README example, works on all three systems | release |
| 4.8 | A hands-on newcomer run before tagging: someone (or an agent) with no knowledge of the changes installs the built wheel in an empty environment and follows README and docs word for word, the CLI and the MCP server included; every mismatch between docs and behaviour is fixed or written down (D61) | release |
| 4.9 | Malformed input is fuzzed: the timeline loader refuses with `ValueError`, the MCP server always answers (D59) | CI (`tests/test_release011.py`) |
| 4.10 | A security review of everything new since the last release, looking for real holes: commands or filter graphs built from untrusted text, writes that skip a plan or protection, unsafe parsing of media, fonts, LUTs and head responses, network fetches, agent tools reaching outside their folders, and inputs that exhaust memory or time. Each finding is fixed with a test, or recorded in DECISIONS with why it stays | release (a reviewer who did not write the code, person or agent); `pip-audit` and ruff's security rules on the Mac as well as in CI (on Python 3.10 to 3.12 the listed docutils ids are ignored, D79) |

Before a release, also build the wheel and sdist and list their files: the wheel holds only `niveuler/`, LICENSE and NOTICE; the sdist adds the tests (D50).

## Not covered yet

- Title safe areas are not checked: titles keep an 8% margin, but nothing verifies a title fits inside a platform's safe area (Instagram's interface, broadcast title-safe).
- No performance budget in CI (render times are measured in trials, not enforced).
- No visual regression test that compares rendered frames to stored references, beyond pixel checks in tests.
- Fuzzing of decoders with broken files is limited to the bomb and timeout tests.
- Accessibility of the docs site is unchecked.

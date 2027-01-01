# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Test media made on the fly: no real photos or videos in the repo."""
import importlib
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

# The slow tests: over about 4.5 s each on a 16 GB laptop, 20 of 488 tests and about half the time. While working,
# `pytest -m "not slow" -n 4` leaves them out; before a commit and in CI everything runs. Kept in one list because
# several are pages of the docs (one parametrised test), which a decorator can't mark one by one.
SLOW = {
    "test_docs.py::test_page_examples_run[howto/export]",
    "test_docs.py::test_page_examples_run[howto/surround]",
    "test_docs.py::test_page_examples_run[howto/destinations]",
    "test_docs.py::test_page_examples_run[tutorial/checking]",
    "test_finish013.py::test_video_formats_and_draft",
    "test_finish013.py::test_measured_head_responses_match_the_model",
    "test_finish013.py::test_export_chooses_with_defaults_and_leaves_the_theme",
    "test_finish013.py::test_sound_alone_in_every_format",
    "test_review3.py::test_a_broken_models_config_breaks_nothing_else",
    "test_release011.py::test_agents_can_make_a_reel_and_follow_the_hints",
    "test_release011.py::test_first_example_lands_on_the_loudness_target",
    "test_release011.py::test_fuzzed_timelines_are_refused_with_value_error",
    "test_release011.py::test_cli_mistakes_get_one_line_not_a_traceback",
    "test_review2.py::test_burning_many_subtitles_keeps_the_command_short",
    "test_review013.py::test_google_fonts_second_call_is_offline_when_a_weight_is_missing",
    "test_cinema013.py::test_grade_letterbox_and_shot_luts_render",
    "test_effects.py::test_same_recipe_renders_once",
    "test_theme_quick.py::test_cut_command_dry_run_and_render",
    "test_theme_quick.py::test_timeline_cuts_on_beats_round_trips_and_renders",
    "test_integrations.py::test_transcribe_locally_then_from_cache",
}


def pytest_addoption(parser):
    parser.addoption("--budget", type=float, default=None, metavar="SECONDS",
                     help="fail any test not marked slow that takes longer than this (the fast tier uses 10)")


def _short(item):
    """file.py::test[param], the form SLOW uses (a parameter may hold a slash: howto/export)."""
    return f"{item.path.name}::{item.nodeid.split('::', 1)[1]}"


@pytest.hookimpl(tryfirst=True)                   # before -m and -k drop anything
def pytest_collection_modifyitems(config, items):
    names = {_short(item) for item in items}
    files = {n.split("::")[0] for n in names}
    if not any("::" in a for a in config.args):      # whole files collected: a renamed slow test is caught
        gone = sorted(s for s in SLOW if s.split("::")[0] in files and s not in names)
        if gone:
            raise pytest.UsageError(f"SLOW in tests/conftest.py names tests that no longer exist: {gone}")
    for item in items:
        if _short(item) in SLOW:
            item.add_marker(pytest.mark.slow)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """With --budget, a test that has quietly grown slow fails instead of dragging the fast tier: mark it slow
    (the SLOW list above) or make it quicker."""
    outcome = yield
    report = outcome.get_result()
    budget = item.config.getoption("--budget")
    if (budget and call.when == "call" and report.passed and call.duration > budget
            and item.get_closest_marker("slow") is None):
        report.outcome = "failed"
        report.longrepr = (f"took {call.duration:.1f} s, over the --budget of {budget:g} s: add it to SLOW in "
                           "tests/conftest.py or make it quicker")


def pytest_sessionstart(session):
    """In CI (NIVEULER_REQUIRE_FFMPEG=1) a missing FFmpeg fails the run instead of quietly skipping most
    media tests (critique Q2)."""
    import os
    if os.environ.get("NIVEULER_REQUIRE_FFMPEG") == "1" and not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.exit("NIVEULER_REQUIRE_FFMPEG=1 but ffmpeg/ffprobe are not installed", returncode=3)
    missing = missing_requirements(os.environ.get("NIVEULER_REQUIRE", ""))
    if missing:
        pytest.exit(f"NIVEULER_REQUIRE asks for what is not here: {', '.join(missing)}", returncode=3)


def _imports(module: str) -> bool:
    try:
        importlib.import_module(module)
    except ImportError:
        return False
    return True


def missing_requirements(asked: str) -> list[str]:
    """Which of the comma-separated capabilities in NIVEULER_REQUIRE this machine lacks. CI names what each job
    installs, so an install that stops working fails the run instead of turning its tests into skips (#22). A name
    nobody knows counts as missing, so a typing mistake cannot pass."""
    from niveuler import integrations
    probes = {"shaping": _can_shape, "heic": _reads_heic,
              "blender": lambda: integrations.blender_path() is not None,
              "h5py": lambda: _imports("h5py"), "cv2": lambda: _imports("cv2"), "brotli": lambda: _imports("brotli")}
    names = [n.strip() for n in asked.split(",") if n.strip()]
    return [n for n in names if n not in probes or not probes[n]()]


def _can_shape():
    from niveuler import text
    return text.CAN_SHAPE


needs_shaping = pytest.mark.skipif(not _can_shape(), reason="no FriBiDi here: complex scripts are refused (doctor)")

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                                  reason="ffmpeg/ffprobe not installed")


def _reads_heic() -> bool:
    """Whether this FFmpeg can decode the stored HEIC sample. Asked of FFmpeg itself, not of niveuler, so a fault
    in niveuler still fails the tests where the decoder is able."""
    if shutil.which("ffmpeg") is None:
        return False
    sample = Path(__file__).parent / "data" / "sample.heic"
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(sample), "-frames:v", "1", "-f", "null", "-"],
                          capture_output=True).returncode == 0


_needs_heic = pytest.mark.skipif(not _reads_heic(), reason="this FFmpeg cannot read HEIC (it needs 7.1 or later)")


def stored(name: str):
    """A parameter naming a file in tests/data, skipped where this FFmpeg cannot read its format."""
    return pytest.param(name, marks=_needs_heic) if name.endswith(".heic") else name


@pytest.fixture(scope="session")
def _examples_once(tmp_path_factory):
    """The example media, drawn once per test session (about 10 s since 0.1.2's drawn landscapes); each test then
    gets its own copy, so no test sees another's cache."""
    root = tmp_path_factory.mktemp("examples-once")
    if shutil.which("ffmpeg") is None:
        return None
    mp = pytest.MonkeyPatch()
    mp.setenv("NIVEULER_CACHE", str(root))
    mp.setenv("NIVEULER_CONFIG", str(tmp_path_factory.mktemp("examples-config")))
    try:
        import niveuler as nl
        for name in nl.examples.NAMES:
            nl.example(name)
    finally:
        mp.undo()
    return root / "examples"


@pytest.fixture(autouse=True)
def _private_cache(tmp_path_factory, monkeypatch, _examples_once):
    """Every test gets its own cache root, never the user's real ~/.cache/niveuler."""
    cache = tmp_path_factory.mktemp("cache")
    if _examples_once is not None and _examples_once.is_dir():
        def link(src, dst):                    # hard links: ~300 tests x 15 MB of copies filled a disk once
            try:
                os.link(src, dst)
            except OSError:
                shutil.copy2(src, dst)
        shutil.copytree(_examples_once, cache / "examples", copy_function=link)
    monkeypatch.setenv("NIVEULER_CACHE", str(cache))
    monkeypatch.setenv("NIVEULER_CONFIG", str(tmp_path_factory.mktemp("config")))   # never the user's real config
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(tmp_path_factory.getbasetemp()))  # agents may read test folders only
    import niveuler.plan
    niveuler.plan._PROTECTED.clear()  # no test inherits another test's protected folders


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args], check=True)


def jpeg_with_date(path: Path, w=64, h=48, date="2026:11:22 08:37:32", orientation=None, color=(180, 120, 60)):
    im = Image.new("RGB", (w, h), color)
    exif = Image.Exif()
    exif.get_ifd(0x8769)[36867] = date  # DateTimeOriginal
    if orientation:
        exif[274] = orientation
    im.save(path, "JPEG", exif=exif, quality=95)


@pytest.fixture
def media(tmp_path):
    """A small folder: two photos (one rotated), a 2 s video with sound, a 1 s wav, a text file, a hidden file."""
    d = tmp_path / "media"
    (d / "trip").mkdir(parents=True)
    jpeg_with_date(d / "trip" / "fort.jpg")
    jpeg_with_date(d / "portrait.jpg", w=64, h=48, orientation=6, date="2026:06:07 19:45:15")
    Image.fromarray(np.zeros((10, 20, 3), np.uint8)).save(d / "black.png")
    (d / "notes.txt").write_text("hello")
    (d / ".DS_Store").write_bytes(b"\0")
    if shutil.which("ffmpeg"):
        ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=2",
               "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-shortest",
               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(d / "trip" / "clip.mp4"))
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=220:duration=1", "-ar", "48000", str(d / "tone.wav"))
    return d


def too_many_skips(skipped: int, limit: str | None) -> str:
    """Why a run skipped more tests than NIVEULER_MAX_SKIPS allows, or "" (0.1.5, #22): a quietly growing skip
    count is an install that stopped working, so CI names the limit and fails instead of passing on less."""
    if not limit:
        return ""
    n = int(limit)
    return f"{skipped} tests skipped, over NIVEULER_MAX_SKIPS={n}: see the skip reasons (-ra)" if skipped > n else ""


def pytest_sessionfinish(session, exitstatus):
    tr = session.config.pluginmanager.get_plugin("terminalreporter")
    if tr is None or hasattr(session.config, "workerinput"):     # xdist workers: the controller counts
        return
    why = too_many_skips(len(tr.stats.get("skipped", [])), os.environ.get("NIVEULER_MAX_SKIPS"))
    if why and session.exitstatus == 0:
        tr.write_line(why, red=True)
        session.exitstatus = 1


@pytest.fixture(autouse=True)
def _diag_log(monkeypatch):
    """Diagnostic branch only: every FFmpeg command a test runs, with a hash of each input file it names."""
    import hashlib
    import re

    from niveuler import _ff
    real = _ff.run
    log = []
    _ff._DIAG = log

    def digest(p):
        try:
            return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:12]
        except OSError:
            return None

    def run(cmd, **kw):
        cmd = [str(c) for c in cmd]
        files = {}
        for c in cmd:
            if len(c) < 400 and os.path.isfile(c):
                files[c] = digest(c)
                if c.endswith(".txt"):
                    txt = Path(c).read_text(encoding="utf-8", errors="replace")
                    files[c + " (text)"] = txt
                    for m in re.findall(r"file '([^']+)'", txt):
                        files[m] = digest(m.replace("'\\''", "'"))
        r = real(cmd, **kw)
        log.append({"cmd": cmd, "inputs": files, "rc": getattr(r, "returncode", None)})
        return r
    monkeypatch.setattr(_ff, "run", run)

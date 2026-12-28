# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The security review of 0.1.3 (QA 4.10, D80): each confirmed finding, and the plausible ones closed with it."""
import os
import shutil
import subprocess

import numpy as np
import pytest

import niveuler as nl
from niveuler import _ff
from niveuler.grade import cube_text, lut_filter
from niveuler.plan import Plan, PlanRefused

from .conftest import needs_ffmpeg


def _cube(path, title="MY OWN LUT"):
    g = np.linspace(0, 1, 2)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")
    path.write_text(cube_text(np.stack([r, gg, b], -1), title))


@needs_ffmpeg
def test_otio_never_replaces_someone_elses_cube(tmp_path):
    """Finding 1: to_otio wrote the grade over any .cube of the same name, the person's own LUT included."""
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=2).grade("noir")
    mine = tmp_path / "trip.cube"
    _cube(mine)
    with pytest.raises(PlanRefused, match="already exists"):
        tl.to_otio(tmp_path / "trip.otio")
    assert mine.read_text().startswith('TITLE "MY OWN LUT"')
    tl.to_otio(tmp_path / "trip.otio", overwrite=True)            # asked for: replaced
    assert mine.read_text().startswith('TITLE "grade:')
    tl.to_otio(tmp_path / "trip.otio")                              # niveuler's own grade: replaced without asking
    assert mine.read_text().startswith('TITLE "grade:')


@needs_ffmpeg
@pytest.mark.parametrize("folder", ["O'Brien", "a,b[c];d", "x:y", "q'u,o:t[e]s;z"])
def test_lut_paths_survive_any_folder_name(tmp_path, folder):
    """Finding 2: a quote in the cache path closed the filter's quoting, and the rest became filter syntax."""
    if os.name == "nt" and ":" in folder:
        pytest.skip("Windows has no folder names with a colon")
    d = tmp_path / folder
    d.mkdir()
    _cube(d / "x.cube")
    out = d / "o.png"
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:s=16x16:d=0.04",
                        "-vf", lut_filter(d / "x.cube"), "-frames:v", "1", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert out.is_file()


@needs_ffmpeg
def test_streaming_ffmpeg_runs_stop_at_their_limit():
    """Finding 3: the terminal clip and the surround check streamed FFmpeg with no time limit."""
    w = _ff.popen(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", "anoisesrc=r=48000", "-f", "f32le", "-"],
                  timeout=1.0, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    w.p.wait(timeout=30)
    with pytest.raises(RuntimeError, match="did not finish within 1 s"):
        w.finish()


def test_terminal_clips_are_bounded(tmp_path):
    """Finding 3: unbounded text could plan days of typing; font_size was never checked."""
    with pytest.raises(ValueError, match="characters in all"):
        nl.terminal(["x" * 100_000] * 3, tmp_path / "t.mp4")
    with pytest.raises(ValueError, match="at most an hour"):
        nl.terminal(["$ " + "x" * 5000], tmp_path / "t.mp4", cps=1)
    with pytest.raises(ValueError, match="font_size"):
        nl.terminal(["$ ls"], tmp_path / "t.mp4", font_size=5000)
    plan = nl.terminal(["$ ls"], tmp_path / "t.mp4")
    assert plan.steps[0].est_bytes                                  # the disk-space check sees it


def test_subtitles_plan_writes_nothing_until_applied(tmp_path):
    """Finding 4: subtitles_plan wrote at once and returned a path, unlike every other plan."""
    tl = nl.Timeline(size=(320, 180))
    tl.captions = [(0.5, 1.5, "hello"), (2.0, 3.0, "again")]
    out = tmp_path / "film.srt"
    plan = tl.subtitles_plan(out)
    assert isinstance(plan, Plan) and not out.exists()
    plan.apply()
    assert "hello" in out.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match=".srt or .vtt"):
        tl.subtitles_plan(tmp_path / "film.txt")


@needs_ffmpeg
def test_a_failed_sound_write_leaves_no_part_file(tmp_path, monkeypatch):
    """Plausible finding: a failure after the first encode left the .part file behind."""
    from niveuler import _render

    def boom(_):
        raise RuntimeError("measuring failed")
    monkeypatch.setattr(_render, "_aac_true_peak", boom)
    x = (0.1 * np.sin(np.linspace(0, 2000, 48000))).astype(np.float32)[:, None].repeat(2, 1)
    with pytest.raises(RuntimeError, match="measuring failed"):
        nl.audio.write_plan(x, tmp_path / "s.m4a", ceiling_db=-1).apply()
    assert not list(tmp_path.iterdir())


def test_sofa_sets_are_checked_before_reading(tmp_path):
    """Plausible finding: a SOFA file's size and rate were trusted; it is now checked before anything is read."""
    h5py = pytest.importorskip("h5py")
    f = tmp_path / "bad.sofa"
    with h5py.File(f, "w") as h:
        h["Data.IR"] = np.zeros((4, 2, 64), np.float32)
        h["SourcePosition"] = np.zeros((4, 3))
        h["Data.SamplingRate"] = np.array([0.0])
    with pytest.raises(ValueError, match="sampling rate"):
        nl.spatial.hrirs(f)


@needs_ffmpeg
def test_agent_timelines_learn_nothing_about_files_outside_their_folders(tmp_path, monkeypatch):
    """A song outside the media folders is refused before it is measured, so the error says nothing about it."""
    song = tmp_path / "outside" / "song.wav"
    song.parent.mkdir()
    shutil.copy(nl.example("song"), song)
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(tmp_path / "media"))
    d = nl.Timeline(size=(320, 180)).to_dict()
    d["song"] = {"source": str(song), "start": 99999.0}
    with pytest.raises(ValueError, match="refused") as e:
        nl.Timeline.load(d, from_agent=True)
    assert "long" not in str(e.value) and "seconds" not in str(e.value)

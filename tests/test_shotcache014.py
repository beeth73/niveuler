# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The shot cache (0.1.4): a long cut's lossless pieces kept, so an edit re-renders only what changed, and the film
is byte for byte the one made without the cache. Tiny frames and pieces: the cut is split by patching ONE_GRAPH and
PIECE, as the pieces test in test_theme_quick does."""
import hashlib
import os
import shutil
import time
from pathlib import Path

import pytest

import niveuler as nl
from niveuler import _shotcache
from niveuler.notes import of

from .conftest import needs_ffmpeg


@pytest.fixture(autouse=True)
def _reset_theme():
    nl.set_theme()
    yield
    nl.set_theme()


def _small_pieces(monkeypatch, piece=3):
    import niveuler._render as T
    monkeypatch.setattr(T, "ONE_GRAPH", 3)
    monkeypatch.setattr(T, "PIECE", piece)        # PIECE 3: a third is one shot, so every shot is its own piece


def _cut(n=6, *, change=None, insert=None):
    tl = nl.Timeline(size=(96, 54), fps=25)
    for k in range(n):
        if k % 3 == 2:
            tl.add(nl.example("clip"), start=0.1 * k, seconds=0.4 + 0.04 * k)
        else:
            tl.add(nl.example("photo" if k % 2 else "portrait"), seconds=0.4 + 0.04 * k)
    if change is not None:
        tl.replace(change, nl.example("portrait"), seconds=0.52)
    if insert is not None:
        tl.insert(nl.example("photo"), before=insert, seconds=0.36)
    return tl


def _render(tl, path):
    p = tl.plan(path, overwrite=True)
    p.apply()
    return hashlib.sha256(path.read_bytes()).hexdigest(), of(p.notes, "render.shot_cache")


@needs_ffmpeg
def test_cached_pieces_give_the_same_film_and_only_changed_pieces_render(tmp_path, monkeypatch):
    _small_pieces(monkeypatch)
    first, said = _render(_cut(), tmp_path / "a.mp4")
    assert not said and len(list(_shotcache.folder().glob("*.mkv"))) == 6
    again, said = _render(_cut(), tmp_path / "b.mp4")
    assert again == first                                       # same inputs, same film
    assert said and said[0].data == {"shots": 6, "of": 6, "pieces": 6}
    changed, said = _render(_cut(change=3), tmp_path / "c.mp4")
    assert said[0].data["shots"] == 5                            # one shot changed, one piece rendered
    nl.set_theme(shot_cache=False)
    fresh, said = _render(_cut(change=3), tmp_path / "d.mp4")
    if fresh != changed:                                         # diagnostic branch only: say what differs
        _diag_keep("cached", tmp_path / "c.mp4", tmp_path / "d.mp4")
        import subprocess
        def md5s(p, s):
            r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-map", f"0:{s}", "-f", "framemd5", "-"],
                               capture_output=True, text=True)
            return [x for x in r.stdout.splitlines() if x and not x.startswith("#")]
        for s in ("v", "a"):
            c, f = md5s(tmp_path / "c.mp4", s), md5s(tmp_path / "d.mp4", s)
            diff = [(i, x, y) for i, (x, y) in enumerate(zip(c, f)) if x != y]
            print(f"DIAG stream {s}: {len(c)} vs {len(f)} packets, {len(diff)} differ; first: {diff[:3]}")
        for name in ("c.mp4", "d.mp4"):
            r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,nb_frames,duration,start_time"
                                ":format=duration,size", "-of", "compact", str(tmp_path / name)], capture_output=True, text=True)
            print(f"DIAG {name}: {r.stdout.strip()}")
        print("DIAG pieces:", sorted(p.name for p in _shotcache.folder().glob("*")))
    assert not said and fresh == changed                        # the cache never changes the film
    plain, _ = _render(_cut(), tmp_path / "e.mp4")
    assert plain == first


@needs_ffmpeg
def test_an_inserted_shot_leaves_the_other_pieces_in_the_cache(tmp_path, monkeypatch):
    _small_pieces(monkeypatch)
    _render(_cut(), tmp_path / "a.mp4")
    _, said = _render(_cut(insert=2), tmp_path / "b.mp4")
    assert said[0].data == {"shots": 6, "of": 7, "pieces": 6}   # the later pieces moved, and were found anyway

def _diag_keep(name, *files):                                  # diagnostic branch only: keep mismatched films for CI
    import os
    import shutil
    import time
    d = os.environ.get("DIAG_KEEP")
    if d:
        out = Path(d) / f"{name}-{os.getpid()}-{time.time_ns()}"
        out.mkdir(parents=True, exist_ok=True)
        for f in files:
            shutil.copy2(f, out / Path(f).name)
        import json

        from niveuler import _ff
        (out / "log.json").write_text(json.dumps(getattr(_ff, "_DIAG", []), indent=1))


@needs_ffmpeg
def test_a_dissolve_inside_a_piece_is_cached_and_the_film_unchanged(tmp_path, monkeypatch):
    _small_pieces(monkeypatch, piece=4)
    def cut():
        tl = _cut(8)
        tl.dissolve([2, 5], seconds=0.2)
        return tl
    first, _ = _render(cut(), tmp_path / "a.mp4")
    again, said = _render(cut(), tmp_path / "b.mp4")
    if again != first:
        _diag_keep("dissolve", tmp_path / "a.mp4", tmp_path / "b.mp4")
    assert again == first and said[0].data["shots"] == 8
    nl.set_theme(shot_cache=False)
    assert _render(cut(), tmp_path / "c.mp4")[0] == first


@needs_ffmpeg
def test_drafts_and_one_graph_cuts_leave_the_cache_alone(tmp_path, monkeypatch):
    _render(_cut(), tmp_path / "one.mp4")                     # six shots: one graph, no pieces
    _small_pieces(monkeypatch)
    _cut().plan(tmp_path / "draft.mp4", draft=True).apply()
    assert not _shotcache.folder().exists()


def test_the_fingerprint_follows_the_files_and_the_command(tmp_path):
    f = tmp_path / "a.png"
    f.write_bytes(b"one")
    graph, settings = ["[0:v]null[base]"], ["-t", "1.0000"]
    key = _shotcache.fingerprint(["-loop", "1", "-i", str(f)], graph, settings)
    assert key == _shotcache.fingerprint(["-loop", "1", "-i", str(f)], graph, settings)
    assert key != _shotcache.fingerprint(["-loop", "1", "-i", str(f)], graph, ["-t", "1.0400"])
    assert key != _shotcache.fingerprint(["-loop", "1", "-i", str(f)], ["[0:v]hflip[base]"], settings)
    os.utime(f, ns=(time.time_ns(), time.time_ns() + 10**9))     # the file edited: a new piece
    assert key != _shotcache.fingerprint(["-loop", "1", "-i", str(f)], graph, settings)


def test_the_cache_forgets_the_least_recently_used_past_its_limit(tmp_path, monkeypatch):
    d = _shotcache.folder()
    d.mkdir(parents=True)
    files = []
    for k in range(4):
        p = d / f"{k:032x}.mkv"
        p.write_bytes(b"x" * 1000)
        os.utime(p, (1000 + k, 1000 + k))
        files.append(p)
    monkeypatch.setenv("NIVEULER_SHOT_CACHE_GB", str(2500 / 1e9))
    assert _shotcache.find(files[0].stem) == files[0]           # used now: kept
    assert _shotcache.trim() == 2000
    assert [p.exists() for p in files] == [True, False, False, True]
    monkeypatch.setenv("NIVEULER_SHOT_CACHE_GB", "0")
    _shotcache.trim(keep=[files[3]])
    assert [p.exists() for p in files] == [False, False, False, True]   # the piece being read stays


def test_the_switch_is_a_theme_field():
    from niveuler.theme import get
    assert get().shot_cache is True
    with nl.theme(shot_cache=False):
        assert get().shot_cache is False


def test_a_relative_cache_folder_is_made_full(tmp_path, monkeypatch):
    from niveuler import cache
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NIVEULER_CACHE", "rel-cache")
    assert cache.root() == tmp_path / "rel-cache"
    assert cache.root().is_absolute()


@needs_ffmpeg
def test_cached_pieces_join_with_a_relative_cache_folder(tmp_path, monkeypatch):
    # FFmpeg reads the pieces from a list in a temporary folder, so a relative cache path named files that were not
    # there: the render from cached pieces failed (found by the 0.1.5.1 Windows diagnostic)
    for name in ("clip", "photo", "portrait"):               # the examples made once, where the tests keep them
        nl.example(name)
    examples = nl.example("clip").parent
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NIVEULER_CACHE", "rel-cache")
    shutil.copytree(examples, tmp_path / "rel-cache" / "examples" / examples.name)   # not made again here
    _small_pieces(monkeypatch)
    first, said = _render(_cut(), tmp_path / "a.mp4")
    again, said = _render(_cut(), tmp_path / "b.mp4")
    if again != first:
        _diag_keep("relative", tmp_path / "a.mp4", tmp_path / "b.mp4")
    assert said and again == first

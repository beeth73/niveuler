# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Items from #21 that needed the timeline (0.1.5): a vow the review holds the cut to (#9), the drop-out before a shot
(#13), and call and answer, the picture on whoever is sounding (#16)."""
import subprocess
from pathlib import Path

import numpy as np
import pytest

import niveuler as nl

from .conftest import needs_ffmpeg

SR = 48000


def _tl():
    tl = nl.Timeline(size=(320, 180), fps=25)
    for s in (2.0, 2.0, 2.0):
        tl.add(nl.example("photo"), seconds=s)
    return tl


def test_the_review_holds_the_cut_to_its_vow():
    tl = _tl()
    tl.dissolve([2], seconds=0.5)
    tl.vow = nl.vow("no dissolves")
    row = tl.review().issues.query("kind == 'vow broken'").iloc[0]
    assert row.severity == "problem" and "no dissolves" in row.detail
    tl.vow_reasons = {"no dissolves": "the one memory in the film"}
    row = tl.review().issues.query("kind == 'vow broken'").iloc[0]
    assert row.severity == "look" and "the one memory" in row.detail     # still a break, with its reason


def test_a_vow_and_its_reasons_are_saved_with_the_cut(tmp_path):
    tl = _tl()
    tl.vow = nl.vow("no dissolves")
    tl.vow_reasons = {"no dissolves": "kept for the end"}
    back = nl.Timeline.load(tl.save(tmp_path / "cut.json"))
    assert back.vow.rules == tl.vow.rules and back.vow_reasons == tl.vow_reasons


def test_a_kept_vow_says_nothing():
    tl = _tl()
    tl.vow = nl.vow("no dissolves")
    assert "vow broken" not in list(tl.review().issues.kind)


@needs_ffmpeg
def test_drop_out_silences_the_second_before_a_shot():
    tl = _tl()
    tl.song(nl.example("song"))
    tl.drop_out(before=3, seconds=1.0)
    ts, dbs = tl.levels["music"] if "music" in tl.levels else next(iter(tl.levels.values()))
    inside = float(np.interp(3.5, ts, dbs))
    assert inside <= -59 and float(np.interp(4.05, ts, dbs)) > -1
    with pytest.raises(ValueError, match="before"):
        tl.drop_out(before=1)


def _sounding(path, who, seconds=12.0):
    """A clip whose own sound is loud where `who(t)` is true."""
    t = np.arange(int(seconds * SR)) / SR
    x = (np.sin(2 * np.pi * 300 * t) * np.where(who(t), 0.5, 0.02)).astype(np.float32)
    wav = path.with_suffix(".wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", str(wav)],
                   input=x.tobytes(), check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=gray:size=160x90:rate=25:d={seconds}",
                    "-i", str(wav), "-shortest", "-c:v", "mpeg4", "-c:a", "aac", str(path)], check=True)
    return path


@needs_ffmpeg
def test_answer_shows_whoever_is_sounding(tmp_path):
    turns = lambda t: (t // 3) % 2 == 0                         # noqa: E731  voice 0-3, 6-9; instrument 3-6, 9-12
    v = _sounding(tmp_path / "voice.mp4", turns)
    i = _sounding(tmp_path / "tabla.mp4", lambda t: ~turns(t))
    mix = tmp_path / "hall.wav"
    rng = np.random.default_rng(4)                                # a shared hall sound, so the two can be synced
    hall = (rng.normal(0, 0.2, int(12 * SR)) * (rng.random(int(12 * SR) // 4800).repeat(4800) > 0.6)).astype(np.float32)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", str(mix)],
                   input=hall.tobytes(), check=True)
    import unittest.mock as um

    from niveuler import _sync
    with um.patch.object(_sync, "offset", lambda a, b: (0.0, 1.0)):   # same start: the sync itself is tested elsewhere
        tl = nl.answer(v, i, sound=mix, shortest=1.0, size=(160, 90))
    names = [Path(s.source).name for s in tl.shots]
    assert names[:4] == ["voice.mp4", "tabla.mp4", "voice.mp4", "tabla.mp4"]
    assert [round(s.seconds) for s in tl.shots] == [3, 3, 3, 3]
    assert all(not s.sound for s in tl.shots) and tl.music.source == str(mix)


def _beats_tl():
    tl = nl.Timeline(size=(320, 180), fps=25)
    for _ in range(8):
        tl.add(nl.example("photo"), seconds=1.9)
    tl.song(nl.example("song"))
    return tl


@needs_ffmpeg
def test_cuts_on_every_beat_read_as_illustration_and_against_moves_them_between():
    from niveuler import sound
    tl = _beats_tl()
    tl.snap("beat")
    beats, _ = tl._heard("beat")
    assert "illustration" in list(tl.review().issues.kind)
    tl.snap("against")
    mids = (beats[:-1] + beats[1:]) / 2
    for c in tl.cuts():
        assert np.min(np.abs(mids - c)) <= 1 / 25 + 1e-6
    assert "illustration" not in list(tl.review().issues.kind)
    assert sound is not None


@needs_ffmpeg
def test_pada_plays_the_song_between_the_spoken_parts():
    tl = nl.Timeline(size=(320, 180), fps=25)
    tl.add(nl.example("photo"), seconds=2.0)
    tl.add(nl.example("clip"), seconds=2.0, voice=True)
    tl.add(nl.example("photo"), seconds=2.0)
    tl.song(nl.example("song"))
    tl.pada()
    ts, dbs = tl.levels["music"]
    assert float(np.interp(3.0, ts, dbs)) <= -59                   # under the voice
    assert float(np.interp(1.0, ts, dbs)) > -1 and float(np.interp(5.0, ts, dbs)) > -1


def test_a_look_holds_across_a_run_of_shots(tmp_path):
    cube = tmp_path / "night.cube"
    lines = ["LUT_3D_SIZE 2"] + [f"{r * 0.5} {g * 0.5} {b * 0.8}" for b in (0, 1) for g in (0, 1) for r in (0, 1)]
    cube.write_text("\n".join(lines) + "\n", encoding="ascii")
    tl = _tl()
    tl.look_state(cube, (2, 3))
    assert tl.shots[0].lut is None and tl.shots[1].lut == tl.shots[2].lut == str(cube.resolve())
    with pytest.raises(ValueError, match="first, last"):
        tl.look_state(cube, (3, 9))


def test_a_textless_copy_has_no_titles_or_captions():
    tl = _tl()
    tl.title("Evening", at=0.5, seconds=1.0)
    tl.captions = [(1.0, 2.0, "words")]
    t = tl.textless()
    assert t.titles == [] and t.captions == [] and len(t.shots) == 3
    assert tl.titles and tl.captions                                  # the original keeps them


@needs_ffmpeg
def test_mne_is_everything_but_dialogue(tmp_path):
    from niveuler import audio
    tl = nl.Timeline(size=(320, 180), fps=25)
    tl.add(nl.example("clip"), seconds=3.0, voice=True)
    tl.add(nl.example("photo"), seconds=3.0)
    tl.song(nl.example("song"))
    tl.plan(tmp_path / "f.mp4", draft=True).apply()
    tl.stems_plan(tmp_path / "stems", mne=True, bits=32).apply()
    names = sorted(p.name for p in (tmp_path / "stems").iterdir())
    assert "mne.wav" in names and "dialogue.wav" in names
    music = audio.read(tmp_path / "stems" / "music.wav")
    mne = audio.read(tmp_path / "stems" / "mne.wav")
    n = min(len(music), len(mne))
    others = [audio.read(tmp_path / "stems" / x)[:n] for x in names if x not in ("mne.wav", "dialogue.wav", "music.wav")]
    expect = music[:n] + (sum(others) if others else 0)
    assert np.abs(mne[:n] - expect).max() < 1e-3


@needs_ffmpeg
def test_a_delivery_is_the_film_its_textless_version_and_a_qc_sheet(tmp_path):
    import json
    tl = _tl()
    tl.title("Evening", at=0.5, seconds=1.0)
    p = tl.deliver(tmp_path / "out", name="evening")
    assert {o.name for o in p.outputs} == {"evening.mp4", "evening-textless.mp4", "qc.json"}
    with nl.theme(quality="small"):
        p.apply()
    qc = json.loads((tmp_path / "out" / "qc.json").read_text())
    assert qc["film"] == "evening.mp4" and "issues" in qc
    assert all(i["basis"] in ("measured", "rule", "model") for i in qc["issues"])


@needs_ffmpeg
def test_a_bar_dropped_or_repeated_moves_the_song_by_one_bar():
    from niveuler import sound
    bars = sound.analyze(nl.example("song")).bars
    one = bars[2] - bars[1]
    tl = _tl()
    tl.song(nl.example("song"))
    tl.drop_bar(2)
    s = tl.songs[0]
    assert s.at == pytest.approx(bars[1], abs=1e-3) and s.start == pytest.approx(bars[2], abs=1e-3)
    tl2 = _tl()
    tl2.song(nl.example("song"))
    tl2.repeat_bar(2)
    s2 = tl2.songs[0]
    assert s2.at == pytest.approx(bars[2], abs=1e-3) and s2.start == pytest.approx(bars[2] - one, abs=1e-3)
    with pytest.raises(ValueError, match="further songs"):
        tl.drop_bar(1)


@needs_ffmpeg
def test_a_dropped_bar_renders(tmp_path):
    tl = _tl()
    tl.song(nl.example("song"))
    tl.drop_bar(1)
    tl.plan(tmp_path / "f.mp4", draft=True).apply()
    assert (tmp_path / "f.mp4").stat().st_size > 0 and any("left out bar 1" in str(n) for n in tl.notes)


@needs_ffmpeg
def test_a_look_fades_in_over_a_count_and_survives_a_save(tmp_path):
    from .test_speed015 import _lum
    dark = tmp_path / "dark.cube"
    dark.write_text("LUT_3D_SIZE 2\n" + "\n".join("0 0 0" for _ in range(8)) + "\n", encoding="ascii")
    tl = nl.Timeline(size=(160, 90), fps=25)
    tl.add(nl.example("photo"), seconds=1.0)
    tl.add(nl.example("photo"), seconds=2.0)
    tl.look_state(dark, (2, 2), fade=1.0)
    s = tl.shots[1]
    assert s.lut_from is None and s.lut_fade == 1.0 and any("fades into dark.cube" in str(n) for n in tl.notes)
    out = tmp_path / "f.mp4"
    tl.plan(out, draft=True).apply()
    luma = [_lum(out, t) for t in (1.04, 1.5, 2.6)]
    assert luma[0] > luma[1] > luma[2] and luma[2] < 25          # from the photo's own look down to black
    back = nl.Timeline.load(tl.save(tmp_path / "cut.json"))
    assert back.shots[1].lut_fade == 1.0 and back.shots[1].lut == s.lut
    with pytest.raises(ValueError, match="fade is from 0"):
        tl.look_state(dark, (2, 2), fade=5)


@needs_ffmpeg
def test_a_delivery_with_a_leader_keeps_the_tone_level_and_joins_without_encoding_the_film_again(tmp_path):
    import json
    import subprocess
    tl = nl.Timeline(size=(320, 180), fps=25)
    tl.add(nl.example("clip"), seconds=2.0)
    tl.deliver(tmp_path / "out", name="f", leader=True, bars=2.0, slate_s=1.0, black=1.0,
               slate={"version": "v3"}).apply()
    out = tmp_path / "out"
    led = out / "f-leader.mp4"
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(led)], capture_output=True, text=True, check=True).stdout)
    assert dur == pytest.approx(2.0 + 1.0 + 1.0 + 2.0 + 1.0, abs=0.15)
    qc = json.loads((out / "qc.json").read_text(encoding="utf-8"))
    assert qc["leader"]["tone_measured_dbfs"] == pytest.approx(-18.0, abs=1.0)
    assert sorted(p.name for p in out.iterdir()) == ["f-leader.mp4", "f-textless.mp4", "f.mp4", "qc.json"]


@needs_ffmpeg
def test_a_grade_arc_warms_the_shots_along_it_and_the_intensity_report_reads_the_cut(tmp_path, monkeypatch):
    monkeypatch.setenv("NIVEULER_CACHE", str(tmp_path / "cache"))
    tl = _tl()
    tl.grade_arc("rise", warmth=0.4)
    luts = [s.lut for s in tl.shots]
    assert all(luts) and len(set(luts)) == 3 and "-0.400" in luts[0] and "+0.400" in luts[-1]
    out = tmp_path / "f.mp4"
    tl.plan(out, draft=True).apply()
    r = tl.intensity_report(mix=str(out))
    assert {"series", "curve", "peak_s", "flattest"} <= set(r) and len(r["curve"]) >= 5


@needs_ffmpeg
def test_a_gallery_walk_rests_on_each_photo_whole(tmp_path, monkeypatch):
    from PIL import Image
    monkeypatch.setenv("NIVEULER_CACHE", str(tmp_path / "cache"))
    pics = []
    for k, rgb in enumerate([(220, 40, 40), (40, 200, 40), (40, 40, 220)]):
        p = tmp_path / f"p{k}.png"
        Image.new("RGB", (300, 200), rgb).save(p)
        pics.append(p)
    tl = nl.Timeline(size=(320, 180), fps=25)
    tl.gallery_walk(pics, seconds=2.0)
    assert len(tl.shots) == 1 and tl.duration == pytest.approx(6.0) and len(tl.layers) == 2
    out = tmp_path / "walk.mp4"
    tl.plan(out, draft=True).apply()
    import subprocess

    import numpy as np
    def centre(t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(out), "-frames:v", "1", "-vf",
                              "scale=320:180", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True, check=True).stdout
        return np.frombuffer(raw, np.uint8).reshape(180, 320, 3)[90, 160].astype(int)
    assert [int(np.argmax(centre(t))) for t in (0.5, 2.5, 4.5)] == [0, 1, 2]   # red, then green, then blue

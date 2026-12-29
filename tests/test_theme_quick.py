# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import niveuler as nl
from niveuler import sound, text

from .conftest import needs_ffmpeg, needs_shaping


@pytest.fixture(autouse=True)
def _reset_theme():
    nl.set_theme()
    yield
    nl.set_theme()


def test_theme_sets_defaults_and_explicit_arguments_win():
    nl.set_theme(title_color="#ff0000", shadow=0.0)
    red = np.asarray(text.card("Year", frame=(320, 180)))
    assert red[..., 0].max() > 200 and red[..., 2][red[..., 3] > 200].max() < 60
    blue = np.asarray(text.card("Year", frame=(320, 180), color="#0000ff"))
    assert blue[..., 2].max() > 200


def test_theme_block_restores_and_unknown_settings_are_named():
    with nl.theme(fade=0.9):
        assert nl._theme_module.get().fade == 0.9
    assert nl._theme_module.get().fade == 0.4
    with pytest.raises(TypeError, match="no theme setting called colour"):
        nl.set_theme(colour="red")
    assert "defaults" in str(nl._theme_module.get())


def test_mix_hits_the_theme_loudness_unless_told_not_to():
    m = sound.Mix(4.0)
    t = np.arange(4 * 48000) / 48000
    m.place((0.05 * np.sin(2 * np.pi * 440 * t)).astype(np.float32), 0)
    assert abs(m.render().loudness["integrated_lufs"] - (-14)) < 0.6
    with nl.theme(loudness=-20):
        assert abs(m.render().loudness["integrated_lufs"] - (-20)) < 0.6
    assert m.render(target_lufs=None).gain_db == 0


@needs_ffmpeg
def test_examples_are_ground_truth():
    song = sound.analyze(nl.example("song"))
    assert abs(song.bpm - 120) < 1.5
    assert any(abs(d - 8.0) < 0.3 for d in song.drops)
    lib = nl.scan(nl.example("folder"), probe=True)
    assert sorted(lib.kind) == ["audio", "photo", "photo", "video"]
    with pytest.raises(ValueError, match="no example called"):
        nl.example("cats")


@needs_ffmpeg
def test_title_one_liner_writes_beside_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    p = nl.title(nl.example("clip"), "My Year")
    assert p.outputs == [tmp_path / "clip_title.mov"]
    p.apply()
    assert (tmp_path / "clip_title.mov").stat().st_size > 10_000


@needs_ffmpeg
def test_subtitle_one_liner(tmp_path, monkeypatch):
    clip = nl.example("clip")
    segs = pd.DataFrame({"start_s": [0.0], "end_s": [2.0], "text": ["माझं वर्ष"]})

    class Tr:
        language, segments = "mr", segs
    monkeypatch.setattr(nl.speech, "transcribe", lambda *a, **k: Tr())
    p = nl.subtitle(clip, tmp_path / "subs.mp4")
    p.apply()
    assert (tmp_path / "subs.srt").read_text(encoding="utf-8").count("माझं वर्ष") == 1
    s = [x for x in nl._probe.ffprobe(tmp_path / "subs.mp4")["streams"] if x["codec_type"] == "subtitle"][0]
    assert s["tags"]["language"] == "mar"


def test_limiter_never_exceeds_the_ceiling_and_is_capped():
    from niveuler import audio
    rng = np.random.default_rng(1)
    x = (0.1 * rng.standard_normal((48000 * 3, 2))).astype(np.float32)
    x[::4800] = 0.99                                        # sharp clicks well above the body
    y, depth = sound.limit(x, -6.0)
    assert audio.peak_db(y) <= -6.0 + 1e-3 and depth > 0
    assert np.allclose(y[2400:2410], x[2400:2410], atol=0.02)  # between clicks the sound is untouched
    m = sound.Mix(3.0)
    m.place(x, 0)
    r = m.render()
    assert audio.peak_db(r.audio) <= -1.0 + 1e-3 and any("limit" in n for n in r.notes)


@needs_ffmpeg
def test_timeline_cuts_on_beats_round_trips_and_renders(tmp_path):
    tl = nl.Timeline(like=nl.example("clip"))
    tl.add(nl.example("clip"), seconds=2.3).add(nl.example("photo"), seconds=2.1).add(nl.example("clip"), start=3, seconds=2.2)
    tl.song(nl.example("song"), start=4.0).title("My Year", at=0.3, seconds=2)
    tl.snap("beat")
    beats = np.array(nl.sound.analyze(nl.example("song")).beats) - 4.0
    for c in tl.cuts() + [tl.duration]:
        assert np.min(np.abs(beats - c)) < 0.02
    tl.save(tmp_path / "cut.json")
    assert nl.Timeline.load(tmp_path / "cut.json").to_dict() == tl.to_dict()
    out = tmp_path / "cut.mp4"
    tl.plan(out).apply()
    info = nl.effects._video_info(out)
    assert (info["w"], info["h"]) == (1280, 720) and abs(info["dur"] - tl.duration) < 0.1 and info["acodec"] == "aac"
    assert "3 shots" in str(tl)
    with pytest.raises(ValueError, match="needs a song"):
        nl.Timeline().add(nl.example("photo")).snap()


@needs_ffmpeg
def test_timeline_flags_a_repeated_picture(tmp_path):
    clip = nl.example("clip")
    copy = tmp_path / "copy.mkv"
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-c:v", "ffv1", "-an", str(copy)], check=True)
    tl = nl.Timeline(like=clip).add(clip, seconds=2).add(nl.example("photo")).add(copy, seconds=2).add(clip, start=3.5, seconds=2)
    assert tl.repeats() == [(1, 3)]


@needs_ffmpeg
@needs_shaping
def test_otio_export_opens_in_the_official_reader(tmp_path):
    otio = pytest.importorskip("opentimelineio")
    tl = nl.Timeline(like=nl.example("clip")).add(nl.example("clip"), seconds=2.3).add(nl.example("photo"), seconds=2)
    tl.song(nl.example("song"), start=4.0).title("माझं वर्ष", at=0.5, seconds=2)
    t = otio.adapters.read_from_file(str(tl.to_otio(tmp_path / "cut.otio")))
    v1, v2, a1, *_ = t.tracks
    assert [c.name for c in v1] == ["clip.mp4", "photo.jpg"] and v1[1].range_in_parent().start_time.value == round(2.3 * 25)
    assert v2[1].name == "title: माझं वर्ष" and a1[0].source_range.start_time.value == 100
    assert t.metadata["niveuler"]["shots"][0]["seconds"] == 2.3


@needs_ffmpeg
def test_table_accessor_drives_calls():
    lib = nl.scan(nl.example("folder"), probe=True)
    assert len(lib.nl.photos) == 2 and len(lib.nl.videos) == 1 and len(lib.nl.sounds) == 1
    assert all(p.is_file() for p in lib.nl.paths())
    tl = lib.sort_values("kind").nl.timeline(song=nl.example("song"), song_start=4.0, seconds=2.0)
    assert len(tl.shots) == 3 and tl.snapped == "beat"
    assert lib.nl.photos.nl.look().to_dict()["kind"] == "contact_sheet"


def test_mix_true_peak_stays_under_the_ceiling():
    from niveuler import audio
    x = audio.read(nl.example("song"))
    m = sound.Mix(len(x) / 48000)
    m.place(x, 0)
    assert m.render().loudness["true_peak_db"] <= -1.0 + 0.15   # FFmpeg's own true-peak meter


@needs_ffmpeg
def test_cut_command_dry_run_and_render(tmp_path, capsys):
    import shutil

    from niveuler.__main__ import main
    folder = tmp_path / "media"
    folder.mkdir()
    for n in ("clip", "photo"):
        shutil.copy2(nl.example(n), folder)
    out = tmp_path / "cut.mp4"
    args = ["cut", str(folder), "--song", str(nl.example("song")), "--from", "4", "-o", str(out)]
    assert main(args + ["--dry-run"]) == 0 and not out.exists()
    assert "cuts on the beat" in capsys.readouterr().out
    assert main(args + ["--title", "My Year", "--otio"]) == 0
    assert out.stat().st_size > 10_000 and out.with_suffix(".otio").exists()


@needs_ffmpeg
def test_dissolves_blend_keep_length_and_export(tmp_path):
    tl = nl.Timeline(like=nl.example("clip"))
    tl.add(nl.example("clip"), seconds=2.0).add(nl.example("photo"), seconds=2.0).add(nl.example("portrait"), seconds=2.0)
    tl.dissolve([1], seconds=0.8)
    with pytest.raises(ValueError, match="no cut 3"):
        tl.dissolve([3])
    out = tmp_path / "d.mp4"
    tl.plan(out).apply()
    assert abs(nl.effects._video_info(out)["dur"] - 6.0) < 0.1

    def frame(t):
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t}", "-i", str(out), "-frames:v", "1", "-vf", "scale=32:18",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
        return np.frombuffer(r.stdout, np.uint8).reshape(18, 32, 3).astype(float)
    a, m, b = frame(1.4), frame(2.0), frame(2.6)
    assert np.abs(m - (a + b) / 2).mean() < 0.3 * np.abs(a - b).mean()     # the middle is a blend
    m2, b2 = frame(4.0), frame(4.3)
    assert np.abs(m2 - b2).mean() < 3                                     # cut 2 stays hard
    assert nl.Timeline.load(tl.to_dict()).dissolves == {1: 0.8}
    otio = pytest.importorskip("opentimelineio")
    t = otio.adapters.read_from_file(str(tl.to_otio(tmp_path / "d.otio")))
    assert [type(x).__name__ for x in t.tracks[0]] == ["Clip", "Transition", "Clip", "Clip"]


@needs_ffmpeg
def test_review_before_render_names_the_editors_objections():
    tl = nl.Timeline(like=nl.example("clip"))
    tl.add(nl.example("clip"), seconds=2.0).add(nl.example("clip"), start=2.4, seconds=0.4)
    tl.add(nl.example("portrait"), seconds=2).add(nl.example("clip"), seconds=1.0)
    r = tl.review()
    assert set(r.issues.kind) == {"flash", "jump cut", "small", "repeat"} and not r.ok
    assert nl.Timeline(like=nl.example("clip")).add(nl.example("clip"), seconds=3).add(nl.example("photo")).review().ok


@needs_ffmpeg
def test_render_is_judged_after(tmp_path):
    tl = nl.Timeline(like=nl.example("clip")).add(nl.example("clip"), seconds=2).add(nl.example("photo"), seconds=2)
    p = tl.plan(tmp_path / "c.mp4")
    p.apply()
    assert p.check.kind == "review" and abs(p.check.duration_s - 4.0) < 0.1


@needs_ffmpeg
def test_song_ducks_under_a_voice_shot(tmp_path):
    from niveuler import audio
    quiet = tmp_path / "quiet.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=320x180:r=25:d=4",
                    "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "4", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(quiet)], check=True)
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=3).add(quiet, seconds=3, voice=True)
    tl.add(nl.example("portrait"), seconds=3).song(nl.example("song"), start=8.0)   # the steady loud half
    with nl.theme(loudness=None):
        tl._mix(tmp_path / "m.wav")
    x = audio.read(tmp_path / "m.wav")
    def rms_db(a, b):
        seg = x[int(a * 48000):int(b * 48000)]
        return 10 * np.log10(np.mean(seg ** 2) + 1e-12)
    dip = rms_db(0.5, 2.5) - rms_db(3.6, 5.6)
    assert 10 < dip < 14                       # about theme.duck_db
    assert abs(rms_db(6.5, 7.5) - rms_db(0.5, 1.5)) < 2   # and back up after
    with pytest.raises(ValueError, match="no sound"):
        nl.Timeline().add(nl.example("photo")).add(tmp_path / "quiet.mp4").shots and \
            nl.Timeline().add(_silent_video(tmp_path), voice=True)


def _silent_video(tmp_path):
    p = tmp_path / "mute.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=320x180:r=25:d=2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(p)], check=True)
    return p


@needs_ffmpeg
def test_voice_auto_reads_the_transcript(monkeypatch):
    segs = pd.DataFrame({"start_s": [1.0, 1.6, 2.3], "end_s": [1.5, 2.2, 3.0], "text": ["hello", "my", "year"]})

    class Tr:
        segments = segs
    monkeypatch.setattr(nl.speech, "transcribe", lambda *a, **k: Tr())
    tl = nl.Timeline(like=nl.example("clip"))
    tl.add(nl.example("clip"), start=0.0, seconds=0.8, voice="auto").add(nl.example("clip"), start=1.5, seconds=2, voice="auto")
    assert [s.voice for s in tl.shots] == [False, True]


def test_voice_auto_ignores_a_stretched_word(monkeypatch):
    segs = pd.DataFrame({"start_s": [0.1, 2.0, 30.1], "end_s": [0.9, 30.0, 30.6], "text": ["a", "b", "c"]})

    class Tr:
        segments = segs
    monkeypatch.setattr(nl.speech, "transcribe", lambda *a, **k: Tr())
    assert nl.Timeline._speaks(nl.example("clip"), 0.0, 2.0) is True
    assert nl.Timeline._speaks(nl.example("clip"), 8.0, 6.0) is False


@needs_ffmpeg
def test_agent_tool_proposes_a_cut_and_writes_nothing(tmp_path):
    import shutil
    folder = tmp_path / "media"
    folder.mkdir()
    for n in ("clip", "photo", "song"):
        shutil.copy2(nl.example(n), folder)
    lib = nl.scan(folder)
    ids = {r.kind: r.id[:8] for r in lib.itertuples()}
    before = sorted(p.name for p in folder.iterdir())
    d = nl.tools.call("propose_cut", {"folder": str(folder), "ids": [ids["photo"], ids["video"]], "song": ids["audio"],
                                       "song_start": 4.0, "titles": [["My Year", 0.5]]})
    assert sorted(p.name for p in folder.iterdir()) == before
    tl = nl.Timeline.load(d["timeline"])
    assert [Path(s.source).name for s in tl.shots] == ["photo.jpg", "clip.mp4"] and tl.snapped == "beat"
    assert "review" in d and d["review"]["kind"] == "review"


@needs_ffmpeg
def test_copies_finds_transcodes_keeps_the_original_and_spares_lookalikes(tmp_path):
    import shutil
    folder = tmp_path / "media"
    folder.mkdir()
    shutil.copy2(nl.example("clip"), folder / "orig.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(folder / "orig.mp4"), "-r", "12.5", "-vf", "scale=640:360",
                    "-c:v", "libx264", "-crf", "35", "-c:a", "aac", str(folder / "copy.mp4")], check=True)
    shutil.copy2(nl.example("photo"), folder / "a.jpg")
    from PIL import Image, ImageDraw
    im = Image.open(folder / "a.jpg")
    ImageDraw.Draw(im).rectangle((300, 200, 900, 700), fill=(240, 240, 240))   # a different picture, same layout
    im.save(folder / "b.jpg")
    lib = nl.scan(folder)
    names = lambda g: [lib.set_index("id").at[i, "path"] for i in g]
    groups = [names(g) for g in lib.nl.copies()]
    assert groups == [["orig.mp4", "copy.mp4"]]
    assert sorted(lib.nl.unique().path) == ["a.jpg", "b.jpg", "orig.mp4"]


def test_presets_set_what_a_destination_needs():
    nl.set_theme("instagram")
    t = nl._theme_module.get()
    assert t.frame == (1080, 1920) and t.fit == "blur" and t.master == ".mp4"
    assert nl.Timeline().size == (1080, 1920) and nl.Timeline().fps == 30.0
    nl.set_theme("broadcast", title_color="#fff3dc")
    assert nl._theme_module.get().loudness == -23.0 and nl._theme_module.get().title_color == "#fff3dc"
    with nl.theme("master"):
        assert nl._theme_module.get().loudness is None
    with pytest.raises(ValueError, match="no preset called"):
        nl.set_theme("tiktok-ish")


@needs_ffmpeg
def test_check_knows_motion_inside_a_shot_from_a_flash(tmp_path):
    strobe = tmp_path / "strobe.mp4"   # hard colour jumps every 0.3 s inside one clip, like a whip pan
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "color=c=black:s=320x180:r=25:d=3,geq=lum='if(lt(mod(T,0.6),0.3),40,220)':cb=128:cr=128",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(strobe)], check=True)
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=2).add(strobe, seconds=2.4)
    tl.add(nl.example("portrait"), seconds=0.4).add(nl.example("photo"), seconds=2)
    out = tmp_path / "c.mp4"
    tl.plan(out).apply()
    r = tl.check(out)
    flashes = r.issues[r.issues.kind == "flash"]
    assert len(flashes) == 1 and abs(flashes.start_s.iloc[0] - 4.4) < 0.15     # the real 0.4 s shot
    assert (r.issues.kind == "motion").sum() >= 2                             # the strobe, as motion


@needs_ffmpeg
def test_title_pinned_to_a_shot_follows_it_and_crossing_is_flagged():
    tl = nl.Timeline(like=nl.example("clip")).add(nl.example("photo"), seconds=1.5).add(nl.example("portrait"), seconds=2.0)
    tl.title("My Year", at=0.5, seconds=3)
    assert "title over a cut" in set(tl.review().issues.kind)
    tl.titles = []
    tl.title("My Year", shot=2)
    t = tl._fitted_titles()[0][0]
    assert t.at > 1.5 and t.at + t.seconds < 3.5 and tl.review().ok
    tl.shots[0].seconds = 2.5                          # an edit moves the cut: the title moves with its shot
    assert tl._fitted_titles()[0][0].at > 2.5
    assert nl.Timeline.load(tl.to_dict()).titles[0].shot == 2
    with pytest.raises(ValueError, match="no shot 5"):
        tl.title("x", shot=5)


@needs_ffmpeg
def test_mixed_order_alternates_and_pace_follows_loudness(tmp_path):
    import shutil
    folder = tmp_path / "media"
    folder.mkdir()
    for k in range(3):
        shutil.copy2(nl.example("clip"), folder / f"c{k}.mp4")
    for k in range(2):
        shutil.copy2(nl.example("photo"), folder / f"p{k}.jpg")
    lib = nl.scan(folder)
    tl = lib.sort_values("path").nl.timeline(order="mix", unique=False, seconds=1.0)
    assert ["still" if s.still else "clip" for s in tl.shots] == ["clip", "still", "clip", "still", "clip"]
    q = nl.Timeline(like=nl.example("clip"))
    for _ in range(6):
        q.add(nl.example("photo"), seconds=2.0)
    q.song(nl.example("song"), start=2.0).pace(2.0)      # the song's first half is quiet, the second loud
    first, last = q.shots[0].seconds, q.shots[-1].seconds
    assert first > 2.0 > last


@needs_ffmpeg
def test_day_breaks_dissolve_only_where_the_date_changes(tmp_path):
    import shutil
    folder = tmp_path / "media"
    folder.mkdir()
    for k in range(3):
        shutil.copy2(nl.example("photo"), folder / f"p{k}.jpg")
    lib = nl.scan(folder).sort_values("path")
    lib["taken_at"] = pd.to_datetime(["2026-07-01 10:00", "2026-07-01 18:00", "2026-07-02 09:00"], utc=True)
    tl = lib.nl.timeline(seconds=2.0, day_breaks=True, unique=False)
    assert tl.dissolves == {2: 0.6}


@needs_ffmpeg
def test_scoring_prefers_sharp_and_well_exposed_moments(tmp_path):
    import subprocess

    from PIL import ImageFilter

    from niveuler import scoring
    sharp = _detailed()
    sharp.save(tmp_path / "sharp.jpg")
    sharp.filter(ImageFilter.GaussianBlur(6)).save(tmp_path / "blur.jpg")
    sharp.point(lambda v: v // 8).save(tmp_path / "dark.jpg")
    s, b, d = (scoring.photo(tmp_path / f)["score"] for f in ("sharp.jpg", "blur.jpg", "dark.jpg"))
    assert s > b and s > d
    # a clip: 2 s blurred, then 2 s sharp; the best 1.5 s must start in the sharp half
    clip = tmp_path / "half.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-t", "2", "-i", str(tmp_path / "blur.jpg"),
                    "-loop", "1", "-t", "2", "-i", str(tmp_path / "sharp.jpg"), "-filter_complex",
                    "[0]scale=320:180,setsar=1[a];[1]scale=320:180,setsar=1[b];[a][b]concat=n=2:v=1",
                    "-r", "25", "-pix_fmt", "yuv420p", str(clip)], check=True)
    t0, score = scoring.best_moment(clip, 1.5)
    assert t0 >= 2.0 and score > 0


@needs_ffmpeg
def test_pick_keeps_the_best_in_table_order_and_best_moves_clip_starts(tmp_path):
    import shutil

    from PIL import ImageFilter
    folder = tmp_path / "media"
    folder.mkdir()
    im = _detailed()
    im.save(folder / "a_sharp.jpg")
    im.filter(ImageFilter.GaussianBlur(8)).save(folder / "b_blur.jpg")
    im.save(folder / "c_sharp.jpg", quality=90)
    shutil.copy2(nl.example("clip"), folder / "d_clip.mp4")
    lib = nl.scan(folder).sort_values("path")
    photos = lib[lib.kind == "photo"]
    photos.attrs = lib.attrs
    names = [Path(s.source).name for s in photos.nl.timeline(seconds=1.0, pick=2, unique=False).shots]
    assert names == ["a_sharp.jpg", "c_sharp.jpg"]              # the blurred one left out, order kept
    clips = lib[lib.kind == "video"]
    clips.attrs = lib.attrs
    clip_shot = clips.nl.timeline(seconds=1.0, unique=False, best=True).shots[0]
    from niveuler import _probe
    assert 0.0 <= clip_shot.start <= _probe.av_fields(Path(clip_shot.source))["dur_s"] - 1.0


def _detailed():
    """A picture with fine detail and mid-tones (seeded), so blur and darkness change its score."""
    from PIL import Image
    rng = np.random.default_rng(7)
    a = (rng.random((180, 320)) * 120 + 60).astype(np.uint8)
    return Image.fromarray(np.stack([a, a, a], -1))


@needs_ffmpeg
def test_long_cuts_render_in_pieces_with_the_same_frames(tmp_path, monkeypatch):
    import niveuler._render as T
    from niveuler import _probe
    def cut():
        tl = nl.Timeline(size=(320, 180), fps=25)
        for k in range(5):
            tl.add(nl.example("photo" if k % 2 else "portrait"), seconds=1.0)
        tl.add(nl.example("clip"), seconds=1.0)
        tl.dissolve([2])                       # pieces of 2 would split at cut 2: it must move
        return tl
    one = tmp_path / "one.mp4"
    cut().plan(one).apply()
    monkeypatch.setattr(T, "ONE_GRAPH", 3)
    monkeypatch.setattr(T, "PIECE", 2)
    tl = cut()
    p = tl.plan(tmp_path / "pieces.mp4")
    assert "lossless pieces" in p.steps[0].what
    p.apply()
    frames = [int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v",
                                  "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(f)],
                                 capture_output=True, text=True).stdout) for f in (one, tmp_path / "pieces.mp4")]
    assert frames[0] == frames[1] == round(tl.duration * 25)
    assert _probe.av_fields(tmp_path / "pieces.mp4")["color"] == "Rec.709"


def test_faces_are_opt_in_and_say_what_is_missing(tmp_path, monkeypatch):
    from niveuler import scoring
    monkeypatch.setenv("NIVEULER_FACE_MODEL", str(tmp_path / "missing.onnx"))
    monkeypatch.setattr(scoring, "_DETECTOR", None)
    ok, why = scoring.faces_status()
    assert not ok and ("OpenCV" in why or "no face model" in why)
    with pytest.raises(scoring.FacesUnavailable):
        scoring.photo(nl.example("photo"), faces=True)
    assert "faces" not in scoring.photo(nl.example("photo"))      # default: unchanged, no faces column
    bad = tmp_path / "fake.onnx"
    bad.write_bytes(b"not a model")
    monkeypatch.setenv("NIVEULER_FACE_MODEL", str(bad))
    pytest.importorskip("cv2")
    ok, why = scoring.faces_status()
    assert not ok and "SHA-256" in why                             # a swapped file is never loaded


@needs_ffmpeg
def test_face_scores_join_the_score(tmp_path, monkeypatch):
    import numpy as np

    from niveuler import scoring

    class Fake:                                    # a detector that sees a face covering 5% of the frame
        def setInputSize(self, size):
            self.size = size

        def detect(self, img):
            w, h = self.size
            side = (0.05 * w * h) ** 0.5
            return 1, np.array([[10, 10, side, side, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.99]])

    monkeypatch.setattr(scoring, "_detector", lambda: Fake())
    pic = tmp_path / "texture.png"
    _detailed().save(pic)
    plain = scoring.photo(pic, faces=False)
    with_face = scoring.photo(pic, faces=True)
    assert with_face["faces"] == 1.0
    assert with_face["score"] == pytest.approx(0.8 * plain["score"] + 0.2, abs=0.002)
    s = scoring.clip(nl.example("clip"), faces=True)
    assert "faces" in s.columns and (s.faces == 1.0).all()


def test_timeline_refuses_impossible_values(tmp_path):
    """Review finding 9: negative, zero, huge or NaN lengths, 0 fps and giant frames used to be accepted."""
    photo = nl.example("photo")
    for bad in (-5, 0, float("nan"), float("inf"), 1e9):
        with pytest.raises(ValueError):
            nl.Timeline(size=(320, 180)).add(photo, seconds=bad)
    for size, fps in (((100000, 100000), 25), ((320, 180), 0), ((320, 180), float("nan")), ((0, 180), 25)):
        with pytest.raises(ValueError):
            nl.Timeline(size=size, fps=fps)
    tl = nl.Timeline(size=(320, 180)).add(photo, seconds=2)
    with pytest.raises(ValueError):
        tl.title("x", at=-1)
    with pytest.raises(ValueError):
        tl.title("x", like="/etc/hosts")


def test_loading_timeline_json_checks_every_value(tmp_path, monkeypatch):
    photo = nl.example("photo")
    good = nl.Timeline(size=(320, 180)).add(photo, seconds=2).title("Hi", at=0.5).to_dict()
    nl.Timeline.load(good)
    import copy
    for change in (lambda d: d["shots"][0].update(seconds=float("nan")), lambda d: d.update(fps=0),
                   lambda d: d.update(size=[12000, 12000]), lambda d: d["titles"][0]["options"].update(like="/etc/hosts"),
                   lambda d: d["titles"][0]["options"].update(font="/etc/hosts"), lambda d: d["shots"][0].update(evil=1)):
        d = copy.deepcopy(good)
        change(d)
        with pytest.raises(ValueError):
            nl.Timeline.load(d)
    mine = tmp_path / "mine"                                         # a person's own photo, not niveuler's example
    mine.mkdir()
    shutil.copy(photo, mine / "photo.jpg")
    own = nl.Timeline(size=(320, 180)).add(mine / "photo.jpg", seconds=2).to_dict()
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(tmp_path / "elsewhere"))   # the photo is outside this
    with pytest.raises(ValueError, match="outside"):
        nl.Timeline.load(own, from_agent=True)
    monkeypatch.setenv("NIVEULER_MEDIA_ROOTS", str(mine))
    assert nl.Timeline.load(own, from_agent=True).duration == 2
    assert nl.Timeline.load(good, from_agent=True).duration == 2       # niveuler's own examples are always readable

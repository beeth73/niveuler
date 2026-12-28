# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The rest of 0.1.3 (D76): every format out, narration and J/L cuts, the critic's dissolves, the longer song,
sizes and safe areas, smart reframing, drafts, export choices, terminals, the room in the rear speakers, measured
head responses, sound effects the music buries, and the offline guide."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

import niveuler as nl

from .conftest import needs_ffmpeg

README = Path(__file__).resolve().parents[1] / "README.md"


def _probe(path, what="stream=codec_name,width,height"):
    return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", what, "-of",
                           "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip()


def _cut(tmp_path, seconds=2):
    lib = nl.scan(nl.example("folder"))
    return lib.nl.timeline(song=nl.example("song"), seconds=seconds)


def test_readme_first_cut_has_nothing_to_look_at(tmp_path, monkeypatch):
    # the README's first cut printed two "look" items (a title across a cut, a portrait filling 38% of the frame)
    monkeypatch.chdir(tmp_path)                           # anything the README writes lands here, not in the repo
    code = README.read_text(encoding="utf-8").split("## Make a cut", 1)[1].split("```python", 1)[1].split("```", 1)[0]
    lines = [ln for ln in code.splitlines() if ln.strip() and "plan(" not in ln and "check(" not in ln
             and "print(" not in ln and "export(" not in ln]
    scope: dict = {}
    exec("\n".join(lines), scope)                         # noqa: S102 - the README's own lines
    try:
        r = scope["tl"].review()
        assert r.issues.empty, r
    finally:
        nl.set_theme()


def test_example_song_of_any_length():
    p = nl.example("song", seconds=60)
    assert abs(nl.audio.info(p)["seconds"] - 60) < 0.05
    m = nl.sound.analyze(p)
    assert abs(m.bpm - 120) < 2 and m.phrases, (m.bpm, m.phrases)      # phrase changes for cuts to follow
    assert nl.example("song", seconds=16) == nl.example("song")
    with pytest.raises(ValueError):
        nl.example("clip", seconds=30)
    with pytest.raises(ValueError):
        nl.example("song", seconds=5)


def test_sizes_by_name_and_pixels():
    assert nl.size("4:5") == (1080, 1350) and nl.size("1080x1350") == (1080, 1350)
    assert nl.size("instagram reel") == (1080, 1920)
    for bad in ("10x10", "huge", "1080x"):
        with pytest.raises(ValueError):
            nl.size(bad)
    with nl.theme(size="youtube shorts") as t:
        assert t.frame == (1080, 1920) and t.fps == 30 and t.safe_area[2] > 0.15
    assert nl.Timeline(size="4:5").size == (1080, 1350)
    assert "tiktok" in nl.sizes() and "choices on export" in nl.exports()


def test_titles_stay_inside_the_safe_area():
    from niveuler import text
    with nl.theme(safe_area=(0.0, 0.0, 0.3, 0.0)):
        img = text.card("Caption", frame=(1080, 1920), position="lower-third")
    rows = np.flatnonzero(np.asarray(img)[..., 3].max(1) > 0)
    assert rows.max() < 1920 * 0.7 + 4, rows.max()     # nothing in the bottom 30%
    with pytest.raises(ValueError):
        nl.set_theme(safe_area=(0.5, 0, 0.5, 0))
    nl.set_theme()


@needs_ffmpeg
def test_sound_alone_in_every_format(tmp_path):
    tl = _cut(tmp_path)
    for ext, codec in ((".mp3", "mp3"), (".m4a", "aac"), (".opus", "opus"), (".aif", "pcm_s24be"),
                       (".flac", "flac"), (".wav", "pcm_s24le")):
        p = tl.plan(tmp_path / f"s{ext}")
        p.apply()
        assert nl.audio.info(tmp_path / f"s{ext}")["codec"] == codec
        L = p.check.loudness
        assert abs(L["integrated_lufs"] + 14) <= 1 and L["true_peak_db"] <= -1.0 + 0.05, (ext, L)
    x = nl.audio.read(nl.example("song"))[:48000]
    nl.audio.write_plan(x, tmp_path / "a.m4a", codec="alac").apply()
    assert nl.audio.info(tmp_path / "a.m4a")["codec"] == "alac"
    with pytest.raises(ValueError):
        nl.audio.write_plan(x, tmp_path / "a.ogg")
    with pytest.raises(ValueError, match="stereo"):
        nl.audio.write_plan(np.zeros((480, 6), np.float32), tmp_path / "b.mp3")


@needs_ffmpeg
def test_mp3_of_a_51_mix_is_folded_down(tmp_path):
    with nl.theme("cinema"):
        tl = _cut(tmp_path)
        p = tl.plan(tmp_path / "s.mp3")
        p.apply()
    assert nl.audio.info(tmp_path / "s.mp3")["channels"] == 2
    assert any("MP3 carries at most stereo" in n for n in p.notes), p.notes


def _voice(tmp_path, at=1.0, words=(0.6, 1.4), seconds=4.0):
    """A stand-in voice: tones where it 'speaks', silence between."""
    sr = 48000
    t = np.arange(int(seconds * sr)) / sr
    x = np.zeros_like(t)
    for a in (0.2, 2.4):
        on = (t >= a) & (t < a + words[1] - words[0])
        x[on] = 0.3 * np.sin(2 * np.pi * 220 * t[on])
    path = tmp_path / "voice.wav"
    nl.audio.write_plan(x.astype(np.float32), path).apply()
    return path


@needs_ffmpeg
def test_narration_ducks_the_song_only_where_it_speaks(tmp_path):
    from niveuler import _render
    v = _voice(tmp_path)
    spans = _render.speaking(nl.audio.read(v), 48000)
    assert len(spans) == 2 and abs(spans[0][0] - 0.2) < 0.06 and abs(spans[1][0] - 2.4) < 0.06, spans
    tl = _cut(tmp_path, seconds=3)
    tl.narrate(v, at=1.0)
    tl.plan(tmp_path / "n.wav").apply()
    music = tl.mixed.stems["music"]
    lvl = lambda a, b: 20 * np.log10(np.sqrt((music[int(a * 48000):int(b * 48000)] ** 2).mean()) + 1e-9)
    # ducked while speaking (1.2 to 2.0 s), back up in the pause (2.6 to 3.2 s)
    assert lvl(1.4, 1.9) < lvl(2.7, 3.2) - 6, (lvl(1.4, 1.9), lvl(2.7, 3.2))
    d = json.loads(json.dumps(tl.to_dict(), default=str))
    assert nl.Timeline.load(d).voices[0].at == 1.0
    with pytest.raises(FileNotFoundError):
        tl.narrate(tmp_path / "missing.wav")


@needs_ffmpeg
def test_j_cut_starts_the_sound_before_the_picture(tmp_path):
    clip = nl.example("clip")
    tl = nl.Timeline(size=(640, 360))
    tl.add(nl.example("photo"), seconds=2)
    tl.add(clip, start=1.0, seconds=2, lead=0.8)
    tl.plan(tmp_path / "j.wav").apply()
    clips = tl.mixed.stems["clips"]
    assert np.abs(clips[int(1.4 * 48000):int(1.9 * 48000)]).max() > 0.01      # heard before its picture at 2 s
    assert np.abs(clips[: int(1.0 * 48000)]).max() == 0
    with pytest.raises(ValueError):
        nl.Timeline().add(nl.example("photo"), lead=1)


@needs_ffmpeg
def test_critic_finds_slow_dissolves_between_dark_pictures(tmp_path):
    from PIL import Image

    from niveuler import _scenes
    ims = []                                           # three different dark pictures
    a = np.asarray(_scenes.draw(640, 360, _scenes.DUSK, seed=3), np.float32)
    b = np.asarray(_scenes.draw(640, 360, _scenes.GOLDEN, seed=8), np.float32)[:, ::-1]
    for k, pic in enumerate((a, a[::-1], b)):
        path = tmp_path / f"d{k}.png"
        Image.fromarray((np.asarray(pic, np.float32) * 0.18).astype(np.uint8)).save(path)
        ims.append(path)
    tl = nl.Timeline(size=(640, 360))
    for p in ims:
        tl.add(p, seconds=4)
    tl.dissolve([1, 2], seconds=1.6)
    tl.plan(tmp_path / "d.mp4").apply()
    found = nl.critique.review(tmp_path / "d.mp4").cuts
    assert all(any(abs(f - c) < 0.35 for f in found) for c in (4.0, 8.0)), found
    assert nl.critique.review(nl.example("clip")).cuts == []          # a moving shot is not a dissolve
    bright = tmp_path / "bright.png"                                    # nor is a title fading in and out
    Image.fromarray((a * 0.6).astype(np.uint8)).save(bright)
    tl = nl.Timeline(size=(640, 360)).add(bright, seconds=6)
    tl.title("A title", shot=1, at=1.5, seconds=2.5, size=60)
    tl.plan(tmp_path / "t.mp4").apply()
    assert nl.critique.review(tmp_path / "t.mp4").cuts == []


@needs_ffmpeg
def test_video_formats_and_draft(tmp_path):
    tl = _cut(tmp_path)
    p = tl.plan(tmp_path / "d.mp4", draft=True)
    p.apply()
    assert _probe(tmp_path / "d.mp4") == "h264,640,360" and any("draft" in n for n in p.notes)
    tl.plan(tmp_path / "w.webm").apply()
    assert _probe(tmp_path / "w.webm").startswith("vp9") and nl.audio.info(tmp_path / "w.webm")["codec"] == "opus"
    tl.plan(tmp_path / "a.gif").apply()
    assert _probe(tmp_path / "a.gif").startswith("gif")
    with nl.theme(video_codec="hevc", quality="small"):
        tl.plan(tmp_path / "h.mp4").apply()
    assert _probe(tmp_path / "h.mp4").startswith("hevc")
    with nl.theme(video_codec="vp9"), pytest.raises(ValueError, match="cannot carry"):
        tl.plan(tmp_path / "x.mp4")
    with pytest.raises(ValueError):
        tl.plan(tmp_path / "x.avi")


@needs_ffmpeg
def test_export_chooses_with_defaults_and_leaves_the_theme(tmp_path):
    tl = _cut(tmp_path)
    p = tl.export(tmp_path / "r.mp4", "instagram reel", quality="standard")
    p.apply()
    assert _probe(tmp_path / "r.mp4") == "h264,1080,1920"
    assert p.check.ok, p.check
    from niveuler.theme import get
    assert get().frame == (1920, 1080) and get().quality == "high"          # the theme in force is unchanged
    with pytest.raises(ValueError):
        tl.export(tmp_path / "r.mp4", "myspace")


@needs_ffmpeg
def test_smart_fit_keeps_the_subject(tmp_path):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1920, 1080), (38, 38, 44))
    d = ImageDraw.Draw(im)
    d.rectangle([1500, 400, 1800, 700], fill=(240, 240, 240))
    im.save(tmp_path / "w.png")
    fx, fy = nl.picture.focus(tmp_path / "w.png")
    assert fx > 0.7 and 0.4 < fy < 0.6, (fx, fy)
    tl = nl.Timeline(size=(540, 960))
    tl.add(tmp_path / "w.png", seconds=1)
    with nl.theme(fit="smart"):
        tl.plan(tmp_path / "s.mp4").apply()
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / "s.mp4"), "-frames:v", "1", "-f", "rawvideo",
                        "-pix_fmt", "gray", "-"], capture_output=True).stdout
    g = np.frombuffer(r, np.uint8).reshape(960, 540)
    assert (g > 200).mean() > 0.1                       # the white square is in the tall frame (a centre crop misses it)


@needs_ffmpeg
def test_terminal_types_and_scrolls(tmp_path):
    lines = ["$ pip install niveuler", *[f"line {k}" for k in range(40)], ">>> import niveuler as nl"]
    p = nl.terminal(lines, tmp_path / "t.mp4", size=(640, 360), cps=60)
    p.apply()
    assert _probe(tmp_path / "t.mp4") == "h264,640,360"
    assert not nl.critique.review(tmp_path / "t.mp4").problems.shape[0]
    with pytest.raises(ValueError):
        nl.terminal([], tmp_path / "e.mp4")
    with pytest.raises(ValueError):
        nl.terminal(["x"], tmp_path / "e.gif")


def test_terminal_fills_an_exact_length(tmp_path):
    """seconds= gives the clip that length: long typing is sped up to fit, and a few short lines are typed slowly
    enough that the scene doesn't sit still (the critic would call that a freeze)."""
    def length(f):
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                     str(f)], capture_output=True, text=True).stdout)
    many = [f">>> x = {k}" for k in range(30)]
    nl.terminal(many, tmp_path / "long.mp4", size=(320, 320), seconds=4).apply()
    assert abs(length(tmp_path / "long.mp4") - 4) < 0.1
    nl.terminal([">>> tl.check('film.mp4')", "no problems found"], tmp_path / "short.mp4", size=(320, 320),
                seconds=10).apply()
    assert abs(length(tmp_path / "short.mp4") - 10) < 0.1
    assert not nl.critique.review(tmp_path / "short.mp4").problems.shape[0]


def test_room_goes_to_the_rear_speakers_only():
    x = nl.audio.read(nl.example("song"))
    m = nl.sound.Mix(16, layout="5.1")
    m.place(x, 0, track="music")
    assert m.room(-14)
    st = m.stems()
    lvl = lambda a: 10 * np.log10((a ** 2).mean() + 1e-12)
    assert np.abs(st["room"][:, :4]).max() == 0                     # nothing in front, centre or LFE
    assert -18 < lvl(st["room"][:, 4:]) - lvl(st["music"][:, :2]) < -12
    s = nl.sound.Mix(16, layout="stereo")
    assert not s.room(-14)
    with pytest.raises(ValueError):
        nl.Timeline().room(-10, room="stadium")


def test_measured_head_responses_match_the_model(tmp_path):
    from niveuler import spatial
    for a in range(-180, 180, 10):
        nl.audio.write_plan(spatial.head_response(a), tmp_path / f"azi_{a}.wav", bits=32).apply()
    x = nl.audio.read(nl.example("song"), layout="5.1")[: 48000 * 2]
    a, b = spatial.binaural(x, "5.1"), spatial.binaural(x, "5.1", hrir=tmp_path)
    assert np.abs(a - b).max() < 1e-4 * np.abs(a).max() + 1e-6
    flipped = spatial.hrirs(tmp_path, left_positive=True)
    assert np.allclose(flipped.nearest(30), spatial.hrirs(tmp_path).nearest(-30))
    with pytest.raises(ValueError):
        spatial.hrirs(tmp_path / "nothing")


def test_buried_sound_effect_is_named():
    sr = 48000
    m = nl.sound.Mix(4, layout="stereo")
    m.place(0.5 * np.random.default_rng(1).standard_normal((4 * sr, 2)).astype(np.float32), 0, track="music")
    knock = np.zeros((sr // 4, 2), np.float32)
    knock[:200] = 0.01
    m.place(knock, 2.0, track="effects", label="knock")
    notes = m.render().notes
    assert any("knock" in n and "hard to hear" in n for n in notes), notes


def test_offline_guide_is_one_page_from_the_code(tmp_path, monkeypatch):
    from niveuler import _help
    page = _help.html()
    assert page.startswith("<!DOCTYPE html>") and "nl.Timeline.export" in page and "<script>" in page
    assert not re.search(r"<(script|link|img)[^>]+(src|href)=", page)     # nothing fetched from the network
    monkeypatch.setenv("NIVEULER_CACHE", str(tmp_path))
    opened = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    path = nl.help(open=True)
    assert Path(path).is_file() and opened


def test_agents_get_the_export_choices(tmp_path):
    folder = tmp_path / "media"
    shutil.copytree(nl.example("folder"), folder)
    lib = nl.scan(folder)
    ids = [r.id[:8] for r in lib.itertuples() if r.kind in ("photo", "video")]
    out = nl.tools.call("propose_cut", {"folder": str(folder), "ids": ids, "size": "4:5", "video": "hevc",
                                        "quality": "small"})
    assert out["timeline"]["size"] == [1080, 1350], out
    assert ".export(path, size='4:5', video='hevc', quality='small')" in out["render_with"]
    bad = nl.tools.call("propose_cut", {"folder": str(folder), "ids": ids, "video": "divx"})
    assert bad["kind"] == "error" and "video must be one of" in bad["message"]


def test_review_round_fixes(tmp_path):
    """The code review of 0.1.3's last part: each of these failed before its fix."""
    import sys
    term = sys.modules["niveuler.terminal"]          # nl.terminal is the function
    # a sped-up terminal keeps every line: the last event lands inside the clip
    many = [f">>> x = {k}" for k in range(30)]
    _, end = term._events(many, 28.0, 0.06, 0.4)
    k = (end - 0.4) / (4 - 0.5 - 0.4)                     # as terminal(seconds=4) speeds it up
    ev, end = term._events(many, 28.0 * k, 0.06 / k, 0.4, beat=1 / k)
    assert end <= 3.55 and ev[-1][1] == 30
    # export changes only what it names: a 9:16 timeline keeps its frame when only the rate is asked
    tl = nl.Timeline(size="9:16", fps=30).song(nl.example("song"))
    tl.add(nl.example("photo"), seconds=1)
    p = tl.export(tmp_path / "a.mp4", fps=24)
    p.apply()
    assert _probe(tmp_path / "a.mp4") == "h264,1080,1920"
    assert tl.mixed is not None                         # the copy's mix comes back, so stems_plan works
    # a codec the file can't carry is refused when planning a terminal, and no part file is left
    with nl.theme(video_codec="vp9"), pytest.raises(ValueError):
        nl.terminal(["x"], tmp_path / "t.mp4")
    assert not list(tmp_path.glob(".t.*"))


def test_picture_info_reads_without_protecting(tmp_path):
    from niveuler import plan
    i = nl.picture.info(nl.example("clip"))
    assert i["codec"] and i["width"] and i["height"] and i["fps"] and i["seconds"] > 0
    assert nl.picture.info(nl.example("song"))["width"] is None
    assert not any(str(r) == str(nl.example("clip").parent) for r in plan._PROTECTED)


def test_dissolve_with_nothing_chosen_is_refused():
    """dissolve(seconds=1.6) once did nothing, silently, and a film meant to dissolve cut hard."""
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=2).add(nl.example("photo"), seconds=2)
    with pytest.raises(ValueError, match="needs cuts or on="):
        tl.dissolve(seconds=1.6)
    assert tl.dissolve([1], seconds=1.0).dissolves == {1: 0.8}

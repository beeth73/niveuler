# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""0.1.2 regressions, found by cutting niveuler's own explainer with niveuler."""
import numpy as np
import pytest

import niveuler as nl
from niveuler import _ff, _render, audio
from niveuler.theme import get

from .conftest import needs_ffmpeg


def _hot_film(tmp_path):
    """A finished .mp4 whose AAC sound peaks near 0 dBTP, as transient-heavy music can after encoding (the
    explainer's song went from a -2 dBTP mix to -0.3 dBTP), with the mix it was made from."""
    sr = 48000
    t = np.arange(sr * 4) / sr
    x = (0.98 * np.sign(np.sin(2 * np.pi * 220 * t)) * (np.mod(t, 0.5) < 0.08)).astype(np.float32)
    wav = tmp_path / "mix.wav"
    audio.write_plan(np.stack([x, x], 1), wav, overwrite=True).apply()
    film = tmp_path / "film.mp4"
    _ff.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=160x90:r=25:d=4", "-i", str(wav),
             "-c:v", "libx264" if "libx264" in _ff.encoders() else "mpeg4", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-shortest", str(film)], check=True)
    return film, wav


@needs_ffmpeg
def test_aac_overshoot_is_measured_and_corrected(tmp_path):
    film, wav = _hot_film(tmp_path)
    before = _render._aac_true_peak(film)
    ceiling = get().ceiling_db
    assert before > ceiling, f"the test film should start over the ceiling, not at {before}"
    tl = nl.Timeline(size=(160, 90))
    _render._hold_aac_peaks(tl, film, wav, venc_copy=["-c:v", "copy"])
    after = _render._aac_true_peak(film)
    assert after <= ceiling, f"still {after} dBTP after correction"
    assert any("AAC pushed the peaks" in n for n in tl.notes)
    assert nl.critique.review(film).duration_s > 3.9          # the picture survived the audio-only re-encode


@needs_ffmpeg
def test_aac_correction_is_measured_after_every_pass(tmp_path, monkeypatch):
    """Linux's FFmpeg AAC overshot more than macOS's: one pass left -0.9 dBTP and the old loop never looked again."""
    film, wav = _hot_film(tmp_path)
    seen = iter([0.5, -0.9, -1.2])                         # measured: first, after pass 1, after pass 2
    monkeypatch.setattr(_render, "_aac_true_peak", lambda path: next(seen))
    tl = nl.Timeline(size=(160, 90))
    _render._hold_aac_peaks(tl, film, wav, venc_copy=["-c:v", "copy"])
    assert next(seen, "done") == "done", "the result of the second pass was not measured"
    assert not any("still peaks" in n for n in tl.notes)
    assert any("AAC pushed the peaks" in n for n in tl.notes)


@needs_ffmpeg
def test_aac_that_will_not_come_down_says_so(tmp_path, monkeypatch):
    film, wav = _hot_film(tmp_path)
    monkeypatch.setattr(_render, "_aac_true_peak", lambda path: -0.5)
    tl = nl.Timeline(size=(160, 90))
    _render._hold_aac_peaks(tl, film, wav, venc_copy=["-c:v", "copy"], tries=2)
    assert any("still peaks at -0.5 dBTP after 2 corrections" in n for n in tl.notes)


@needs_ffmpeg
def test_films_under_the_ceiling_are_left_alone(tmp_path):
    tl = nl.Timeline(size=(320, 180)).add(nl.example("photo"), seconds=4).song(nl.example("song"))
    plan = tl.plan(tmp_path / "film.mp4")
    plan.apply()
    assert plan.check.loudness["true_peak_db"] <= get().ceiling_db
    assert not any("AAC pushed the peaks" in n for n in tl.notes)


@needs_ffmpeg
def test_a_film_strip_shows_a_finished_film_at_a_glance(tmp_path):
    film = tmp_path / "film.mp4"
    nl.Timeline(size=(320, 180)).add(nl.example("clip"), seconds=3).add(nl.example("photo"), seconds=3) \
        .song(nl.example("song")).plan(film).apply()
    s = nl.strip(film, frames=4, height=90)
    assert s.times == [0.75, 2.25, 3.75, 5.25]
    assert s.image.height > 90 and s.image.width > 4 * 160
    assert s._repr_png_()[:8] == b"\x89PNG\r\n\x1a\n"            # Jupyter shows it
    assert "film strip: film.mp4, 6.0 s" in str(s)
    assert s.save(tmp_path / "strip.png").stat().st_size > 1000
    left, right = s.image.getpixel((40, 45)), s.image.getpixel((3 * 168 + 40, 45))
    assert left != right                                           # the clip and the photo, not one frame twice


def test_film_strip_refuses_what_it_cannot_do(tmp_path):
    import pytest
    with pytest.raises(FileNotFoundError):
        nl.strip(tmp_path / "missing.mp4")
    with pytest.raises(ValueError, match="frames must be"):
        nl.strip(nl.example("clip"), frames=0)


def test_title_cards_on_one_background_are_not_repeats(tmp_path):
    from PIL import Image, ImageDraw
    cards = []
    for k, words in enumerate([">>> lib = nl.scan(folder)", ">>> tl.plan('film.mp4')", ">>> tl.check('film.mp4')"]):
        im = Image.new("RGB", (640, 360), (38, 38, 44))
        ImageDraw.Draw(im).text((30, 30 + 40 * k), words * 2, fill=(236, 232, 224), font_size=28)
        cards.append(tmp_path / f"card{k}.png")
        im.save(cards[-1])
    tl = nl.Timeline(size=(640, 360))
    for c in cards:
        tl.add(c, seconds=2)
    assert tl.repeats() == []
    tl.add(cards[0], seconds=2)                                    # the same card again is a repeat
    assert tl.repeats() == [(1, 4)]


@needs_ffmpeg
def test_another_moment_of_a_clip_is_not_a_repeat():
    clip = nl.example("clip")
    tl = nl.Timeline(like=clip).add(clip, seconds=2).add(clip, start=3.5, seconds=2)
    assert tl.repeats() == []


def test_fit_must_be_one_the_renderer_knows():
    with pytest.raises(ValueError, match="contain, cover, blur"):
        nl.set_theme(fit="stretch")
    nl.set_theme()


@needs_ffmpeg
def test_blur_fit_fills_the_frame_with_the_whole_picture(tmp_path):
    from niveuler.effects import _frame_at
    with nl.theme(frame=(640, 360), fit="blur", loudness=None):
        nl.Timeline().add(nl.example("portrait"), seconds=1).plan(tmp_path / "b.mp4").apply()
    with nl.theme(frame=(640, 360), fit="contain", loudness=None):
        nl.Timeline().add(nl.example("portrait"), seconds=1).plan(tmp_path / "c.mp4").apply()
    blur, bars = _frame_at(tmp_path / "b.mp4", 0.5, 64, 36), _frame_at(tmp_path / "c.mp4", 0.5, 64, 36)
    assert bars[:, :8].max() < 0.05                     # contain: black bars at the sides
    assert blur[:, :8].mean() > 0.1                     # blur: the sides filled
    assert abs(blur[:, 28:36].mean() - bars[:, 28:36].mean()) < 0.05   # the picture itself the same


def test_help_maps_topics_and_opens_each_one():
    assert "cut" in nl.help() and "agents" in nl.help()
    for topic in ("start", "folder", "cut", "titles", "sound", "shapes", "check", "safety", "agents", "models", "effects"):
        assert nl.help(topic).startswith(topic + ":")       # every call a topic names exists
    assert nl.help("aspect").startswith("shapes:")           # the words people use reach a topic
    assert "frames" in nl.help(nl.strip)                     # any object, in full
    with pytest.raises(ValueError, match="did you mean 'titles'"):
        nl.help("tittles")


def test_help_at_the_command_line(capsys):
    from niveuler.__main__ import main
    assert main(["help", "check"]) == 0 and "critique.review" in capsys.readouterr().out
    assert main(["help", "nonsense"]) == 2


def test_the_table_leads_with_what_people_read():
    from niveuler import catalog
    assert catalog.COLUMNS[:3] == ["path", "kind", "taken_at"]
    assert catalog.COLUMNS[0] != "id" and catalog.COLUMNS[-1] != "id"   # pandas shows both ends of a wide table


def test_critic_says_plainly_when_the_film_is_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        nl.critique.review(tmp_path / "nope.mp4")


@needs_ffmpeg
def test_agents_may_read_niveulers_own_examples():
    assert nl.tools.call("find", {"folder": str(nl.example("folder"))})["kind"] != "error"


def test_still_motion_must_be_known():
    with pytest.raises(ValueError, match="none, push"):
        nl.set_theme(still_motion="zoom")
    nl.set_theme()


@needs_ffmpeg
def test_a_pushed_still_moves_and_a_held_one_does_not(tmp_path):
    from niveuler.effects import _frame_at
    for motion in ("none", "push"):
        with nl.theme(frame=(320, 180), still_motion=motion, loudness=None):
            nl.Timeline().add(nl.example("photo"), seconds=2).plan(tmp_path / f"{motion}.mp4").apply()
    moved = [float(np.abs(_frame_at(tmp_path / f"{m}.mp4", 0.2, 64, 36) - _frame_at(tmp_path / f"{m}.mp4", 1.8, 64, 36)).mean())
             for m in ("none", "push")]
    assert moved[0] < 0.002 < moved[1]


def _chords(path, seconds=4.0, n=8):
    """Sustained chords with soft attacks and no beat, changing every `seconds`: a slow piano piece's shape."""
    sr = 22050
    roots = [220.0, 174.6, 261.6, 196.0, 233.1, 164.8, 293.7, 207.7]
    out = []
    for k in range(n):
        t = np.arange(int(seconds * sr)) / sr
        f = roots[k % len(roots)]
        tone = sum(np.sin(2 * np.pi * f * r * t) for r in (1, 1.26, 1.5))
        env = np.minimum(1, t / 0.15) * np.exp(-t / 3)
        out.append(tone * env)
    y = np.concatenate(out) * 0.2
    audio.write_plan(np.stack([y, y], 1).astype(np.float32), path, sr=sr).apply()
    return path


def test_music_with_no_beat_is_cut_on_its_harmony(tmp_path):
    song = nl.sound.analyze(_chords(tmp_path / "chords.wav"))
    assert not song.beats
    assert len(song.phrases) >= 5
    for t in song.phrases:                                       # every change found lands on a chord change
        assert min(abs(t - 4.0 * k) for k in range(1, 8)) < 0.35
    assert "harmony" in str(song)


@needs_ffmpeg
def test_picture_fades_up_from_black_and_down_to_it(tmp_path):
    from niveuler.effects import _frame_at
    with nl.theme(frame=(320, 180), picture_fade=1.0, loudness=None):
        nl.Timeline().add(nl.example("photo"), seconds=4).plan(tmp_path / "f.mp4").apply()
    first, mid, last = (_frame_at(tmp_path / "f.mp4", t, 32, 18).mean() for t in (0.02, 2.0, 3.9))
    assert first < 0.08 and last < 0.08 and mid > 0.15
    assert nl.critique.review(tmp_path / "f.mp4").problems.empty    # a closing fade is not a glitch


def test_trim_borders_cuts_a_mount_and_nothing_else():
    from PIL import Image, ImageDraw

    from niveuler._render import _border_box
    mounted = Image.new("RGB", (1000, 800), (8, 8, 8))
    painting = Image.effect_noise((900, 700), 60).convert("RGB")
    mounted.paste(painting, (50, 50))
    box = _border_box(mounted)
    assert box is not None and all(abs(a - b) < 15 for a, b in zip(box, (50, 50, 950, 750)))
    card = Image.new("RGB", (1920, 1080), (0, 0, 0))
    ImageDraw.Draw(card).text((800, 500), "Credits", fill="white", font_size=60)
    assert _border_box(card) is None                             # a title card on black is not a mount
    assert _border_box(Image.open(nl.example("photo"))) is None  # nor a dark sky above a dark ground


def test_generic_font_names_find_an_installed_face():
    family = nl.fonts.generic("serif")
    if family is None:
        pytest.skip("no serif face installed")
    assert nl.text.card("Moonlight", frame=(640, 360), font="serif", bold=False).getbbox() is not None
    with pytest.raises(ValueError):
        nl.fonts._face_from("no such family at all")


def test_a_title_on_a_shot_keeps_its_own_timing():
    tl = nl.Timeline(size=(640, 360)).add(nl.example("photo"), seconds=10).add(nl.example("portrait"), seconds=6)
    tl.title("kept", shot=1, at=1.5, seconds=5).title("fills", shot=2).title("clamped", shot=2, at=4, seconds=9)
    got = {t.words: (round(float(t.at), 2), round(float(t.seconds), 2)) for t in tl._fitted_titles()[0]}
    assert got["kept"] == (1.5, 5.0)
    assert got["fills"] == (10.25, 5.5)
    assert got["clamped"][0] == 14.0 and got["clamped"][0] + got["clamped"][1] <= 15.75
    assert nl.Timeline.load(tl.to_dict()).titles[0].within

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import subprocess

import numpy as np
import pandas as pd
import pytest

import niveuler as nl
from niveuler import fonts, text
from niveuler.plan import PlanRefused

from .conftest import needs_ffmpeg, needs_shaping

SAMPLES = {
    "LATIN": "My Supposedly Ordinary Year", "DEVANAGARI": "माझं वर्ष", "ARABIC": "سنة سعيدة",
    "JAPANESE": "私の一年", "TAMIL": "இனிய புத்தாண்டு", "FRENCH": "À cœur vaillant",
}


def has_font(s):
    return fonts.cover(s) is not None


def test_scripts_are_named():
    assert fonts.scripts("माझं वर्ष ✨") == ["DEVANAGARI", "EMOJI"]
    assert fonts.scripts("سنة 2026") == ["ARABIC"]


@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_each_script_renders_with_ink(name):
    if name in {"ARABIC", "DEVANAGARI", "TAMIL", "BENGALI", "THAI", "HEBREW"}:
        pytest.importorskip("PIL")
        from niveuler import text as _t
        if not _t.CAN_SHAPE:
            pytest.skip("no FriBiDi here: this script is refused, not drawn (see doctor)")
    s = SAMPLES[name]
    if not has_font(s):
        pytest.skip(f"no font for {name} on this machine")
    im = text.render(s, size=48)
    a = np.asarray(im)[..., 3]
    assert (a > 128).mean() > 0.02          # real glyphs, not empty boxes or nothing


@pytest.mark.skipif(not text.CAN_SHAPE, reason="Pillow without Raqm cannot shape complex scripts")
def test_devanagari_is_shaped_not_letter_by_letter():
    s = "र्ष"  # ra + virama + ssa: shaped, the ra becomes a small mark above, so it is narrower than unshaped
    f = fonts.cover(s)
    if f is None:
        pytest.skip("no Devanagari font")
    from PIL import ImageFont
    shaped = ImageFont.truetype(f.path, 64, index=f.index, layout_engine=ImageFont.Layout.RAQM).getlength(s)
    basic = ImageFont.truetype(f.path, 64, index=f.index, layout_engine=ImageFont.Layout.BASIC).getlength(s)
    assert shaped < basic


def test_japanese_kana_picks_a_japanese_face_and_language_decides_kanji():
    if not has_font("私の"):
        pytest.skip("no CJK font")
    ja = fonts.cover("私の一年")
    assert "gb" not in ja.family.lower() and " sc" not in ja.family.lower()
    zh = fonts.cover("一年", language="zh")
    jp = fonts.cover("一年", language="ja")
    if zh and jp and fonts.PREFS["ja"][0].lower() in {f.family.lower() for f in fonts.faces()}:
        assert zh.family != jp.family


def test_mixed_line_uses_one_face_per_script():
    s = "2026: माझं वर्ष ✨"
    rs = fonts.runs(s)
    assert "".join(t for t, _ in rs) == s
    if all(f is not None for _, f in rs):
        assert len({f.family for _, f in rs}) <= 3
        assert rs[0][0].startswith("2026")   # digits stay with the script around them


@needs_shaping
def test_missing_script_is_named(monkeypatch):
    monkeypatch.setattr(fonts, "faces", lambda refresh=False: [])
    with pytest.raises(text.MissingFont, match="Devanagari"):
        text.render("माझं", size=32)


def test_wrap_respects_width_and_breaks_spaceless_scripts():
    s = "My Supposedly Ordinary Year Can't Possibly Be This Cinematic!"
    lines = text.wrap(s, 600, size=48)
    assert len(lines) >= 2 and all(text._measure(l, 48, False, None, None) <= 600 for l in lines)
    if has_font("私の一年は映画みたい"):
        jl = text.wrap("私の一年は映画みたい私の一年は映画みたい", 300, size=48)
        assert len(jl) >= 2


def test_card_has_the_frame_size_and_is_transparent_around_text():
    c = text.card("My Supposedly Ordinary Year", frame=(640, 360), position="lower-third")
    a = np.asarray(c)[..., 3]
    assert c.size == (640, 360) and a[:50].max() == 0 and a.max() > 200


def test_subtitles_srt_and_vtt_keep_any_language(tmp_path):
    segs = pd.DataFrame({"start_s": [0.0, 2.5], "end_s": [2.4, 61.25],
                         "text": ["माझं वर्ष", " a very long line of English that needs to be split in two "]})
    srt = text.write_subtitles(segs, tmp_path / "a.srt")
    body = srt.read_text(encoding="utf-8")
    assert "1\n00:00:00,000 --> 00:00:02,400\nमाझं वर्ष" in body
    assert "00:00:02,500 --> 00:01:01,250" in body and "\n" in body.split("01:01,250\n")[1].strip()
    vtt = text.write_subtitles(segs, tmp_path / "a.vtt").read_text(encoding="utf-8")
    assert vtt.startswith("WEBVTT") and "00:00:00.000 --> 00:00:02.400" in vtt


def test_subtitles_refuse_originals(tmp_path):
    (tmp_path / "media").mkdir()
    nl.scan(tmp_path / "media", probe=False)
    with pytest.raises(PlanRefused):
        text.write_subtitles(pd.DataFrame({"start_s": [0.0], "end_s": [1.0], "text": ["x"]}), tmp_path / "media" / "x.srt")


@needs_ffmpeg
@needs_shaping
def test_title_overlay_and_subtitle_track(tmp_path):
    clip = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0x223344:s=320x180:r=12:d=3",
                    "-f", "lavfi", "-i", "sine=d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-shortest", str(clip)], check=True)
    title = text.card("माझं वर्ष" if has_font("माझं") else "My Year", like=clip)
    out = tmp_path / "titled.mov"
    text.overlay_plan(clip, title, out, at_s=0.5, seconds=2.0, fade=0.3).apply()
    def frame(t):
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(out), "-frames:v", "1",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
        return np.frombuffer(r.stdout, np.uint8).reshape(180, 320, 3).astype(float)
    assert frame(1.5).max() > 200 and frame(0.2).max() < 120   # white text while shown, none before
    srt = text.write_subtitles(pd.DataFrame({"start_s": [0.0], "end_s": [2.0], "text": ["माझं वर्ष"]}), tmp_path / "s.srt")
    muxed = tmp_path / "subs.mp4"
    text.mux_subtitles_plan(clip, srt, muxed, language="mr").apply()
    info = nl._probe.ffprobe(muxed)
    s = [x for x in info["streams"] if x["codec_type"] == "subtitle"][0]
    assert s["codec_name"] == "mov_text" and s["tags"]["language"] == "mar"


def test_srt_reads_back(tmp_path):
    segs = pd.DataFrame({"start_s": [0.25, 3600.5], "end_s": [1.5, 3602.0], "text": ["माझं वर्ष", "two\nlines"]})
    back = text.read_subtitles(text.write_subtitles(segs, tmp_path / "a.srt"))
    assert back.start_s.tolist() == [0.25, 3600.5] and back.text.tolist() == ["माझं वर्ष", "two\nlines"]
    assert text.read_subtitles(text.write_subtitles(segs, tmp_path / "a.vtt")).end_s.tolist() == [1.5, 3602.0]


@needs_ffmpeg
def test_burned_subtitles_appear_only_during_their_cue(tmp_path):
    clip = tmp_path / "grey.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0x404040:s=320x180:r=10:d=3",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)], check=True)
    segs = pd.DataFrame({"start_s": [1.0], "end_s": [2.0], "text": ["Year"]})
    out = tmp_path / "burned.mp4"
    text.burn_plan(clip, segs, out).apply()
    def frame(t):
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(out), "-frames:v", "1",
                            "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True)
        return np.frombuffer(r.stdout, np.uint8).reshape(180, 320)
    assert frame(1.5)[120:].max() > 200 and frame(0.5).max() < 90 and frame(2.5).max() < 90


@needs_shaping
def test_mixed_scripts_share_one_baseline():
    """Latin "Hello" and Devanagari "नमस्ते" both stand on the baseline (no descenders), so at 100 px their
    ink must end on the same row. Centring each font's box instead was 2 px off with macOS fonts."""
    from niveuler import text
    line = "Hello नमस्ते"
    runs = [(seg, f) for seg, f in nl.fonts.runs(line) if f]
    if len({f.family for _, f in runs}) < 2:
        pytest.skip("one font covers both scripts here")
    a = np.asarray(text._line_image(line, 100, "#ffffff", False, None, None))[..., 3]
    x, ends = 0, []
    for seg, f in runs:
        w = text._draw_run(seg, f, 100, "#ffffff", None)[0].width
        rows = np.where(a[:, x:x + w].max(1) > 128)[0]
        if seg.strip():
            ends.append(int(rows.max()))
        x += w
    assert max(ends) - min(ends) <= 1


def test_short_colours_and_bad_colours():
    from niveuler import text
    assert text._rgba("#fff") == (255, 255, 255, 255) and text._rgba("#0f08") == (0, 255, 0, 136)
    assert text._rgba("#123456") == (0x12, 0x34, 0x56, 255)
    with pytest.raises(ValueError):
        text._rgba("#ggg")


def test_unshaped_complex_scripts_are_refused_not_drawn_wrongly(monkeypatch):
    from niveuler import text
    monkeypatch.setattr(text, "CAN_SHAPE", False)
    with pytest.raises(text.NeedsShaping, match="fribidi"):
        text._line_image("नमस्ते", 60, "#fff", False, None, None)
    with pytest.raises(text.NeedsShaping):
        text._line_image("مرحبا", 60, "#fff", False, None, None)
    assert text._line_image("Hello Ωμέγα", 60, "#fff", False, None, None).width > 0   # these need no shaping
    # (Greek, not Japanese: CI's Linux has no CJK face, and this is about shaping, not coverage)


@needs_shaping
@pytest.mark.parametrize("word", ["थि", "E\u0302\u0302\u0302\u0302"])
def test_marks_above_the_ascent_are_drawn_whole(word):
    # the i-matra's loop and the chandra rise past many Devanagari faces' ascent, as stacked marks do in any face:
    # the canvas was cut at the ascent, so they were sliced flat (गॉथिक read almost as गॉथेक) on every title and
    # on the carved stone. Every pixel of ink the face draws is kept.
    from PIL import Image, ImageDraw
    face = nl.fonts.cover(word)
    if face is None:
        pytest.skip("no font here covers it")
    f = text._font(face, 100)
    whole = Image.new("L", (600, 600), 0)
    ImageDraw.Draw(whole).text((150, 250), word, font=f, fill=255, direction="ltr")
    im, _ = text._draw_run(word, face, 100, "#ffffff", None)
    a = np.asarray(im)[..., 3].astype(float)
    assert a.sum() == pytest.approx(np.asarray(whole, float).sum(), rel=0.01)

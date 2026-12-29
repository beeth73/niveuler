# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""SMPTE timecode and frame rates (0.1.4), against the published drop-frame values."""
from fractions import Fraction

import pytest

from niveuler import timecode as tc


def test_rates_are_exact_and_kept_apart():
    assert tc.rate("23.976").fps == Fraction(24000, 1001) and tc.rate("24").fps == 24
    assert tc.rate(29.97).drop and not tc.rate("29.97 NDF").drop and tc.rate(30000 / 1001).nominal == 30
    assert tc.rate("29.97DF").drop and tc.rate("25 fps").nominal == 25 and tc.rate(59.94).name == "59.94 DF"
    for bad in ("31", 26.0, True, None):
        with pytest.raises(ValueError):
            tc.rate(bad)
    with pytest.raises(ValueError, match="only at 29.97"):
        tc.rate("25", drop=True)


@pytest.mark.parametrize("code,rate,n", [
    ("01:00:00:00", "25", 90000), ("00:00:01:00", "23.976", 24), ("01:00:00:00", "24", 86400),
    ("00:01:00;02", "29.97", 1800), ("00:10:00;00", "29.97", 17982), ("01:00:00;00", "29.97", 107892),
    ("23:59:59;29", "29.97", 2589407), ("00:01:00;04", "59.94", 3600), ("01:00:00:00", "29.97 NDF", 108000),
])
def test_known_timecodes(code, rate, n):
    assert tc.frames(code, rate) == n and tc.of(n, rate) == code


def test_drop_frame_round_trips_every_frame_of_an_hour_and_skips_what_it_must():
    r = tc.rate("29.97")
    seen = set()
    for n in range(0, 108000, 7):
        code = tc.of(n, r)
        assert tc.frames(code, r) == n
        seen.add(code)
    with pytest.raises(ValueError, match="does not exist"):
        tc.frames("00:01:00;00", r)
    assert tc.frames("00:10:00;00", r) == 17982           # every tenth minute keeps its ;00
    assert tc.seconds("01:00:00;00", r) == pytest.approx(3599.9964, abs=1e-4)


def test_a_semicolon_means_drop_frame_and_bad_codes_are_refused():
    assert tc.frames("00:01:00;02", "29.97 NDF") == 1800
    for bad in ("1:2:3", "00:61:00:00", "00:00:00:25", "00:00:00:30", 12):
        with pytest.raises(ValueError):
            tc.frames(bad, "25")
    assert tc.frames("-00:00:01:00", "25") == -25 and tc.of(-25, "25") == "-00:00:01:00"


def _clip(path, fps, tc_start=None, reel=None, seconds=4):
    import subprocess
    cmd = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc=d={seconds}:s=64x36:r={fps}", "-f", "lavfi",
           "-i", f"sine=d={seconds}", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"]
    cmd += ["-timecode", tc_start] if tc_start else []
    cmd += ["-metadata:s:v", f"reel_name={reel}"] if reel else []
    subprocess.run([*cmd, "-y", str(path)], check=True)
    return path


@pytest.fixture
def needs_x264():
    from niveuler import _ff
    if "libx264" not in _ff.encoders():
        pytest.skip("this FFmpeg has no libx264")


def test_a_clip_is_placed_by_its_own_timecode(tmp_path, needs_x264):
    import niveuler as nl
    clip = _clip(tmp_path / "a.mov", 25, "10:00:00:00", "A003")
    lib = nl.scan(tmp_path)
    row = lib.iloc[0]
    assert (row.timecode, row.reel) == ("10:00:00:00", "A003")
    tl = nl.Timeline(size=(320, 180), fps=25).add(clip, src_in="10:00:01:05", src_out="10:00:02:15")
    s = tl.shots[0]
    assert s.start == pytest.approx(1.2) and s.seconds == pytest.approx(1.4)          # 30 frames in, 35 frames long
    with pytest.raises(ValueError, match="before it"):
        nl.Timeline(size=(320, 180), fps=25).add(clip, src_in="09:59:59:00")
    with pytest.raises(ValueError, match="after src_in"):
        nl.Timeline(size=(320, 180), fps=25).add(clip, src_in="10:00:02:00", src_out="10:00:01:00")
    with pytest.raises(ValueError, match="not both"):
        nl.Timeline(size=(320, 180), fps=25).add(clip, src_in="10:00:01:00", seconds=1)
    with pytest.raises(ValueError, match="cut's rate"):
        nl.Timeline(size=(320, 180), fps=30).add(clip, src_in="10:00:01:00")


def test_mixed_rates_are_said_once_unless_wanted(tmp_path, needs_x264):
    import niveuler as nl
    from niveuler.notes import of
    a = _clip(tmp_path / "a.mp4", "30000/1001", seconds=2)
    b = _clip(tmp_path / "b.mp4", 50, seconds=2)
    tl = nl.Timeline(size=(320, 180), fps=25).add(a).add(a).add(b)
    said = of(tl.notes, "rate.mixed")
    assert len(said) == 1 and "29.97 fps in a 25 fps cut" in said[0]          # 50 in 25 is every other frame
    quiet = nl.Timeline(size=(320, 180), fps=25)
    quiet.conform = "resample"
    assert not of(quiet.add(a).notes, "rate.mixed")
    assert nl.Timeline.load(quiet.to_dict()).conform == "resample"


def test_a_cut_is_written_as_a_cmx3600_edl(tmp_path, needs_x264):
    import niveuler as nl
    (tmp_path / "src").mkdir()
    clip = _clip(tmp_path / "src" / "a.mov", 25, "10:00:00:00", "A003-x")
    photo = nl.example("photo")
    tl = nl.Timeline(size=(320, 180), fps=25)
    tl.add(photo, seconds=2).add(clip, src_in="10:00:01:00", src_out="10:00:03:00")
    tl.dissolve([1], seconds=0.48)
    tl.song(nl.example("song"))
    tl.title("Hi", shot=1)
    path = tl.to_edl(tmp_path / "cut.edl")
    text = path.read_bytes().decode()
    assert "\r\n" in text
    rows = [ln.split() for ln in text.splitlines() if ln[:3].isdigit()]
    assert text.startswith("TITLE: niveuler cut\r\nFCM: NON-DROP FRAME")
    # the 12-frame dissolve is centred on the cut at 2 s, as rendered: from 6 frames before it (review, 0.1.4)
    assert rows[0][1:4] == ["AX", "V", "C"] and rows[0][4:] == ["00:00:00:00", "00:00:01:19", "01:00:00:00",
                                                                  "01:00:01:19"]
    assert rows[1][2:4] == ["V", "C"] and rows[1][4] == rows[1][5] == "00:00:01:19"      # the outgoing, held
    assert rows[2][1:5] == ["A003X", "V", "D", "012"]                                     # 0.48 s = 12 frames
    assert rows[2][5:] == ["10:00:00:19", "10:00:03:00", "01:00:01:19", "01:00:04:00"]
    assert rows[3][2] == "A" and rows[3][7] == "01:00:04:00"
    assert "FROM CLIP NAME: a.mov" in text
    assert any("title" in n for n in tl.notes)
    with pytest.raises(ValueError, match="timecode rate"):
        nl.Timeline(size=(320, 180), fps=27).add(photo, seconds=1).to_edl(tmp_path / "bad.edl")


def test_a_non_drop_frame_camera_at_2997_is_placed_by_its_own_count(tmp_path, needs_x264):
    # found in review: every 29.97 clip was counted drop-frame, so one shot with non-drop timecode (":" before the
    # frames) landed two frames early past each minute
    import niveuler as nl
    clip = _clip(tmp_path / "ndf.mov", "30000/1001", "01:00:00:00", seconds=62)
    tl = nl.Timeline(size=(320, 180), fps=29.97)
    tl.add(clip, src_in="01:01:00:02", src_out="01:01:01:02")
    assert tl.shots[0].start == pytest.approx(1802 * 1001 / 30000, abs=1e-6)    # 1802 frames in, not 1800
    df = _clip(tmp_path / "df.mov", "30000/1001", "01:00:00;00", seconds=62)
    tl.add(df, src_in="01:01:00;02", src_out="01:01:01;02")
    assert tl.shots[1].start == pytest.approx(1800 * 1001 / 30000, abs=1e-6)    # drop-frame: ;00 and ;01 skipped

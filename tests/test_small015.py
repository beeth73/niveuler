# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Small items of 0.1.5: the vow (#9), openers (#17), kuleshov (#12) and photographs by year (#19).
None of these needs media: the files are empty stand-ins and the timelines are put together by hand."""
import pytest

import niveuler as nl
from niveuler._pipeline import openers
from niveuler._proposals import kuleshov
from niveuler.integrations import parse_hardware_encoders
from niveuler.timeline import Shot


def _cut(*seconds):
    tl = nl.Timeline(size=(320, 180))
    tl.shots = [Shot(source=f"{chr(97 + i)}.jpg", seconds=s, still=True) for i, s in enumerate(seconds)]
    return tl


def test_a_vow_says_where_it_was_broken_and_keeps_the_reason():
    tl = _cut(5.0, 2.0, 6.0)
    tl.dissolves = {1: 0.5}
    v = nl.vow("No shot  under 4 s", "no dissolves", "no titles")
    assert v.rules == ["no shot under 4 s", "no dissolves", "no titles"]
    check = v.check(tl, reasons={"no dissolves": "night passes"})
    assert not check.kept
    assert [r["kept"] for r in check.rows] == [False, False, True]
    assert check.rows[0]["found"] == "shot 2" and "night passes" in str(check) and "no reason given" in str(check)
    assert nl.vow("no shot over 6 s", "no layers", "no music", "no speed changes").check(tl).kept


def test_a_vow_refuses_what_it_cannot_check(tmp_path):
    with pytest.raises(ValueError, match="cannot check"):
        nl.vow("no boring shots")
    with pytest.raises(ValueError, match="not in the vow"):
        nl.vow("no titles").check(_cut(1.0), reasons={"no music": "x"})
    p = nl.vow("no grade").save(tmp_path / "vow.json")
    assert type(nl.vow("no grade")).load(p).rules == ["no grade"]


def test_openers_move_one_shot_to_the_front_of_a_copy():
    tl = _cut(1.0, 2.0, 3.0)
    tried = openers(tl, [3, 1])
    assert [s.seconds for s in tried[3].shots] == [3.0, 1.0, 2.0]
    assert [s.seconds for s in tried[1].shots] == [s.seconds for s in tl.shots] == [1.0, 2.0, 3.0]
    with pytest.raises(ValueError, match="no shot 4"):
        openers(tl, [4])


def test_photographs_are_ordered_by_the_year_in_their_captions(tmp_path):
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        (tmp_path / name).write_bytes(b"")
    photos = [tmp_path / n for n in ("a.jpg", "b.jpg", "c.jpg")]
    out = nl.archive.by_year(photos, {"a.jpg": "The harbour, about 1952", "c.jpg": "Wedding, 12.5.1931"})
    assert [p[-5:] for p in out.path] == ["c.jpg", "a.jpg", "b.jpg"]
    assert list(out.year[:2]) == [1931, 1952] and out.dated_by[2] == ""


def test_kuleshov_puts_one_shot_beside_each_neighbour():
    tl = _cut(1.0, 2.0, 3.0, 4.0)
    after = kuleshov(tl, 2, [1, 3, 4])
    assert {n: [s.seconds for s in v.shots] for n, v in after.items()} == \
        {1: [1.0, 2.0, 3.0, 4.0], 3: [1.0, 3.0, 2.0, 4.0], 4: [1.0, 3.0, 4.0, 2.0]}
    before = kuleshov(tl, 3, [1, 4], first=True)
    assert [s.seconds for s in before[1].shots] == [3.0, 1.0, 2.0, 4.0]
    assert [s.seconds for s in before[4].shots] == [1.0, 2.0, 3.0, 4.0]
    assert [s.seconds for s in tl.shots] == [1.0, 2.0, 3.0, 4.0]
    with pytest.raises(ValueError, match="its own neighbour"):
        kuleshov(tl, 2, [2])


ENCODERS = """Encoders:
 V..... = Video
 ------
 V....D libx264              libx264 H.264 (codec h264)
 V....D h264_nvenc           NVIDIA NVENC H.264 encoder (codec h264)
 V....D h264_videotoolbox    VideoToolbox H.264 Encoder (codec h264)
 V....D hevc_vaapi           H.265/HEVC (VAAPI) (codec hevc)
 A....D aac_at               aac (AudioToolbox) (codec aac)
"""


def test_hardware_encoders_are_read_from_ffmpeg_s_list():
    found = {h["api"]: h for h in parse_hardware_encoders(ENCODERS)}
    assert list(found) == ["videotoolbox", "nvenc", "vaapi"]
    assert found["nvenc"]["encoders"] == ["h264_nvenc"] and all(not h["used"] for h in found.values())
    without = parse_hardware_encoders(ENCODERS.replace("libx264 ", "libnone "))
    assert without[0]["used"] == ["h264_videotoolbox"]
    assert parse_hardware_encoders("") == []


def test_a_scan_is_dated_by_the_year_in_its_name_not_the_day_it_was_scanned(tmp_path):
    """0.1.5, from the Belle Époque notebook: 'Eiffel Tower ... at night, Paris, 1889.jpg' was dated 2008, the day
    the scanner wrote into it, and a Blériot photograph named '... 1909' got no year at all."""
    from PIL import Image
    scan = tmp_path / "Eiffel Tower at night, Paris, 1889.jpg"
    exif = Image.Exif()
    exif[0x0132] = "2008:05:01 10:00:00"                     # DateTime: when it was scanned
    Image.new("RGB", (8, 8)).save(scan, exif=exif)
    flight = tmp_path / "Départ de Blériot (25 juillet) 1909 - btv1b532397727.jpg"
    phone = tmp_path / "IMG_1987.jpg"                        # a camera's counter, not a year
    for f in (flight, phone):
        Image.new("RGB", (8, 8)).save(f)
    out = nl.archive.by_year([phone, flight, scan], {})
    assert list(out.year[:2]) == [1889, 1909] and list(out.dated_by[:2]) == ["name", "name"]
    assert out.path[2].endswith("IMG_1987.jpg") and out.dated_by[2] != "name"
    caption = nl.archive.by_year([scan], {scan.name: "about 1890"})
    assert caption.year[0] == 1890 and caption.dated_by[0] == "caption"

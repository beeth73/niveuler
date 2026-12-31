# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Masks without a model (0.1.5, #18), on made-up arrays only."""
import numpy as np
import pytest
from PIL import Image

from niveuler import masks


def test_shapes_cover_what_they_say():
    r = masks.shape((40, 20), "rect", box=(10, 5, 30, 15))
    assert r.shape == (20, 40) and r[10, 20] == 1 and r[0, 0] == 0 and r.sum() == pytest.approx(200, abs=1)
    e = masks.shape((100, 100), "ellipse")
    assert e[50, 50] == 1 and e[0, 0] == 0 and e.mean() == pytest.approx(np.pi / 4, abs=0.01)
    p = masks.shape((20, 20), "polygon", points=[(0, 0), (20, 0), (0, 20)])
    assert p[2, 2] == 1 and p[18, 18] == 0
    soft = masks.shape((40, 20), "rect", box=(10, 5, 30, 15), feather=4)
    assert 0 < soft[10, 9] < soft[10, 11] < 1


@pytest.mark.parametrize("kwargs", [{"kind": "star"}, {"kind": "polygon"}, {"box": (5, 5, 5, 9)},
                                    {"feather": -1}, {"feather": float("nan")}])
def test_bad_shapes_are_refused(kwargs):
    with pytest.raises(ValueError):
        masks.shape((10, 10), **kwargs)


def test_keys_select_by_brightness_and_colour():
    grey = np.array([[0, 128, 255]], np.uint8)
    assert masks.luma_key(grey, 0.4, 0.6, soft=0).tolist() == [[0, 1, 0]]
    ramp = masks.luma_key(grey, 0.6, 1.0, soft=0.2)[0]
    assert ramp[0] == 0 and 0 < ramp[1] < 1 and ramp[2] == 1
    rgb = np.array([[[0, 255, 0], [10, 240, 10], [255, 0, 0]]], np.uint8)
    assert masks.colour_key(rgb, "#00ff00", 0.1, soft=0).tolist() == [[1, 1, 0]]
    assert masks.colour_key(rgb, (0, 255, 0), 0.0, soft=0).tolist() == [[1, 0, 0]]
    with pytest.raises(ValueError):
        masks.luma_key(np.array([[2.0]]), 0, 1)


def test_apply_cuts_out_and_composites():
    red = np.zeros((2, 2, 3), np.uint8)
    red[..., 0] = 255
    mask = np.array([[1.0, 0.0], [0.5, 1.0]])
    cut = masks.apply(red, mask)
    assert cut.mode == "RGBA" and cut.getpixel((0, 0)) == (255, 0, 0, 255) and cut.getpixel((1, 0))[3] == 0
    assert masks.apply(red, mask, "#0000ff").getpixel((1, 0)) == (0, 0, 255, 255)
    assert masks.apply(red, mask, Image.new("RGB", (2, 2), "white")).getpixel((0, 1)) == (255, 128, 128, 255)
    with pytest.raises(ValueError):
        masks.apply(red, np.ones((3, 3)))


def test_nearer_levels_move_faster_and_no_edge_shows():
    pic = np.zeros((90, 160, 3), np.uint8)
    got = masks.multiplane([(pic, 1), (pic, 4)], (1600, 900), (80, 0))
    assert [g["layer"] for g in got] == [1, 0]                          # farthest first
    far, near = got
    assert near["dx"] == -80 and far["dx"] == -20 and near["uncovers"] == 60 and far["uncovers"] == 0
    assert near["x"] == (0.525, 0.475) and near["y"] == (0.5, 0.5)
    assert near["scale"] == far["scale"] == pytest.approx(1.05)
    wide = masks.multiplane([(np.zeros((90, 320)), 1)], (1600, 900), (0, 0))
    assert wide[0]["scale"] == 2.0                                      # a wide picture still fills the frame
    with pytest.raises(ValueError):
        masks.multiplane([(pic, 1), (np.zeros((9, 16)), 2)], (1600, 900), (1, 0))
    with pytest.raises(ValueError):
        masks.multiplane([(pic, 0.5)], (1600, 900), (1, 0))


def test_a_card_like_an_odd_sized_still_fits_it_exactly(tmp_path):
    """0.1.5, from the Belle Époque notebook: card(like=photo) rounded 1059x1497 down to even numbers, as video
    needs, so masks.behind refused the title it made for that same photo."""
    from PIL import Image as _Image

    from niveuler import masks, text
    photo = tmp_path / "odd.png"
    _Image.new("RGB", (1059, 1497), (20, 20, 20)).save(photo)
    words = text.card("Ville", like=photo, size=120)
    assert words.size == (1059, 1497)
    picture = _Image.open(photo)
    assert masks.behind(picture, masks.shape(picture.size), words).size == (1059, 1497)

# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Stored reference frames for what niveuler draws on stills (#5), compared by SSIM. The pictures are synthesised
here. To store them again after a change you meant: NIVEULER_STORE_FRAMES=1 python -m pytest tests/<this file>,
then look at them."""
import importlib.util
import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from niveuler import masks

HERE = Path(__file__).parent
STORED = HERE / "reference"
spec = importlib.util.spec_from_file_location("reference_frames", HERE.parent / "scripts" / "reference_frames.py")
reference_frames = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reference_frames)


def _pictures():
    y, x = np.mgrid[0:90, 0:160]
    picture = np.dstack([x * 255 // 159, y * 255 // 89, ((x // 10 + y // 10) % 2) * 200]).astype(np.uint8)
    mask = masks.shape((160, 90), "ellipse", box=(40, 15, 120, 80), feather=6)
    words = np.zeros((90, 160, 4), np.uint8)
    words[35:55, 10:150] = (250, 240, 200, 255)
    return Image.fromarray(picture, "RGB"), mask, Image.fromarray(words, "RGBA")


def _features():
    picture, mask, words = _pictures()
    return {
        "behind": masks.behind(picture, mask, words),
        "blur_background": masks.blur_background(picture, mask, radius=5),
        "grade_apart": masks.grade_apart(picture, mask, background={"saturation": 0.2, "brightness": 0.7}),
        "double_exposure": masks.double_exposure(picture, picture.transpose(Image.Transpose.ROTATE_180), mask),
        "shadow": Image.fromarray(np.rint(masks.shadow_pass(mask, (6, 8), softness=4) * 255).astype(np.uint8), "L"),
    }


@pytest.mark.parametrize("name", ["behind", "blur_background", "grade_apart", "double_exposure", "shadow"])
def test_a_drawn_feature_looks_as_stored(name):
    got = np.asarray(_features()[name].convert("RGB"))
    path = STORED / f"{name}.png"
    if os.environ.get("NIVEULER_STORE_FRAMES"):
        STORED.mkdir(exist_ok=True)
        Image.fromarray(got, "RGB").save(path)
    with Image.open(path) as im:
        score = reference_frames.ssim(np.asarray(im.convert("RGB")), got)
    assert score >= reference_frames.TOLERANCE, f"{name} no longer looks as stored: SSIM {score:.4f}"

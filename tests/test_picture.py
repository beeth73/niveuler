# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import numpy as np
import pytest
from PIL import Image, ImageFilter

import niveuler as nl
from niveuler import picture


def scene(seed=0, h=300, w=400):
    """A natural-ish test image: smooth gradients plus texture, no pure black or white."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w] / max(h, w)
    base = np.stack([0.45 + 0.25 * xx, 0.40 + 0.2 * yy, 0.35 + 0.15 * (1 - xx)], -1)
    base += rng.normal(0, 0.04, base.shape)
    return np.clip(base, 0.05, 0.95).astype(np.float32)


def test_measure_basics():
    m = picture.measure(scene())
    assert 0.3 < m["luma_median"] < 0.7
    assert m["crushed"] == 0 and m["clipped"] == 0
    assert m["saturation"] > 0.02


def test_blur_lowers_sharpness():
    a = (scene() * 255).astype(np.uint8)
    sharp = picture.measure(a)["sharpness"]
    blurred = picture.measure(np.asarray(Image.fromarray(a).filter(ImageFilter.GaussianBlur(3))))["sharpness"]
    assert blurred < sharp / 4


def test_measure_is_resolution_independent():
    a = scene(h=1200, w=1600)
    small = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((800, 600), Image.LANCZOS))
    big = picture.measure(a)
    sm = picture.measure(small)
    assert sm["luma_median"] == pytest.approx(big["luma_median"], abs=0.01)
    assert sm["saturation"] == pytest.approx(big["saturation"], rel=0.05)


def test_drift_accepts_a_gentle_grade():
    a = scene()
    y = picture.luma(a)[..., None]
    gentle = np.clip(y + (a - y) * 1.06, 0, 1)  # +6 % saturation, like the accepted v36 look
    d = picture.drift(a, gentle)
    assert d.ok, str(d)
    assert d.changes["saturation_rel"] == pytest.approx(0.06, abs=0.02)


def test_drift_flags_the_overdone_grade():
    a = scene()
    y = picture.luma(a)[..., None]
    loud = np.clip(y + (a - y) * 1.3, 0, 1)                # +30 % saturation, like the rejected v35 look
    d = picture.drift(a, loud)
    assert not d.ok
    assert any(p.startswith("saturation up") for p in d.problems)
    assert d.changes["saturation_rel"] == pytest.approx(0.30, abs=0.03)


def test_drift_flags_crushed_shadows():
    a = scene()
    dark = np.clip(a * 1.0, 0, 1)
    dark[:60] = 0.0  # a fifth of the frame goes to pure black
    d = picture.drift(a, dark)
    assert any("crushed" in p for p in d.problems)


def test_custom_limits():
    a = scene()
    y = picture.luma(a)[..., None]
    gentle = np.clip(y + (a - y) * 1.06, 0, 1)
    assert not picture.drift(a, gentle, picture.Limits(saturation_rel=0.03)).ok


def test_exif_rotation_is_applied(tmp_path):
    from .conftest import jpeg_with_date
    p = tmp_path / "r.jpg"
    jpeg_with_date(p, w=64, h=48, orientation=6)
    assert picture.load(p).shape[:2] == (64, 48)  # displayed upright: 48 wide, 64 tall


def test_measure_all_adds_columns(media):
    lib = picture.measure_all(nl.scan(media, probe=False)).set_index("path")
    assert lib.at["trip/fort.jpg", "luma_median"] > 0
    assert lib.at["black.png", "crushed"] == 1.0
    assert np.isnan(lib.at["notes.txt", "sharpness"])

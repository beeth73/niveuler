# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The two-reader rule (D12): every public result has a readable str() and a JSON-safe to_dict()."""
import importlib
import json
import pkgutil

import numpy as np
import pandas as pd

import niveuler as nl
from niveuler.result import Result, plain


def all_result_classes():
    for m in pkgutil.iter_modules(nl.__path__):
        if m.name not in ("_blender_effects", "_blender_scene", "_blender_drawing", "_blender_carved",
                          "_blender_stage"):  # in Blender only
            importlib.import_module(f"niveuler.{m.name}")
    seen, todo = set(), [Result]
    while todo:
        for sub in todo.pop().__subclasses__():
            if sub not in seen:
                seen.add(sub)
                todo.append(sub)
    return seen


def test_every_result_class_implements_both_readers():
    classes = all_result_classes()
    assert {c.__name__ for c in classes} >= {"Drift", "Review", "Manifest"}
    for c in classes:
        assert c.__str__ is not Result.__str__, f"{c.__name__} has no __str__ for people"
        assert c._fields is not Result._fields, f"{c.__name__} has no _fields for code"
        assert c.kind != "result", f"{c.__name__} needs its own kind"
        assert c.__doc__, f"{c.__name__} needs a docstring"


def check(r):
    d = r.to_dict()
    json.dumps(d)  # must not raise
    assert d["kind"] == r.kind
    assert str(r).strip()
    assert repr(r).startswith("<")
    return d


def test_drift_two_readers():
    a = np.full((50, 50, 3), 0.5, np.float32)
    a[:, :25, 0] = 0.7
    d = check(nl.picture.drift(a, a))
    assert d["ok"] is True and d["summary"].startswith("looks natural")


def test_manifest_two_readers(media, tmp_path):
    lib = nl.scan(media, probe=False).set_index("path", drop=False)
    m = nl.Manifest("v1")
    m.add_shot(lib.loc["trip/fort.jpg"], at_s=0, out_s=2.0)
    d = check(m)
    assert "summary" not in d  # the saved form stays exactly the file format
    assert "1 picture shots" in str(m)


def test_review_two_readers(tmp_path):
    import shutil

    from .conftest import ffmpeg, needs_ffmpeg  # noqa: F401
    if not shutil.which("ffmpeg"):
        return
    out = tmp_path / "s.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=c=red:size=160x90:rate=25:duration=1", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", str(out))
    d = check(nl.critique.review(out))
    assert d["issues"] == [] and d["ok"] is True


def test_plain_handles_pandas_numpy_and_missing():
    df = pd.DataFrame({"a": [1, None], "t": pd.to_datetime(["2026-01-01", None])})
    out = plain({"df": df, "n": np.int64(3), "f": np.float32(0.5), "na": pd.NA, "nan": float("nan")})
    assert out == {"df": [{"a": 1.0, "t": "2026-01-01T00:00:00"}, {"a": None, "t": None}],
                   "n": 3, "f": 0.5, "na": None, "nan": None}
    json.dumps(out)

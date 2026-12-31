# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""SCC captions (#8): the byte pairs of a caption worked out by hand. No media."""
import pandas as pd
import pytest

import niveuler as nl


def _table(*cues):
    return pd.DataFrame(cues, columns=["start_s", "end_s", "text"])


def _lines(path):
    body = path.read_text(encoding="utf-8").split("\n")
    assert body[0] == "Scenarist_SCC V1.0"
    return [ln for ln in body[1:] if ln]


def test_a_known_caption_byte_for_byte(tmp_path):
    """"Hi" at 1 s to 3 s: row 15, column 15 (indent 12, tab 3), H = c8, i = e9. Nine frames to send, so the
    line starts nine frames before frame 30, where end-of-caption shows it; it is erased at frame 90."""
    out = nl.captions.scc(_table((1.0, 3.0, "Hi")), tmp_path / "a.scc")
    assert not out.notes
    assert _lines(tmp_path / "a.scc") == [
        "00:00:00;21\t94ae 94ae 9420 9420 9476 9476 9723 9723 c8e9 942f 942f",
        "00:00:03;00\t942c 942c"]


def test_a_special_character_is_a_doubled_code_and_odd_letters_are_padded(tmp_path):
    nl.captions.scc(_table((2.0, 4.0, "a\u266a")), tmp_path / "b.scc")
    words = _lines(tmp_path / "b.scc")[0].split("\t")[1].split()
    assert words[-5:] == ["6180", "9137", "9137", "942f", "942f"]
    for w in words:
        assert all(bin(int(w[i:i + 2], 16)).count("1") % 2 for i in (0, 2)), w       # odd parity


def test_drop_frame_time_and_two_captions_back_to_back(tmp_path):
    out = nl.captions.scc(_table((59.0, 60.06, "one"), (60.06, 62.0, "two")), tmp_path / "c.scc")
    text = "\n".join(_lines(tmp_path / "c.scc"))
    assert _lines(tmp_path / "c.scc")[-1] == "00:01:02;00\t942c 942c"          # 62 s in drop-frame
    assert text.count("942c") == 2 and not out.notes      # the first is replaced, only the last is erased


def test_a_caption_at_the_very_start_appears_late_and_says_so(tmp_path):
    out = nl.captions.scc(_table((0.0, 3.0, "hello there")), tmp_path / "d.scc")
    assert out.notes and "late" in out.notes[0]


@pytest.mark.parametrize("words, said", [("\u0928\u092e\u0938\u094d\u0915\u093e\u0930", "CEA-608 has no"),
                                         ("a*b", "CEA-608 has no"), ("x" * 33, "does not fit"),
                                         ("a\nb\nc\nd\ne", "at most 4")])
def test_what_608_cannot_carry_is_refused(tmp_path, words, said):
    with pytest.raises(ValueError, match=said):
        nl.captions.scc(_table((5.0, 8.0, words)), tmp_path / "e.scc")
    assert not (tmp_path / "e.scc").exists()

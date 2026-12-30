# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Mixed Marathi-English transcripts, labelled by script (0.1.5, #15). No whisper.cpp is needed for this."""
import pandas as pd

from niveuler import speech


def test_each_segment_gets_its_script_and_the_named_language():
    segs = pd.DataFrame({"start_s": [0.0, 1.0, 2.0, 3.0], "end_s": [1.0, 2.0, 3.0, 4.0],
                         "text": [" आज", " camera", " आज camera", " 2026"]})
    got = speech.by_script(segs)
    assert list(got.script) == ["devanagari", "latin", "mixed", ""]
    assert list(got.language) == ["mr", "en", "mixed", ""]
    assert "script" not in segs                                             # the transcript is left as it was
    assert list(speech.by_script(segs, devanagari="hi").language)[0] == "hi"

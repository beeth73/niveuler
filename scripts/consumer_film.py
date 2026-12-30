# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""A short film made with the names docs/project/API.md marks stable, and nothing else. Run by consumer_test.py
inside an environment that has only the built wheel."""
from pathlib import Path

import niveuler as nl

assert "site-packages" in Path(nl.__file__).parts, f"imported the source tree, not the wheel: {nl.__file__}"

nl.set_theme("youtube")
folder = nl.example("folder")
lib = nl.scan(folder)                                                # media table
assert len(lib.nl.photos) == 2 and len(lib.nl.videos) == 1 and len(lib.nl.sounds) == 1
assert nl.plan.protected(), "a scanned folder is protected"

tl = lib.nl.timeline(song=nl.example("song"), seconds=2)             # making a cut
tl.title("Consumer", shot=1)
tl.snap("beat")
tl.dissolve([1], seconds=0.4)
assert tl.cuts() and tl.duration > 0
print(tl.review())
tl.save("cut.json")
again = nl.Timeline.load("cut.json")
assert again.duration == tl.duration
again.to_otio("cut.otio")
again.plan("cut.mp4").apply()
print(again.check("cut.mp4"))                                        # judging
print(nl.critique.review("cut.mp4"))
photo = nl.example("photo")
assert nl.picture.measure(photo)
nl.picture.drift(photo, photo)
nl.look(lib[lib.kind == "photo"]).save("sheet.png")

by_hand = nl.Timeline(size=(320, 180), fps=25).add(photo, seconds=1).song(nl.example("song"))
by_hand.plan("by-hand.mp4").apply()

nl.title(nl.example("clip"), "A title").apply()                      # one-liners
try:                                                                 # safety: never among originals
    tl.save(Path(folder) / "cut.json")
except nl.plan.PlanRefused:
    pass
else:
    raise AssertionError("a save among originals was not refused")

record = tl.manifest("cut.mp4")                                      # records
record.save("manifest.json")
assert not Path(folder, "cut.json").exists()
for made in ("cut.json", "cut.otio", "cut.mp4", "by-hand.mp4", "sheet.png", "manifest.json"):
    assert Path(made).stat().st_size > 0, made
print("consumer_film.py: done")

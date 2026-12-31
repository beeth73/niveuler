# Dailies

`nl.dailies` makes one quick film for each shooting day and scene, so a day's takes can be watched in one go. It
reads the day and scene from the names of the files and folders (`day 2`, `2026-05-02`, `scene 12`, `sc12A`).

```python
import shutil
from pathlib import Path

import niveuler as nl

rushes = Path("rushes")
rushes.mkdir()
for name in ("day1_scene2_take1", "day1_scene2_take2", "day2_scene3_take1"):
    shutil.copy(nl.example("clip"), rushes / f"{name}.mp4")

plan = nl.dailies(sorted(rushes.iterdir()), "dailies", size=(640, 360))
print(plan)                                   # nothing is rendered until the plan is applied
plan.apply()
```

This writes `dailies/dailies_day-1_scene-2.mp4` and `dailies/dailies_day-2_scene-3.mp4`, each take whole and in
natural order, as draft renders.

Limits: nothing inside a file is read to group it, so a camera's own numbering gives `day-unknown` and
`scene-unknown` rather than a guess. Files that are not video are left out and counted in the plan's notes. The
films are drafts for watching, not for delivery.

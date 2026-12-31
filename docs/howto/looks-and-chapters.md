# A look that holds, and chapters

`tl.look_state` puts one look (a `.cube` file) over a run of shots, the way a lighting state holds across a scene.
`fade` is the count in seconds over which the first shot of the run comes into it. A cue of kind `"chapter"` is
written into the delivered file as a chapter marker.

```python
from pathlib import Path

import niveuler as nl

# a small warm look, written here so the example needs no file of yours
rows = [f"{r} {g * 0.95} {b * 0.8}" for b in (0, 1) for g in (0, 1) for r in (0, 1)]
Path("warm.cube").write_text("LUT_3D_SIZE 2\n" + "\n".join(rows) + "\n")

tl = nl.Timeline(size=(640, 360)).song(nl.example("song"))
tl.add(nl.example("photo"), seconds=4).add(nl.example("portrait"), seconds=4).add(nl.example("photo"), seconds=4)
tl.look_state("warm.cube", (2, 3), fade=1.5)  # shot 2 fades into the look over 1.5 s; shot 3 keeps it
tl.cue("Arrival", on="shot 1", kind="chapter")
tl.cue("Evening", on="shot 2", kind="chapter")
tl.plan("film.mp4").apply()
```

Limits:

- `look_state` sets each shot's own look, so a later `look_state` over the same shot replaces it.
- `fade` is at most the length of the first shot of the run.
- Chapters are written into `.mp4`, `.m4v`, `.mov` and `.mkv`. A chapter whose anchor is no longer in the cut is
  left out. If the first chapter starts after 0, one is added at 0 so that players number them as written.

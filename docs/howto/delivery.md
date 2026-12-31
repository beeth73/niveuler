# A delivery, with a leader

`tl.deliver` makes one plan for what usually goes out together: the film, a textless version (no titles, no
captions) and `qc.json`, the review of the finished film. `leader=True` adds a second copy of the film with colour
bars and a line-up tone, a slate and black in front of it, and black after it.

```python
import niveuler as nl

tl = nl.Timeline(size=(640, 360)).song(nl.example("song"))
tl.add(nl.example("photo"), seconds=4).add(nl.example("portrait"), seconds=4)
tl.title("Hamlet, act one", seconds=2)

plan = tl.deliver("out", name="hamlet", leader=True, bars=5.0, tone_db=-18.0,
                  slate={"title": "Hamlet", "version": "v3"})
print(plan)                                   # what will be written, before anything is
plan.apply()
```

This writes, in `out/`:

- `hamlet.mp4`: the film.
- `hamlet-textless.mp4`: the same cut without titles or captions.
- `hamlet-leader.mp4`: bars and tone, slate, black, the film, black.
- `qc.json`: whether the review passed, the loudness, each issue with its basis, and for the leader the tone
  level asked for and the level measured in the written file.

Limits: the bars, tone level and lengths are settings you choose. No broadcaster's or festival's specification is
claimed or checked: read the one you were given and set them from it.

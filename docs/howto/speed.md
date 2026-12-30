# Speed and freeze frames

`tl.speed` plays a shot faster or slower and keeps its length in the film, so a faster shot shows more of the clip.
`tl.freeze` holds one frame and then lets the shot run on.

```python
import niveuler as nl

clip = nl.example("clip")
tl = nl.Timeline(size=(640, 360)).add(clip, seconds=2).add(clip, start=3.0, seconds=2)
tl.speed(1, 2.0)                              # four seconds of the clip in two
tl.speed(2, 0.5, reverse=True)                # half speed, backwards
tl.freeze(2, at=1.0, seconds=1.0)             # the film grows by a second
tl.plan("speeds.mp4").apply()
```

A shot played at another speed or backwards is muted, with a note, rather than shifted in pitch. A shot marked
`voice=True` is someone's performance and is refused unless you pass `performance=True`. Ramps are not there yet.

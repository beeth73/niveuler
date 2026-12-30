# Sound that leads, and chosen silence

In a J cut we hear the next scene before we see it. `tl.prelap()` proposes where one could go, and changes nothing
until you name a shot. `tl.cut_sound` takes the sound away on purpose.

```python
import niveuler as nl

clip = nl.example("clip")
tl = nl.Timeline(size=(640, 360)).add(clip, seconds=3).add(clip, start=2.0, seconds=3).song(nl.example("song"))
print(tl.prelap())                            # what could lead, and why
tl.prelap(2, seconds=0.5)                     # shot 2 is heard half a second early
tl.cut_sound(before=2, frames=4)              # four frames of quiet before shot 2
tl.cut_sound(at=4.0, seconds=1.0, to="room tone")   # the song goes; the clip's own sound stays, low
tl.plan("film.mp4").apply()
```

A clip can only lead by as much footage as it has before the point where the shot starts.

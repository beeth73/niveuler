# Holds and reveals

A still moment can be the point. A declared hold keeps its reason with the shot, and the review leaves a frozen
picture inside it alone.

```python
import niveuler as nl

photo, portrait, clip = nl.example("photo"), nl.example("portrait"), nl.example("clip")
tl = nl.Timeline(size=(640, 360)).add(photo, seconds=2).add(portrait, seconds=2).add(clip, seconds=2)
tl.hold(2, koma=75, why="time to read the face")       # koma are frames: three seconds at 25 fps
tl.plan("held.mp4").apply()

page = nl.Timeline(size=(640, 360)).add(photo, seconds=2).add(portrait, seconds=2).add(photo, seconds=2)
page.reveal(3)                                # shots 1 and 2 quicken, and shot 3 holds for the time saved
print([shot.seconds for shot in page.shots])
```

`tl.hold(shot, until="spent")` holds a clip until its movement and sound die down, and `tl.breathe()` does that for
every clip.

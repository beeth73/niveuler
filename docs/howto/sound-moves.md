# A drone, a solo, a bar dropped, sound that trails

Four moves on the sound of a cut. None of them uses a model.

```python
import niveuler as nl

clip = nl.example("clip")
tl = nl.Timeline(size=(640, 360)).add(clip, seconds=3).add(clip, start=2.0, seconds=3).song(nl.example("song"))

tl.drone(before=2, seconds=2.0)               # rises for 2 s and stops dead on shot 2's first frame
tl.solo("clips", at=4.0, seconds=1.0)         # every track but the clips' own sound drops 18 dB
print(tl.postlap())                           # which clips' sound could run on, and why; changes nothing
tl.postlap(1, seconds=0.5)                    # shot 1 is heard half a second into shot 2
tl.drop_bar(2)                                # bar 2 of the song is left out
tl.plan("film.mp4").apply()
```

- `drone(before, seconds)`: a tone at `hz` (55) climbing `rise` (7) semitones, made on this machine, so it needs
  no licence. `cut=False` lets it ring on. It needs at least half a second of film before the shot.
- `solo(keep, at, seconds, by_db=-18)`: ducks, it does not mute. Volume automation around the span is kept.
  This is not a track's `solo=` switch, which silences the others for the whole cut.
- `drop_bar(bar)` and `repeat_bar(bar)`: the bars are those the song analysis finds, so listen to the join. They
  work on a cut with a single song.
- `postlap(shot, seconds)`: a clip can only trail by as much footage as it has after its out point.

# Building a cut

A *timeline* is an edit as data: shots in order, how long each lasts, a song, titles and dissolves. Nothing is
rendered while you build it, so it is cheap to change, print and review.

## From a table

`lib.nl.timeline(...)` turns the rows of a table into a timeline, in table order unless told otherwise:

```python
import niveuler as nl

lib = nl.scan(nl.example("folder"))
tl = lib.nl.timeline(song=nl.example("song"), seconds=2)
print(tl)
```

Each shot lasts about `seconds`, then every cut is moved to the nearest beat of the song (`snap="beat"`, the
default; `"bar"` and `"phrase"` move them further, `None` leaves them alone). Photos are shown as stills; clips
start at their beginning and never run past their end.

Useful arguments:

| Argument | What it does |
|---|---|
| `song_start=31` | start the song 31 seconds in |
| `order="mix"` | alternate stills and clips, rather than keeping table order |
| `pace=True` | longer holds where the song is quiet, quicker cuts where it is loud and busy |
| `best=True` | cut each clip at its best-scored moment, not its start |
| `pick=12` | keep only the 12 best-scored shots |
| `day_breaks=True` | a dissolve where the date taken changes |

## By hand

A `Timeline` can be built shot by shot. `add` takes a photo or a stretch of a clip; `song` sets the music:

```python
tl = nl.Timeline(size=(1280, 720))
tl.song(nl.example("song"), start=0)
tl.add(nl.example("photo"), seconds=2)
tl.add(nl.example("clip"), start=1.0, seconds=2)
tl.add(nl.example("portrait"), seconds=2)
tl.snap("beat")
print(tl.cuts())                       # where the cuts fall, in seconds
print(round(tl.duration, 2))
```

Mark a clip whose own sound is the point, someone speaking, with `voice=True`: it plays at full level and the
song dips under it.

## Dissolves

`tl.dissolve(on="phrase")` softens the cuts that fall where the song's phrases change into cross-dissolves; the
others stay hard. `tl.dissolve([2])` dissolves cut 2 (between shots 2 and 3). The beat and the film's length do
not change.

```python
tl.dissolve([1], seconds=0.5)
```

## Titles

`tl.title(words, ...)` puts words on screen in the house style. With `shot=n` the title belongs to that shot and
moves with it if the cuts move; a title that runs across a cut reads as a mistake, so niveuler keeps it inside.

```python
tl.title("Summer", shot=1)
tl.title("and after", at=0.5, seconds=1.2, shot=3)
```

Any language and script works, including emoji, as long as the fonts and text shaping are on the machine; when
they are not, the title is refused rather than drawn wrong ([Titles and the look](titles-and-look.md)).

## Saving and loading

A timeline is plain JSON, so it can be saved, compared in version control, and loaded again:

```python
tl.save("cut.json", overwrite=True)
again = nl.Timeline.load("cut.json")
print(again.duration == tl.duration)
```

`tl.to_otio("cut.otio")` writes the same cut as OpenTimelineIO, for DaVinci Resolve and other editors (no extra
package; not yet tried inside Resolve).

## Rendering

`tl.plan(path)` says what rendering would do: the output, the size, the time it should take, and anything it would
refuse. `apply()` does it.

```python
p = tl.plan("hand.mp4")
print(p)
p.apply()
```

The pictures are fitted to the frame (the theme's `fit`: `contain`, `cover` or `blur`), joined in FFmpeg, the
sound mixed in numpy at the theme's loudness, and the film encoded. Long cuts render in lossless pieces first, so
the picture is still encoded lossily only once. Lossy sound whose peaks come out over the ceiling is encoded again
from the lossless mix.

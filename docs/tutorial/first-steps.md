# First steps

## Importing niveuler

niveuler is always imported under a short name, as pandas is imported as `pd`:

```python
import niveuler as nl
print(nl.__version__)
```

## Asking what it can do

`nl.help()` shows a map of niveuler in a dozen lines, one per topic (in a notebook or the Python prompt; `print(nl.help())` in a script). `nl.help("cut")` opens a topic, with an
example and the calls that belong to it, and `nl.help(nl.Timeline.title)` shows one call. Names are matched
loosely, so `nl.help("subtitles")` finds the titles topic.

```python
nl.help()
nl.help("sound")
```

The same map is in a terminal as `niveuler help`, and `niveuler doctor` lists the outside programs this machine
has (FFmpeg, text shaping, whisper.cpp, Blender) and what each one adds.

## Sample media

`nl.example(name)` returns the path of a sample file, making it the first time it is asked for. The names are
`"clip"` (a 6-second video with sound), `"song"` (a 16-second song with a clear beat), `"photo"`, `"portrait"`
(an upright photo) and `"folder"` (a folder holding all four).

```python
clip = nl.example("clip")
song = nl.example("song")
print(clip.name, song.name)
```

The samples are drawn by code, not downloaded, so they are identical on every machine and carry no licence
questions.

## A whole film in five lines

```python
lib = nl.scan(nl.example("folder"))                   # the folder, as a table
tl = lib.nl.timeline(song=nl.example("song"), seconds=2)
tl.title("My Year", shot=1)
tl.plan("first.mp4").apply()                          # rendered, with one encode
print(tl.check("first.mp4"))                          # the finished file, measured
```

That is the whole of niveuler in miniature: a folder becomes a table, the table becomes a timeline, the timeline
is planned and then rendered, and the result is checked. The next chapters take each step in turn.

## Results speak twice

Everything niveuler returns can be read in two ways. `print(result)` gives words for a person. `result.to_dict()`
gives plain data for code, and `result.to_json()` the same as JSON. A timeline, a review, a plan, a song map and a
mix all work this way.

```python
review = tl.check("first.mp4")
print(review.ok)                                       # True when nothing is wrong
print(sorted(review.to_dict()))
```

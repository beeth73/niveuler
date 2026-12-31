# Cues and the prompt book

A cue is tied to something in the film (a shot, a bar or beat of the song, a caption's word) rather than to a time,
so it moves when the edit does.

```python
import niveuler as nl

tl = nl.Timeline(size=(640, 360)).song(nl.example("song"))
tl.add(nl.example("photo"), seconds=4).add(nl.example("portrait"), seconds=4)
tl.cue("lights up", on="shot 1")
tl.cue("turn", on="shot 2", frames=-12)       # twelve frames before shot 2
tl.cue("part two", on="shot 2", kind="chapter")
print(tl.cue_sheet().to_string())             # each cue numbered, with its standby
print(tl.cue_sheet(kind="music").to_string()) # each song: in, out, length, licence
```

A cue whose shot or word has gone stays on the sheet and says so. Chapter cues are written into the delivered file
as chapter markers (see [looks and chapters](looks-and-chapters.md)).

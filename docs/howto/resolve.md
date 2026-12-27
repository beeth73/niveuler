# Finishing a cut in DaVinci Resolve

niveuler can hand a cut to an editor as OpenTimelineIO, which DaVinci Resolve, Premiere Pro and Final Cut Pro (with
a converter) open as a timeline pointing at your original files.

## Export

It needs the `opentimelineio` package (`pip install opentimelineio`).

```{code-block} python
import niveuler as nl

lib = nl.scan("~/Movies/MyYear/media")
tl = lib.nl.timeline(song="~/Music/song.mp3", seconds=2)
tl.title("My Year", shot=1)
tl.to_otio("my-year.otio")
```

From a terminal, `niveuler cut ... --otio` writes it beside the film.

## Import in Resolve

In Resolve: File, Import, Timeline, and choose the `.otio` file. The shots point at the original files, so nothing
is re-encoded before grading. The timeline has the shots on V1, each title as a transparent title-card picture on
a track above (titles that overlap get a track each, so every one keeps its time), and the song on A1.

## Coming back

A timeline saved with `tl.save("cut.json")` stays the record of the cut; re-export it whenever it changes.

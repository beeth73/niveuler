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

Export the edited timeline from Resolve as OpenTimelineIO (File, Export, Timeline, `.otio`) and read it back:

```{code-block} python
tl = nl.Timeline.from_otio("from-resolve.otio")
print(tl.notes)                     # what it could not carry
print(nl.Timeline.load("cut.json").diff(tl))   # what the edit in Resolve changed
```

These come back:
- V1's clips, as shots;
- its dissolves;
- the first audio track's one clip, as the song;
- niveuler's own title tracks, as titles.

A cut that comes back unchanged loads whole from the record niveuler wrote into it. Anything else is named in a
note, never dropped quietly:
- gaps, which are closed up, since a niveuler cut runs shot to shot;
- other transitions, which become dissolves;
- speed changes and other clip effects;
- markers;
- offline clips;
- other tracks.

A timeline saved with `tl.save("cut.json")` stays the record of the cut.

## An edit decision list

For an online suite or an archive, `tl.to_edl("cut.edl")` writes the cut as a CMX3600 EDL. Each shot is an event
with its reel and its source in and out in the clip's own timecode. The programme starts at 01:00:00:00, and
dissolves and the song are events too. Titles, sound effects and narration are named in a note, since an EDL
holds cuts only.


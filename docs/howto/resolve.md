# Finishing a cut in DaVinci Resolve

niveuler can hand a cut to an editor as OpenTimelineIO, which DaVinci Resolve, Premiere Pro and Final Cut Pro (with
a converter) read as a timeline pointing at your original files. niveuler's tests write the file and read it back;
an import has not been tried inside any of these editors yet, so check the result there.

## Export

niveuler writes and reads the OTIO JSON itself, so no extra package is needed.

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
is re-encoded before grading. The timeline has:
- the shots on V1;
- picture layers on tracks above, one each;
- each title as a transparent title-card picture on a track above those (titles that overlap get a track each, so
  every one keeps its time);
- the song on A1, and any further songs on tracks of their own;
- the shots' own sound on tracks below, where the render plays it. A J or L cut starts that sound before its picture
  or runs it on under the next shot, and sounds that overlap get a track each, as they overlap in the film;
- a timeline marker where each sound effect hits and each narration starts, named for its file.

An OTIO file carries no levels, fades or colour. The grade goes beside it as a `.cube`, and each part the file
cannot hold is a note of kind `otio.left_out`, with `what` naming the part (the grade, sound levels, the sound
effects themselves, captions). A niveuler cut has no speed changes: every shot plays at its own speed, so there is
no time warp to write.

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
- niveuler's own title tracks, as titles;
- a sound clip in sync with a shot, as that shot's own sound. Where it starts before or runs past the picture, that
  becomes a J or L cut, so a picture trimmed apart from its sound in Resolve comes back as one;
- niveuler's own markers, as the sound effects and narration they stand for, at the markers' times (a note asks you
  to check they still land where the edit wants them).

A cut that comes back unchanged loads whole from the record niveuler wrote into it. Anything else is named in a
note, never dropped quietly:
- gaps, which are closed up, since a niveuler cut runs shot to shot;
- other transitions, which become dissolves;
- speed changes and other clip effects;
- other markers;
- offline clips;
- other tracks.

A timeline saved with `tl.save("cut.json")` stays the record of the cut.

## An edit decision list

For an online suite or an archive, `tl.to_edl("cut.edl")` writes the cut as a CMX3600 EDL. Each shot is an event
with its reel and its source in and out in the clip's own timecode. The programme starts at 01:00:00:00, and
dissolves and the song are events too.

The shots' own sound is on A2. Where the cut has a J or L cut, the sound is cut a few frames before or after the
picture: a split edit. One track cannot hold two sounds at once, so where the render overlaps them, the EDL cuts
from one to the other, and a note (kind `edl.split`) names each place. Titles, sound effects and narration are
locators (`* LOC:` lines) at their times, since an EDL holds cuts only, and a note says so.

## Handles

An online conform or a media consolidation needs a few frames either side of each shot, so a trim or a dissolve
there has picture to use. Ask for them in frames:

```{code-block} python
tl.to_edl("pull.edl", handles=12)
tl.to_otio("cut.otio", handles=12)
```

In the EDL each shot's source in and out widen by up to 12 frames, as far as its clip has them; stills have none.
The record times stay as they are, so source and record no longer match in length. That makes it a list for
pulling media, not for conforming the cut: its header says so, and so does a note. Conform from an EDL written
without handles.

OTIO has no place for handles that leaves the cut alone, since widening a clip would move every shot after it. So
each clip's metadata holds them (`niveuler_handles`: how many frames before and after, and the wider range), for a
conform or consolidation script to read. Resolve's own Media Management takes its handles as a setting.

Either way, a note (kind `edl.handles_short` or `otio.handles_short`) names each shot whose clip runs out before
the handles asked.


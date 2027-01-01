# Change a cut

A first cut is only a draft. These verbs change it the way an editor would, and everything on the cut follows:
- a title pinned to a shot goes where the shot goes;
- sound effects, narration and volume keyframes stay on the picture they sat on;
- a dissolve stays between the same two shots.

Whatever sat on picture you take out is dropped, and a note names it.

```python
import niveuler as nl

lib = nl.scan(nl.example("folder"))
tl = lib.nl.timeline(song=nl.example("song"), seconds=2)
tl.title("Hello", shot=2)
before = tl.copy()                       # keep the draft to compare with

tl.trim(1, tail=0.4)                     # 0.4 s off the end of shot 1
tl.move(3, to=1)                         # shot 3 opens the film
tl.split(2, at=0.8)                      # shot 2 in two, 0.8 s in

print(before.diff(tl))                   # what changed, shot by shot
print(tl.notes)                          # what an edit had to drop, and a song no longer on its beats
```

Shots are counted from 1, as titles count them. Each verb returns the timeline, so edits chain:

| Verb | What it does |
|---|---|
| `tl.remove(4)` or `tl.remove(2, 7)` | takes shots out; the rest close up |
| `tl.move(9, to=2)` | moves a shot to another place |
| `tl.swap(3, 8)` | swaps two shots |
| `tl.trim(7, head=0.3, tail=0.5)` | tightens a shot; a negative head or tail opens it, as far as the clip has picture |
| `tl.trim(1, seconds=3)` | sets a shot's length |
| `tl.split(5, at=1.2)` | cuts a shot in two |
| `tl.replace(8, "cliff.mp4", start=12)` | puts another picture in a shot's place, the same length |
| `tl.insert("wave.jpg", before=3, seconds=2)` | adds a shot |

After an edit, a cut that was snapped to the song's beats is no longer on them. The note says so, and
`tl.snap()` puts the cuts back.

`tl.diff(other)` matches shots by an id each keeps through every edit. So a moved shot reads as moved, not
as one removed and another added. `.table` is the same as a DataFrame, and `to_dict()` is for agents. Every
edit is also kept in `tl.edits`, which a saved timeline keeps too.

## Versions

`tl.save_version(folder, "trip")` saves the cut as `trip_v001_<date>.json`, then `v002` and on. Each version
records the one it came from, and nothing earlier is ever overwritten:

```python
import tempfile

cuts = tempfile.mkdtemp()
tl.save_version(cuts, "trip")
tl.trim(2, tail=0.3).save_version(cuts)                   # trip_v002, its parent trip_v001

print(nl.Timeline.versions(cuts))                         # every version and where it came from
print(nl.Timeline.version(cuts, "trip", 1).diff(tl))      # what changed since the first
```

## Cut speech by its words

For an interview or a talk, cut on the transcript, not the waveform. `nl.speech.transcribe(clip, words=True)`
gives one row per word, numbered from 0. `tl.cut_words` keeps the runs you name, each as a shot whose sound is
the voice:

```{code-block} python
t = nl.speech.transcribe("interview.mp4", words=True)    # local whisper.cpp; nothing leaves the machine
print(t.segments.head(20))                                # word numbers, times and words
print(t.pauses(0.5))                                      # the silences between words, half a second or more
tl.cut_words(t, keep=[(0, 11), (30, 52)])
```

Each cut falls inside the pause around the kept words, up to `max_pause` (0.4 s), so the speech keeps its breath.
A pause you removed that was longer than `long_pause` (0.7 s) is named in a note, because a removed hesitation
changes how someone sounds.

## Timecode and frame rates

`nl.scan` reads each clip's own record: its start `timecode`, `reel` (the card or tape name) and `camera`. Place
a clip by timecode, as an editor's notes and EDLs name it:

```{code-block} python
tl = nl.Timeline(fps=25)
tl.add("A003_C012.mov", src_in="10:04:12:08", src_out="10:04:15:00")
```

`nl.timecode` converts both ways at exact rates. 23.976 is 24000/1001, not 24, and 29.97 numbers its frames
drop-frame (`00:01:00;02`):

```python
from niveuler import timecode

print(timecode.frames("01:00:00;00", "29.97"))     # 107892
print(timecode.of(1800, "29.97"))                  # 00:01:00;02
```

A shot placed by timecode must be at the cut's frame rate, since a frame-accurate shot cannot be resampled. A
clip at another rate added by seconds plays with frames repeated or dropped, and a note says so once.
`tl.conform = "resample"` says that is wanted. 50 fps in a 25 fps cut is every other frame, so it gets no note.

## Nudge a cut by frames

`tl.nudge(cut, frames=n)` moves a cut by whole frames as a roll: the shot before it grows by what the shot after it
gives up, so nothing else moves and the film keeps its length. Animators can count in koma on a timesheet instead:
`koma="0+6"` is six koma at 24 a second (`sheet=` sets another rate). Both shots end on exact frames of the film's
rate, so a cut never sits between frames or drifts by one; `tl.cut_frames()` lists every cut as a frame number.

```{code-block} python
tl.nudge(3, frames=-2)        # cut 3, two frames earlier
tl.nudge(3, koma="0+6")       # six koma later
tl.cut_frames()               # [48, 96, 142, ...]
```

## Accept a note

The critic objects and never forbids. When a note is a choice, accept it with a reason and it leaves `tl.notes` for
`tl.silenced`, reason and all; both are saved with the timeline and written into the manifest.

```{code-block} python
tl.accept("layer.safe", "the logo sits in the corner on purpose")   # every note of a kind
tl.accept(tl.notes[0], "the repeat is the joke")                   # one note
tl.accept("review.black", "the black is the film")                 # an issue tl.check finds
```

Notes come ranked: `nl.notes.ranked(tl.notes)` puts first what was lost or is wrong unless meant, then what is
worth a look, then what is only on the record. `nl.notes.tradition(note)` says the practice each rule comes from
(a broadcast standard, an editing habit, an animation timesheet), so you can weigh it rather than obey it.

## Say what was made

`tl.disclose()` ends the film with a card, "Made, not filmed", listing every made sound with its model and prompt,
the picture layers, and any lines you add for what niveuler cannot know. The manifest carries the same lines. Call it
last: a render notes when the cut has changed since, or when a cut with made material has no card at all.

```{code-block} python
tl.disclose("the narration is a synthesised voice", "photos restored from prints", seconds=4)
```

## The same film, every time

niveuler's own processing uses fixed seeds, so the same material and choices render to the same file, byte for byte,
on one machine. Another machine may have another FFmpeg or encoder, so its file differs in bytes but not in what
you see and hear. `nl.critique.same(a, b)` checks that: every frame within 40 dB PSNR, loudness within 0.2 LU,
true peak within 0.5 dB.

```{warning}
On Windows this is not yet certain: on some machines a second render of the same cut can differ from the first by a few shades in a few frames, while Linux and macOS give the same bytes every time. The two files still pass `nl.critique.same`. It is a known issue, being worked on: [issue #34](https://github.com/beeth73/niveuler/issues/34).
```

`tl.altered()` lists every way the cut changes what was filmed: a grade, a crop, a push-in, sound effects, pauses
taken out, layers, made sounds. None of these happens unless you, your theme or your recipe asked for it, and the
manifest lists them all.

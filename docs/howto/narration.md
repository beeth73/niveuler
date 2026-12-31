# Narration, captions and J and L cuts

A voice over pictures tells the story the pictures can't: a trip diary, an explainer, a toast. niveuler places the
voice on the dialogue track at full level and dips the song under it, only while it speaks, so the music comes
back up in the pauses.

## A voice over the cut

Record each line on your phone and save it anywhere outside your media folder. Then:

```{code-block} python
import niveuler as nl

lib = nl.scan("~/Movies/Trip/media")
tl = lib.nl.timeline(song="song.mp3", seconds=3)
tl.narrate("~/Movies/Trip/voice.m4a", at=1.0)          # starts one second into the cut
tl.plan("trip.mp4").apply()
```

`narrate` can be called again for more recordings, each at its own time; `start=` and `seconds=` take a stretch
of a longer file. In a 5.1 mix the voice plays from the centre speaker, as dialogue does in film. If the voice runs
past the end of the cut, a note says by how much.

## Captions from the voice

`subtitles=True` transcribes the recording on your machine with whisper.cpp (`niveuler doctor` says whether it
is installed) and draws each line at the foot of the frame, above the platform's safe area. Captions can also be
written as a file, for platforms that show their own:

```{code-block} python
tl.narrate("voice.m4a", at=1.0, subtitles="en")       # or True to detect the language
tl.subtitles_plan("trip.srt").apply()                 # or .vtt
```

From a terminal: `niveuler cut FOLDER --narration voice.m4a --captions -o trip.mp4`.

## J and L cuts

In a J cut we hear the next scene before we see it: the sound leads the picture. In an L cut the sound of a scene
runs on under the next one. Both make cuts feel joined rather than chopped. `lead` and `tail`, in seconds, do it
for a clip's own sound, faded in and out over a quarter of a second:

```python
import niveuler as nl

tl = nl.Timeline(size=(1280, 720))
tl.add(nl.example("photo"), seconds=3)
tl.add(nl.example("clip"), start=1.0, seconds=3, lead=1.0)     # its sound starts a second before its picture
tl.plan("j-cut.mp4").apply()
```

A lead can't reach before the clip's start or the cut's beginning, and a tail can't run past the clip's end. When
either is cut short, a note says by how much.

## Sound effects the music hides

When a sound effect is more than 6 dB under the music where it lands, the mix notes it by name and time: it
will be hard to hear. One more than 20 dB over the music is noted too, since it may startle. Raise or lower its
`gain_db`, or dip the music under it with `Timeline.volume`.

## Speech that changes language

```{code-block} python
table = nl.speech.transcribe_mixed("talk.mp4", languages=("mr", "en"))
```

The sound is cut at its pauses and each piece is heard in the language detected for it. A change inside a sentence
with no pause is not followed, detection on short pieces is weak, and this has not been measured on real recordings:
read the result against the sound.

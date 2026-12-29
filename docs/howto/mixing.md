# EQ, compression and reverb

niveuler's mixer has a desk's effects: EQ, a compressor, a gate, a de-esser, reverb and delay. You can use them
by name ("voice clarity", "small room") without knowing the knobs, or build your own chain. This guide puts effects
on sound, on a mixer's tracks and buses, and on a cut.

## Named settings

```python
import niveuler as nl

print(nl.dsp.describe())
```

Each setting is a short chain of effects. "voice clarity", for example, cuts rumble, lifts the presence band, evens
out loud and quiet words and softens sharp "s" sounds. The rooms are reverbs: "small room", "room", "hall",
"cathedral" and "plate".

## Effects on sound in code

`nl.dsp.apply` takes sound as numbers (samples by channels, any layout from mono to 7.1) and gives back the same
shape. It never changes a file.

```python
voice = nl.audio.read(nl.example("clip"))
phone = nl.dsp.apply(voice, "telephone")
mine = nl.dsp.apply(voice, [nl.dsp.highpass(100), nl.dsp.eq(3000, +4), nl.dsp.compressor(-20, ratio=4),
                            nl.dsp.reverb("hall", mix=0.15)])
print(phone.shape, mine.shape)
```

Every effect checks its settings when you make it: `nl.dsp.eq(3000, 40)` is refused with the allowed range, not
later in a render.

## On a mixer's tracks and buses

An effect on a track runs before the track's volume, as a desk's inserts do. An effect on a bus runs after its
tracks are summed, so one reverb can serve every sound effect.

```python
mix = nl.sound.Mix(6.0)
mix.place(voice, 0.5, track="dialogue")
mix.place(nl.audio.read(nl.example("song"), dur=6), 0, track="music", gain_db=-8)
mix.track("dialogue", effects=["voice clarity"])
mix.track("music", effects=["music under dialogue"])
mix.track("door", bus="effects")
mix.place(voice[:48000], 3.0, track="door", pan="rear left")
mix.bus_effects("effects", ["hall"])
print(mix.render())
```

`mix.track("dialogue", effects=[])` takes them off again. Effects are worked out once and reused until something
on the track changes, so rendering again is quick.

## On a cut

A timeline holds effects by name on its three tracks: "music", "dialogue" (clips marked `voice=True`) and "clips".

```python
tl = nl.Timeline(size=(640, 360)).song(nl.example("song"))
tl.add(nl.example("clip"), seconds=3, voice=True)
tl.effects("dialogue", "voice clarity", "small room").effects("music", "music under dialogue")
tl.plan("cut.mp4", overwrite=True).apply()
```

A timeline keeps names only, never FFmpeg filter text. So a timeline file written by someone else, or proposed by
an agent, cannot run a filter of its choosing: every name is checked against the list when the file is loaded. To
use your own chain of effects, mix in code with `nl.sound.Mix`.

The theme can set effects for every cut: `nl.set_theme(dialogue_effects=["voice clarity"])`. The recipes in
[A cinematic film](cinematic.md) do this for you.

## Tracks of your own

A cut has five sound tracks to start with: "music", "dialogue", "clips", "effects" (sounds placed with `tl.sound`)
and "audience" (applause, the sound of a hall, which no cleanup touches). Add as many more as the film needs, each
with its own volume, mute, solo, place in the room and stem:

```{code-block} python
tl.track("ambience", gain_db=-8, pan="rear", bus="effects")     # crickets behind the audience, in the effects stem
tl.sound("crickets.wav", 0.0, align="start", track="ambience")
tl.track("audience", gain_db=-3)
tl.track("music", solo=True)                                     # listen to the song alone
```

A track's `pan` places the sounds on it that have no place of their own. `tl.volume` and `tl.effects` take any track,
and every track's settings are saved with the timeline. Names are lower case, up to 32 characters; "room" belongs to
the surround reverb.

## More than one song

The first `tl.song` is the soundtrack from the start. Each further song, given `at=`, comes in at that point of the
cut with an equal-power crossfade from the song before it, and plays until the next song or the end:

```{code-block} python
tl.song("overture.wav")
tl.song("rondo.wav", at=42.0, crossfade=3.0, on="harmony")
```

`on` moves the entry so the crossfade is centred on the outgoing song's nearest harmony change (or "phrase", "bar",
"beat"), and a note says where it went and why. A song that runs out before its time is named in a note; edits move a
song's entry with the picture it came in on. OTIO and EDL files carry the first song only, and say so: deliver the
others in the music stem.

## Quiet films keep their dynamics

A finished mix is set to the theme's loudness (-14 LUFS, the streaming level), with a limiter for the peaks. A film
with soft passages and sharp attacks (a recital, a live hall, a tabla) would lose what makes it alive if it were
pushed there. So with `dynamics="auto"`, the default, a film of 20 s or more whose loudness range is 15 LU or more,
or one with sound on the audience track, is raised only as far as its own peaks allow and never limited. A note
says what the target would have done: how much the soft passages would have risen and how much the attacks would
have been limited. `nl.set_theme(dynamics="platform")` pushes every film to the target; `"keep"` keeps every one.

## How the reverb works

FFmpeg's `aecho` filter is an echo, not a room, so niveuler makes its own: noise that decays to -60 dB over the
room's time (its RT60), different in every channel so the space sounds wide, growing darker as it fades, and
convolved with the sound by FFT. In surround, each speaker's room is fed half by its own channel and half by all of
them, so a sound on the left still rings mostly on the left. The LFE gets no room. The tests measure each room's
decay time and check it is within 20% of what the room promises.

## Hear what a cleanup took away

A gate or a voice setting can eat breaths, the tail of a drone or the edge of a consonant without anyone noticing.
`tl.removed("dialogue")` gives what the track's effects took away, to listen to and to read:

```python
r = tl.removed("dialogue")
print(r)                                   # "... took away 12.3% of the sound's energy; most of it at 1.15-1.40 s"
r.plan("removed.wav").apply()              # listen: this is everything the effects changed
```

Overall level changes (a compressor's make-up gain) are taken out first and reported on their own, so what is
left is what was really removed or reshaped. `nl.dsp.removed(audio, effects)` does the same for any audio.

## End where the music resolves

```{code-block} python
tl.song("piano.wav").end(on="cadence")     # cut to black on the strongest cadence near the end
tl.end(tail=4)                             # four seconds of black while the music rings on
```

The last shot moves by at most `reach` seconds (4 by default) to land on the cadence: the harmony arriving home,
best from the dominant. Over a drone, the same test finds the return to the tonic. It hears pitch classes only, so
a deceptive cadence that lands on similar notes can fool it; the note says how strong the cadence it chose was.

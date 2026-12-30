# Delivering 5.1 sound

niveuler mixes in mono, stereo, quad, 5.1 and 7.1. This guide makes a 5.1 film, places sound round the room and
checks it, then delivers it: to a television as AC-3, to a phone as stereo, to headphones, to a 360-degree player,
and as stems for another editor.

## A 5.1 film

The `cinema` preset is 5.1 at -24 LUFS; any other preset takes `channels="5.1"`. A clip marked `voice=True` plays
from the centre speaker, where dialogue sits in film, and the song stays in the front pair: nothing is spread into
speakers it was not mixed for.

```python
import niveuler as nl

nl.set_theme("cinema")
tl = nl.Timeline(size=(640, 360)).song(nl.example("song"))
tl.add(nl.example("photo"), seconds=3).add(nl.example("clip"), seconds=3, voice=True)
tl.plan("film.mov", overwrite=True).apply()
print(tl.check("film.mov"))
nl.set_theme()
```

For an .mp4, `nl.set_theme("youtube", channels="5.1")` gives six AAC channels.

## Placing sounds in the room

`pan=` takes an angle in degrees (0 ahead, -90 left, 180 behind), a name (`"left"`, `"rear right"`, `"behind"`,
`"side left"` ...), or keyframes for a sound that moves. Panning is equal-power between the two nearest speakers,
so a moving sound keeps its loudness. A name means that place in this room: in 5.1, `"rear left"` is the rear-left
speaker itself (at -110 degrees), and in 7.1 the back-left one. An angle given as a number is kept exactly.

Here a knock sits behind on the left and a whoosh crosses the room, left to right:

```python
import numpy as np

sr = 48000
knock = np.zeros(sr // 2, np.float32)
knock[:400] = np.hanning(400) * 0.8
n = 4 * sr
whoosh = (np.random.default_rng(0).standard_normal(n) * np.sin(np.pi * np.arange(n) / n) * 0.2).astype(np.float32)

mix = nl.sound.Mix(6.0, layout="5.1")
mix.place(knock, 0.5, pan="rear left", track="effects")
mix.place(whoosh, 1.0, pan=([0, 4], [-90, 90]), track="effects")
mix.place(nl.audio.read(nl.example("song"), dur=6), 0.0, gain_db=-6, track="music")
done = mix.render(target_lufs=-24, ceiling_db=-2)
print(done)
```

Angles are joined as written: `[0, 270]` turns right round the back, `[0, -90]` turns left.

On a cut, `tl.sound(file, at, pan=...)` does the same; keyframe times count from the sound file's start:

```python
nl.audio.write_plan(whoosh, "whoosh.wav", overwrite=True).apply()
nl.set_theme("cinema")
tl = nl.Timeline(size=(640, 360)).add(nl.example("photo"), seconds=6)
tl.sound("whoosh.wav", 1.0, align="start", pan=([0, 4], [-110, -250]))   # rear left, behind, rear right
tl.plan("behind.mov", overwrite=True).apply()
nl.set_theme()
```

## Checking

`nl.critique.review` (and `tl.check`) measure loudness with ITU-R BS.1770 weights in the film's own layout:
surrounds count 1.5 dB more, the LFE not at all. For sound in more than two channels it also checks what people
hear on phones, televisions and subwoofers:

```python
r = nl.critique.review("film.mov")
print(r)              # with the loudness and true peak of the stereo fold-down
print(r.channels)     # each speaker's level, peak and seconds of sound
```

- **Silent speakers:** a speaker that never sounds is marked "look". A music mix may leave the surrounds empty on
  purpose. An empty LFE is normal and isn't reported.
- **Phase:** a pair of speakers out of phase is a problem. The two cancel in the fold-down and sound hollow between
  the speakers.
- **Cancelling:** sound that loses more than 4 dB when folded to stereo, for two seconds or more, is a problem.
  This happens, for example, when the centre is opposite in phase to the fronts.
- **The LFE:** sound above 120 Hz (a subwoofer's usual crossover) is marked "look". So is bass that is only in the
  LFE: the fold-down leaves the LFE out, so stereo listeners never hear it.
- **The fold-down's peak:** a fold-down over full scale is a problem, because a player folding it to stereo may
  clip. One over the theme's ceiling but under full scale is a "look".

niveuler's own mixes keep the fold-down under the ceiling. A mix with sound in every speaker can meet its own
ceiling and still add up past it when folded: one such test mix folded to +1.3 dBTP. So the limiter also works on
the fold-down, lowering every channel together around those peaks only, and the notes say by how much. That test
mix lost 0.2 dB of loudness. `nl.set_theme(protect_fold_down=False)` turns this off.

### What a stereo listener hears

Phones, laptops and most televisions play 5.1 as stereo. `nl.layouts.fold_down` gives that stereo (centre and
surrounds 3 dB down, LFE left out, as ITU-R BS.775 sets out), so it can be checked before delivery:

```python
tv = nl.layouts.fold_down(done.audio)
print(tv.shape, nl.audio.loudness(tv)["integrated_lufs"])
```

## AC-3 and E-AC-3

Televisions, Blu-ray authoring and many broadcasters ask for Dolby Digital (AC-3) or Dolby Digital Plus
(E-AC-3). Set the theme's `audio_codec`:

```python
nl.set_theme("cinema", master=".mp4", audio_codec="ac3")      # or "eac3"; .mov and .mkv work too
tl.plan("film-ac3.mp4", overwrite=True).apply()
print(tl.check("film-ac3.mp4"))
nl.set_theme()
```

`audio_codec` is `"auto"` unless you change it: AAC in an .mp4, and 24-bit PCM in a .mov or .mkv. The other values
are `"aac"`, `"ac3"`, `"eac3"` and `"pcm"`. A file that can't carry the codec, such as PCM in an .mp4, is refused
when you plan the cut.

AC-3 and E-AC-3 are written at 640 kb/s for 5.1. niveuler also sets two kinds of metadata to match the mix:

- **Dialogue level** (`dialnorm`) is the theme's loudness, so a television plays the film at the level it was
  mixed for. AC-3 can only hold -31 to -1, so a loudness outside that is held to the nearer end.
- **Downmix levels** tell a decoder how to make stereo of the 5.1. They are set to niveuler's own fold-down
  (centre and surrounds 3 dB down), so a television's stereo matches what `nl.layouts.fold_down` gives you. With
  the encoder's own levels, the centre would come out 1.5 dB lower and the surrounds 3 dB lower.

Both codecs carry at most 5.1. A 7.1 mix is folded to 5.1 first, and the cut's notes say so. Like AAC, AC-3 can push
peaks past the mix, so the finished file is measured and corrected if it goes over the ceiling. The picture is
copied, not encoded again.

`nl.audio.write_plan(x, "mix.ac3")` writes a sound file on its own, as `.ac3` or `.eac3`.

## Destinations that play stereo only

Some places play only stereo. Instagram is one, and the `instagram` preset says so with
`max_channels="stereo"`. A 5.1 mix sent there is folded down to stereo before its loudness and peaks are set, so it
still lands on -14 LUFS. The cut's notes say what was done:

```python
nl.set_theme("instagram", channels="5.1")
reel = nl.Timeline(size=(360, 640)).song(nl.example("song"))
reel.add(nl.example("photo"), seconds=3).add(nl.example("clip"), seconds=3, voice=True)
reel.plan("reel.mp4", overwrite=True).apply()
print([n for n in reel.notes if "delivered" in n])
nl.set_theme()
```

Set `max_channels` yourself for any destination, such as `nl.set_theme("youtube", channels="5.1", max_channels="stereo")`. A
mix is never spread into more channels than it was mixed in, so `max_channels="5.1"` leaves a stereo mix as it is.
`Mix.render(deliver="stereo")` does the same for a mix you build yourself.

## Headphones and 360-degree video

`nl.spatial.binaural` renders a mix as headphones should hear it. Each speaker becomes a virtual speaker round a
model head, so a sound on the left reaches the left ear first and brighter. `nl.spatial.ambisonics` turns the mix
into first-order AmbiX, the four-channel sound field that 360-degree players turn as the viewer looks round:

```python
ears = nl.spatial.binaural(done.audio, "5.1")
nl.audio.write_plan(ears, "film-headphones.wav", overwrite=True).apply()
field = nl.spatial.ambisonics(done.audio, "5.1")
nl.spatial.write_ambix_plan(field, "film-ambix.wav", overwrite=True).apply()
door = nl.spatial.encode(nl.audio.read(nl.example("clip"), dur=1), "rear left", elevation=30)   # one sound, any height
print(ears.shape, field.shape, door.shape)
```

**The binaural model.** The head is a sphere, following Brown and Duda (1998): each ear gets its own arrival time
and a head-shadow filter. That places sound clearly left and right. It has no outer ears, though, so it is weak
at telling front from back and at height, and sound may seem to sit inside your head. Measured head responses
(HRTFs) do better. niveuler includes none, but it uses your own: a folder of stereo WAVs named by angle
(`30.wav`, `azi_-110.wav`), or a `.sofa` file, the standard most HRTF collections use (reading one needs
`pip install "niveuler[sofa]"`, which brings h5py). Each speaker takes the measurement nearest its angle:

```{code-block} python
ears = nl.spatial.binaural(done.audio, "5.1", hrir="~/HRTF/my-head.sofa")
mine = nl.spatial.hrirs("~/HRTF/wavs", left_positive=True)   # a set that counts left as positive angles
```

As in the stereo fold-down, the LFE is left out, and a sound in front plays at the fold-down's level, with the
model or with measurements.

**For YouTube.** An AmbiX WAV still needs Google's spatial-media metadata tool to be marked as Ambisonics before
upload, because FFmpeg doesn't write that mark.

## A room round the audience

A 5.1 film made from stereo music and sound effects plays mostly from the front: the rear speakers have only the
sounds panned there. In a cinema the room itself comes from behind too. `Timeline.room` sends the reverb of the
music and effects to the rear speakers only, under the tracks themselves, so the film surrounds the audience
without moving anything that was placed:

```python
with nl.theme("cinema"):
    tl.room(-16, room="hall")                      # "small room", "room", "hall", "cathedral" or "plate"
    tl.plan("film-room.wav", overwrite=True).apply()
    print(sorted(tl.mixed.stems))                  # the room is its own stem
```

A stereo or mono mix has no rear speakers, so the room is left out there, with a note. `Mix.room` does the same on
a mixer of your own.

## Stems

Each track's bus comes out as a stem, at the mix's loudness gain:

```python
done.stems_plan("stems", bits=32, overwrite=True).apply()
print(sorted(p.name for p in __import__("pathlib").Path("stems").iterdir()))
```

Stems are not limited (only the whole mix is), so they add up to the mix before its limiter; 32-bit float keeps
their peaks. After a render, `tl.stems_plan(folder)` writes a film's stems: `music`, `dialogue`, `clips` and `effects`, each one the film has.

## The layouts, for reference

```python
for name in ("stereo", "quad", "5.1", "7.1"):
    print(nl.layouts.get(name))
```

Speaker names and order are FFmpeg's, which are the WAV and SMPTE orders: in 5.1, front left, front right, centre,
LFE (the subwoofer channel), back left and back right. Every file niveuler writes says which speaker each channel
is.

## What has and hasn't been tried

Everything here is measured. The AC-3 downmix levels were checked with FFmpeg's own decoder, whose stereo matched
niveuler's fold-down. Nothing has been listened to on a 5.1 system, played through a television's or receiver's
AC-3 decoder, or heard on headphones by a person. Listen before you deliver.

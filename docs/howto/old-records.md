# Cleaning an old record

Recordings from the 78 era carry crackle, clicks, hiss and rumble. `nl.audio.clean` takes them off gently and
keeps everything it took, so you can hear exactly what came off before you use the result.

```{code-block} python
import niveuler as nl

x = nl.audio.read("sohini-1904.ogg")
c = nl.audio.clean(x, amount=0.4)
print(c)                                            # the hiss and clicks before and after, and what was taken
nl.audio.write_plan(c.audio, "sohini-clean.wav").apply()
nl.audio.write_plan(c.removed, "sohini-removed.wav").apply()     # listen to this first
```

## What it does

- **Clicks** are mended by FFmpeg's `adeclick`.
- **Hiss** is lowered by `afftdn`, at the strongest setting that leaves the music's own band (200 Hz to 3 kHz)
  within a fraction of a decibel. Each setting is tried on ten seconds from the middle of the record. A record
  that plays without a pause has no quiet stretch to measure the hiss in, so the setting is found from the
  music itself.
- **Rumble** below `rumble` Hz (50 by default; `None` keeps it) is taken off by a zero-phase high-pass. The bass
  stays exactly in step, so `removed` holds the rumble and not the music's low end.

Nothing is generated: every step only takes something away. `c.audio + c.removed` gives back the original sample
for sample.

## How hard

`amount` runs from 0.1 (a touch) to 1 (as hard as it goes); 0.5 lowers the hiss by about 12 dB. A voice or a
piano keeps more of its air at 0.4. Start low and listen.

## The notes

`c.notes` says when to listen closely:

- `audio.clean_took_music`: more than 5% of the music's energy went with the noise. Lower `amount`.
- `audio.clean_little`: the hiss hardly moved. The record has little steady hiss to take off, or its music fills
  the hiss band so that taking more would take music.

`c.floor` holds the hiss level before and after, `c.clicks` the click count before and after, and `c.tonal` the
share of music in what came off.

## In a film

Use the cleaned sound as the song, and let the first seconds play as found, so the viewer hears what the record
sounded like:

```{code-block} python
tl.song("sohini-1904.ogg")                                     # as found, for the first three seconds
tl.song("sohini-clean.wav", at=3.0, start=3.0, crossfade=1.5)   # then cleaned, at the same moment
tl.disclose("the records cleaned; the first 3 s as found")    # lines for what niveuler cannot know
```

The [Indo-Gothic notebook](https://github.com/beeth73/niveuler/blob/main/docs/notebooks/indo-gothic.ipynb) cleans
three records from 1902 to 1905 this way, and keeps a before-and-after file for each.

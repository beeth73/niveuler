# Glossary

```{glossary}
accessor
    The `.nl` attribute niveuler adds to a pandas `DataFrame` it makes, as in `lib.nl.timeline(...)`: jobs on the
    media table that need more than pandas.

attack
    The steepest rise in a sound effect, such as the click of a shutter. Effects placed by their attack land on the
    moment. See also {term}`hit point`.

bus
    Where several tracks are summed. In niveuler each bus comes out as a {term}`stem`.

ceiling
    The highest true peak a finished mix may reach, in dBTP (-1 by default, -2 for `cinema`).

channel layout
    Which speakers a sound has and in what order: mono, stereo, quad, 5.1 or 7.1. Set by the theme's `channels`.

contact sheet
    A numbered grid of pictures, to see many files at once (`nl.look`).

dBTP
    Decibels relative to full scale, measured as a true peak: the level between samples, which a player can reach
    when it rebuilds the wave.

dissolve
    A cut where one picture melts into the next instead of changing at once.

drop
    The moment a song's energy jumps, often after a build.

fit
    How a picture of another shape fills the frame: `contain` (whole, with bars), `cover` (cropped to fill) or
    `blur` (whole, over a soft blurred copy of itself).

fold-down
    The stereo a television or phone makes of a surround mix: centre and surrounds 3 dB down, LFE left out.

hit point
    Where an effect is meant to land: its {term}`attack` or its loudest moment (peak).

LFE
    Low-frequency effects: the subwoofer channel of 5.1 and 7.1. Loudness meters do not count it.

LUFS
    Loudness units relative to full scale (EBU R128, ITU-R BS.1770): how loud a whole mix sounds, measured the
    broadcast way. Streaming services aim near -14 LUFS, European television at -23.

manifest
    The written record of a film: the files it was made from, by content, and the film's own checksum, so a later
    check can tell whether it changed.

MCP
    The Model Context Protocol, by which AI agents call tools. `niveuler mcp` serves niveuler's tools over it.

media table
    The pandas `DataFrame` that `nl.scan` returns: one row per file in a folder.

phrase
    A musical sentence, usually four or eight bars. Cutting on phrase changes follows the song's shape.

plan
    What a write would do (outputs, size, time, refusals), returned before anything is written. `apply()` does it.

preset
    A named destination that sets several theme fields at once: `instagram`, `youtube`, `broadcast`, `master`,
    `cinema`.

protected folder
    A folder holding originals. Scanning a folder protects it; no plan writes inside one.

snap
    Moving cuts to the nearest beat, bar or phrase of the song.

stem
    One part of a mix delivered as its own file: dialogue, music, effects.

theme
    The house style and destination in one object: frame, frame rate, fit, titles, loudness and layout.

timeline
    An edit as data: shots in order, their lengths, a song, titles and dissolves. Rendered by a plan.

track
    A lane of clips in a mix, with its own volume, mute, solo and automation, feeding a {term}`bus`.

true peak
    The highest level a sound reaches between its samples, measured with oversampling.
```

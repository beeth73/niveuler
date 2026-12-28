# Titles and the look

## The theme

A *theme* is the house style and the destination in one object: frame size, frame rate, how pictures fit the
frame, title font and colour, the sound's loudness and layout. `nl.set_theme` changes it for everything after;
`with nl.theme(...)` changes it for a block.

```python
import niveuler as nl

print(nl.set_theme().frame)                     # the defaults: (1920, 1080)
with nl.theme("instagram") as t:                # for this block only
    print(t.frame, t.fps, t.loudness)           # (1080, 1920) 30.0 -14.0
nl.set_theme("youtube", title_color="#fff3dc")  # from here on
nl.set_theme()                                  # back to the defaults
```

The presets name destinations:

| Preset | Frame | Rate | Sound | File |
|---|---|---|---|---|
| `instagram` | 1080x1920 | 30 | -14 LUFS | .mp4 |
| `youtube` | 1920x1080 | 25 | -14 LUFS | .mp4 |
| `broadcast` | 1920x1080 | 25 | -23 LUFS (EBU R128) | .mov (ProRes) |
| `master` | 1920x1080 | 25 | level left alone | .mov (ProRes) |
| `cinema` | 1920x1080 | 24 | 5.1 at -24 LUFS | .mov (ProRes) |

Keyword changes go on top of a preset: `nl.set_theme("youtube", title_color="#fff3dc", fit="cover")`. A wrong value
is refused when it is set, with the allowed values named, rather than at render time.

## Title cards

`nl.text.card(words)` draws a title as a picture, in the theme's style, for any script. It is what `tl.title` uses.

```python
card = nl.text.card("सह्याद्री", frame=(1280, 720))
card.save("card.png")
print(card.size)                                # a Pillow image
```

## One-call jobs

Three functions do a whole common job each, returning a plan to read before `apply()`:

```python
p = nl.title(nl.example("clip"), "Monsoon", "titled.mp4", overwrite=True)
print(p)
p.apply()
```

`nl.subtitle(video)` transcribes speech on this machine with whisper.cpp and writes subtitles (or burns them in
with `burn=True`); `nl.light(photo_or_clip, "leak")` lays real light rendered in Blender on top. Both need those
programs installed, and say so plainly when they are not.

## A look for the whole film

A recipe sets a look in one word: frame rate, bars, colour, fades and how photos move. `nl.recipes()` lists them,
and a theme takes one with `recipe=`:

```python
print(nl.recipes())
nl.set_theme("youtube", recipe="film")
nl.set_theme()
```

Titles take any font: a role such as `"serif"` or `"display"`, a font file of your own, or a family fetched from
Google Fonts with `nl.fonts.google("Playfair Display")`, its licence saved beside it. Titles also keep inside
each destination's safe area, clear of the app's buttons. [Cinematic looks](../howto/cinematic.md) and
[fonts](../howto/fonts.md) go further.

## Measuring a picture

`nl.picture.measure(path)` describes a picture in numbers (brightness, contrast, saturation, crushed shadows,
blown highlights). `nl.picture.drift(original, graded)` compares a grade with its original and says when it has
gone far enough to look edited.

```python
m = nl.picture.measure(nl.example("photo"))
print({k: m[k] for k in list(m)[:4]})
```

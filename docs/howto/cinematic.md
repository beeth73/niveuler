# A cinematic film: recipes, looks, LUTs and letterbox

This guide gives a film a look: colour, a wider frame, the pace of its fades and the sound of its voices. You can
do it in one line with a recipe, or set each part yourself.

## A recipe

A recipe sets how a film looks and sounds: a colour look, letterbox bars, fades, how stills move and effects on the
voice. It goes on top of a destination, so the frame size, loudness and file type still suit where the film is
going.

```python
import niveuler as nl

print(nl.recipes())
nl.set_theme("youtube", recipe="film")
tl = nl.Timeline(size=(640, 360)).song(nl.example("song"))
tl.add(nl.example("photo"), seconds=3).add(nl.example("clip"), seconds=3, voice=True)
tl.plan("film.mp4", overwrite=True).apply()
print(tl.check("film.mp4"))
nl.set_theme()
```

`nl.set_theme("noir")` works too: a recipe's name alone uses the default destination. Anything you pass as well
wins over the recipe: `nl.set_theme("youtube", recipe="film", letterbox="1.85")`.

A wide letterbox in a vertical frame leaves a thin strip of picture. niveuler does it if you ask, and the cut's notes
say how much of the frame the bars cover. `tl.letterbox("none")` drops the bars for one cut.

## A look

A look is a colour grade by name. `nl.grade.describe()` lists them: "warm film", "teal and orange", "bleach
bypass", "cool night", "golden hour", "faded", "matte", "vivid", "black and white", "noir" and "sepia". See one on
your own picture first:

```python
g = nl.grade.Grade("teal and orange", strength=0.8)
g.preview(nl.example("photo"))            # before | after, in a notebook
print(g)
```

The controls are `exposure` (stops), `contrast` (-1 to 1, a curve that never clips), `saturation` (0 to 2),
`warmth` and `tint` (-1 to 1), and `strength`, which blends the grade with the untouched picture. Every look keeps
dark below light: no look reverses or bands the greys (the tests check each one).

```python
tl = nl.Timeline(size=(640, 360)).add(nl.example("photo"), seconds=3)
tl.grade("golden hour", exposure=0.2, saturation=1.1).letterbox("2.39")
tl.plan("golden.mp4", overwrite=True).apply()
```

The grade goes on the picture under the titles, so titles keep the colour you chose for them.

## Your own LUT

A LUT in the .cube format, from a colourist, a camera maker or a LUT pack, goes in as `lut=`. niveuler reads .cube
files itself (3D or 1D, any size up to 129) and refuses a broken one with the reason, before any render.

There are two places for a LUT. A creative LUT goes on the whole cut, with a look and controls after it if you like:

```{code-block} python
tl.grade(lut="~/LUTs/my_look.cube", strength=0.7)
```

A camera's LUT goes on its own shots. Footage shot in log (S-Log3, V-Log, LogC, C-Log) looks flat and grey until
the maker's LUT turns it into Rec.709; that LUT runs first, on the source as it is:

```{code-block} python
tl.add("A001_C003.mov", lut="~/LUTs/slog3_sgamut3cine_to_709.cube")
```

## Taking a look to another editor

Everything compiles to one LUT, so a grade can be saved as a .cube, the format DaVinci Resolve, Premiere, Final
Cut and camera monitors load. It is the same table the render uses; loading it in those has not been tested.

```python
nl.grade.Grade("warm film", strength=0.8).save_plan("warm_film.cube", overwrite=True).apply()
```

`tl.to_otio()` does this for you: OpenTimelineIO has no colour, so a graded cut's export comes with a .cube of the
same name beside it, and notes on the letterbox and any shots' own LUTs.

## Letterbox shapes

`tl.letterbox()` takes "2.39" (scope), "2.35", "2:1", "1.85" (flat), "16:9", "4:3", "1:1" and "4:5", or any ratio
such as "2.2" or "21:9". The picture is not squeezed or cropped: black bars cover it, as a camera's frame lines
show. A shape narrower than the frame gives bars at the sides.

## What it does not do

- Colour management beyond Rec.709. Every source is brought to Rec.709 first; HDR and wide-gamut delivery are not in
  0.1.3.
- Film grain, halation and gate weave. They are easy to overdo and hard to undo; they may come later as their own
  effects.
- Motion blur or frame-rate tricks. A recipe sets 24 fps, and the frames are what the camera recorded.

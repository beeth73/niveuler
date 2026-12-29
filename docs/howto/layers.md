# Picture layers

A layer is a picture or clip over the cut: a logo in the corner, a texture, a flare, a photo inside the frame. Layers
stack in the order they are added, sit under the titles and captions, and are graded with the picture.

```{code-block} python
tl = nl.Timeline(size=(1920, 1080)).add("beach.mp4", seconds=8)
tl.layer("logo.png", 1.0, 6.0, x=0.88, y=0.12, scale=0.12, opacity=0.8)
tl.layer("flare.mov", 0.0, 8.0, blend="screen", opacity=([0, 2], [0, 1]))     # fades in over two seconds
tl.layer("paper.png", 0.0, 8.0, blend="multiply", opacity=0.4)                   # a paper texture
tl.plan("cut.mp4").apply()
```

## Where and how big

- `x`, `y`: where the layer's centre sits, as shares of the frame: (0.5, 0.5) is the middle, 0 and 1 the edges,
  beyond them off frame.
- `scale`: the layer's width as a share of the frame's width (its height follows its own shape).
- `rotation`: degrees clockwise. `opacity`: 0 to 1.
- `crop`: shares cut from the left, top, right and bottom before anything else: `crop=(0, 0, 0.5, 0)` keeps the
  left half.
- A clip plays from `offset` seconds into it; a PNG with transparency keeps it.

## Keyframes

Any of `x`, `y`, `scale`, `rotation` and `opacity` can move: give `([times], [values])`, times in seconds from the
layer's start. Between keyframes the value moves as `ease` says: "linear", "in" (starts slow), "out" (ends slow) or
"in out". Before the first and after the last keyframe it holds.

```{code-block} python
tl.layer("card.png", 2.0, 4.0, x=([0, 1], [1.3, 0.5]), ease="out")              # slides in from the right
tl.layer("drawing.png", 0.0, 6.0, x=([0, 6], [0.5, 0.42]), steps=2, ease="in out")  # a camera slide on twos
```

`steps=2` moves on twos (a new position every second frame) and `steps=3` on threes, as hand-drawn animation does:
a still slid this way keeps its brushwork instead of smearing.

## Blend modes

| Mode | What it does |
|---|---|
| normal | the layer over the picture |
| screen | brightens: light added, as a flare or a light leak |
| add | brightens more, and clips sooner |
| multiply | darkens: a shadow, a paper texture, a vignette |
| lighten, darken | keeps the lighter (darker) of the two |
| overlay | contrast: lights get lighter and darks darker, decided by the picture underneath |
| soft light | a gentler overlay (the Pegtop formula) |
| difference | the distance between them: an effect for titles and transitions |

Every mode is worked out in 16-bit colour, so soft edges and slow fades have no bands.

## What the critic says

A layer can hide what was filmed, so niveuler says so when it does: when a layer covers most of the picture for more
than two seconds, never comes into frame, is enlarged past its own pixels (it will look soft), sits behind a title,
or reaches past the action-safe area. After the render, `tl.check(film)` measures whether a brightening blend clips
or a darkening one crushes most of the layer. These are notes, never refusals: a full-frame layer may be the point.

Every layer is in the manifest with its source and every setting, so a film with layers can always be traced back
to what was filmed (decision D81). An OTIO export puts each layer on a track of its own, with its settings in the
clip's metadata; editors keep that metadata but do not apply it, and a note says so. An EDL has one picture track,
so layers are left out of it, with a note.

# Masks: moving, cut from a still, passes and records

A mask is an array from 0 to 1, the size of the picture: 1 is kept. These calls make one, use it, and record how it
was made. No model is used.

```python
import numpy as np
from PIL import Image, ImageDraw

import niveuler as nl

figure = Image.new("RGB", (320, 180), "#00ff00")          # a figure on a green screen, drawn here
ImageDraw.Draw(figure).ellipse((110, 40, 210, 170), fill="#804020")
Image.new("RGB", (320, 180), "#d0d0c0").save("wall.png")  # the plate behind it

mask = nl.masks.cut(figure, background="#00ff00", feather=1.0)
cutout = nl.masks.apply(figure, mask)
made = nl.masks.record(mask, "cut", background="#00ff00", feather=1.0)
nl.masks.save(cutout, "figure.png", made)                 # a PNG that carries the record

nl.masks.passes("wall.png", "figure.png", "passes").apply()
print(nl.masks.records_of(["figure.png"]))

spot = list(nl.masks.moving_shape((320, 180), "ellipse", 1.0, 12, x=[[0, 1], [80, 240]], y=90,
                                  width=100, height=100, feather=8))
print(len(spot), np.asarray(spot[0]).shape)               # one mask for each frame
```

- `passes` writes `beauty.png` (the figure's colour), `matte.png` (its shape), `shadow.png` (a multiply pass) and
  `composite.png` (all of them over the plate).
- A film made from cut-outs saved this way lists their records in its manifest, under `masks`.

## What a mask is for, on a still

```python
words = Image.new("RGBA", figure.size, (0, 0, 0, 0))
ImageDraw.Draw(words).rectangle((20, 70, 300, 100), fill=(20, 20, 20, 255))    # stands for a title

nl.masks.behind(figure, mask, words).save("title-behind.png")
nl.masks.blur_background(figure, mask, radius=8).save("soft-background.png")
nl.masks.grade_apart(figure, mask, background={"saturation": 0.2, "brightness": 0.8}).save("apart.png")
nl.masks.double_exposure(figure, Image.open("wall.png"), mask).save("double.png")
```

`nl.masks.cut_cached("photo.jpg", background="#00ff00")` keeps a cut in the cache, so the same file and settings are
cut once. These work on stills; none of them follows a moving subject in a video.

Limits:

- `cut` keys on a colour or on brightness. It suits a plain or green background; hair, motion blur and a background
  close to the subject's colour will need a hand-made mask.
- A record says what you told it and the fingerprint of the mask's pixels. It is not signed, and anyone who can
  edit the file can edit it.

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

Limits:

- `cut` keys on a colour or on brightness. It suits a plain or green background; hair, motion blur and a background
  close to the subject's colour will need a hand-made mask.
- A record says what you told it and the fingerprint of the mask's pixels. It is not signed, and anyone who can
  edit the file can edit it.

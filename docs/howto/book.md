# A pop-up book from a still

`nl.masks` cuts a still into levels, and `tl.book` slides the nearer ones further than the far ones: parallax with no
model.

```python
from PIL import Image
import niveuler as nl

photo = nl.example("photo")
picture = Image.open(photo)
width, height = picture.size
near = nl.masks.shape(picture.size, "rect", box=(0, height * 3 // 5, width, height), feather=20)
nl.masks.apply(picture, near).save("near.png")
picture.save("far.png")

tl = nl.Timeline(size=(960, 540)).add(photo, seconds=4)
tl.book(1, [("far.png", 4), ("near.png", 1)], shift=(40, 0))   # depth 1 is nearest
tl.plan("book.mp4").apply()
print(tl.notes)
```

Where a cut-out slides over the photo it was cut from, a second copy of it shows behind, and a note says how far.
Fill the hole behind it to hide that. Build the book last: its layers do not follow a shot that is moved later.

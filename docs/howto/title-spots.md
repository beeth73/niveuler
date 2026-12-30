# Where a title should go

`tl.title_spot` proposes a time and a place for a title: where the song holds, away from the loudest part, in the
emptiest third of the picture. It places nothing until you give it the words.

```python
import niveuler as nl

tl = nl.Timeline(size=(640, 360)).song(nl.example("song"))
tl.add(nl.example("photo"), seconds=4).add(nl.example("portrait"), seconds=4)
print(tl.title_spot(3.0))                     # at, position, shot and why
tl.title_spot(3.0, words="Dusk")              # now place it there
tl.plan("titled.mp4").apply()
```

It looks at detail in the picture, not at faces, so look before you keep it.

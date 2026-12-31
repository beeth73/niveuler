# Scenes in Blender: 3D titles, carved stone and ink drawings

`nl.scene` makes short clips in 3D with Blender: a title in solid letters, an inscription cut into stone, and a
photograph drawn in ink before the photograph itself comes through. Each is a *recipe* first. You can print it,
test it and diff it without Blender, and only `render()` runs Blender.

```{code-block} python
import niveuler as nl

s = nl.scene.title("Indo-Gothic Bombay", stone="sandstone", light="sweep", seconds=7)
print(s)              # the camera, the light, the objects, the Blender it needs, the cache key
clip = s.render()     # Blender, headless; a clip in niveuler's cache
```

Rendering needs Blender 4.2 or later. niveuler looks for it where it is usually installed; set
`NIVEULER_BLENDER` to its path if it is somewhere else. One scene renders at a time, because Blender takes the
whole machine. The same recipe on the same Blender is rendered once and then read from the cache, so building a
notebook again costs nothing.

## How long a scene takes, and on what

Blender renders scenes with EEVEE, on the graphics chip, not the processor: more cores do not help, and a laptop's
integrated graphics take several times longer than a dedicated card. Measured for 0.1.5 on a 1080p carving at 16
samples: about 4.6 s a frame on a 16 GB Apple-silicon laptop, about 18 s on Intel Iris Xe graphics under Linux.
A bar shows the frames and the time left, on a terminal and in Jupyter.

There is no time limit by default: a slow machine finishes. Blender is stopped only if it writes no new frame for
10 minutes, which means it is stuck; `render(timeout=seconds)` sets a cap if you want one.

`NIVEULER_BLENDER_GPU` chooses Blender's backend: `vulkan`, `opengl` or `metal` (unset: Blender's own choice). On
Iris Xe a long carving ran at about the same speed on Vulkan and OpenGL, so pick whichever works best on your
driver. Fewer samples (`samples=8`) roughly halve the time, at some cost in smooth shadows. A gaming laptop with
two graphics chips may start Blender on the slower one: on Windows set Blender to *High performance* in the
graphics settings; on Linux start it through your driver's offload command (for NVIDIA, `prime-run`).
`niveuler doctor` says which graphics this computer has.

## A title in 3D

`scene.title` sets the words as solid letters with depth and a bevel, in one of `scene.MATERIALS` (sandstone,
basalt, marble, gilt) and under one of `scene.LIGHTS`. With `"sweep"` a low sun moves across the letters, so the
light rakes over the bevels as it does across a carved facade. The clip is transparent (ProRes 4444 with
alpha), so it goes over any picture as a layer:

```{code-block} python
tl.layer(clip, 1.0, 7.0, name="the title, in Blender")
```

Blender places letters one by one and does not shape scripts that join or reorder them, such as Devanagari,
Arabic and Thai. `title` refuses those and says what to use instead: `tl.title`, which shapes every script, or a
carving.

## Words cut into stone

`scene.carved` cuts lines of words into a stone face. niveuler sets the words itself, so every script is shaped
correctly, and Blender gives the cuts real depth and shadow as the light rakes across them. The first line is the
inscription; each line after it is set at `second` of its size.

```{code-block} python
stone = nl.scene.carved(["Indo-Gothic", "इंडो-गॉथिक मुंबई"], seconds=12).render()
tl.layer(stone, 3.0, 12.0, opacity=([0, 1.5, 10.8, 12], [0, 1, 1, 0]), name="the stones, cut in Blender")
```

A carving is opaque: it is a whole picture of the stone, so lay it over black or fade it in. With the default
`"sweep"` light the sun sinks into a rake as the shot goes on, so the cut words rise out of the stone and are
sharpest at the end. `"morning"` and `"noon"` keep the light still.

## A photograph drawn in ink

`scene.drawing` draws a photograph on paper, then lets the photograph itself come through the drawing.

```{code-block} python
clip = nl.scene.drawing("victoria-terminus.jpg", style="lines", seconds=14).render()
tl.add(clip, seconds=14, sound=False)
```

`style` is one of `scene.STYLES`:

- `"lines"` draws the outlines, the longest first, each from one end to the other.
- `"one line"` draws the picture as a single unbroken stroke.
- `"silhouette"` raises the skyline out of the paper as ink, then fills it.

`draw` is how long the drawing takes and `reveal` how long the photograph takes to come through. `fit` decides
how the picture sits on the sheet: `"cover"` fills the frame and `"contain"` keeps the whole picture with paper
round it. `"auto"`, the default, picks by the picture's shape, so a portrait is never cropped to a strip. A
photograph turned by its EXIF tag is measured the right way up. `detail` sets how many outlines are found;
raise it if a picture comes back with too few.

## Saying what was made

A scene is made, not filmed. `tl.disclose()` adds an end card that lists what in the film was made. Name your
layers, as in the examples above, and the card uses those names.

## Testing without Blender

A recipe is checked in Python, so a test suite can check every recipe without Blender. niveuler's own tests use
a stand-in Blender (`tests/fake_blender.py`) to run the render, cache and failure paths on any computer;
[contributing](https://github.com/beeth73/niveuler/blob/main/CONTRIBUTING.md) says how.

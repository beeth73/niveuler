# Gallery

Made by `scripts/gallery.py` from niveuler's generated examples, so anyone can re-make them.

## A contact sheet

```python
lib = nl.scan(folder)
lib.nl.look()
```

![contact sheet](gallery/contact_sheet.png)

## Titles in any script

```python
nl.title("clip.mp4", "माझं वर्ष")
```

![titles](gallery/titles.png)

## How usable each moment is

```python
nl.scoring.clip("clip.mp4")
```

![scores](gallery/scores.png)

The example clip is a drawn landscape with a slow pan; real footage moves all four lines more.

## A review

```python
print(nl.critique.review("clip.mp4"))
```

```text
clip.mp4: 6.00 s, 1 shots
loudness -35.8 LUFS, range 0.0 LU, true peak -31.4 dB
1 problem(s)
     0.00-6.00 s  problem loudness: -35.8 LUFS, target -14 ± 1
```

## Whole films

Four notebooks make a finished film from start to end, with a note before every step:

- [*Holmes*](https://github.com/beeth73/niveuler/blob/main/docs/notebooks/holmes.ipynb), the film of 0.1.5
  and a tour of its features: Sherlock Holmes's career in 30 seconds, told by Watson, in a flat illustrated style
  built with the experimental stage (`nl.scene.stage`) and rendered in Blender, with lines adapted from Arthur Conan
  Doyle and synthetic voices.
- [*Indo-Gothic*](https://github.com/beeth73/niveuler/blob/main/docs/notebooks/indo-gothic.ipynb), the film of 0.1.4:
  Bombay's Indo-Gothic buildings in the nineteenth century and today, cut to Imdad Khan's sitar and Caruso's tenor,
  both recorded in 1904, the second record coming in across the first on a chord. Titles in stone and three of the
  buildings drawn in ink before they appear, all rendered in Blender; the old station fading into the station now;
  labels in English and Marathi; and the cut handed to an editor as OpenTimelineIO with handles.

- [*Moonlight*](https://github.com/beeth73/niveuler/blob/main/docs/notebooks/moonlight.ipynb), the film of 0.1.3:
  eleven paintings from The Met cut to Beethoven on the harmony changes, a title page in English, Marathi and
  Japanese, and the same cut delivered to YouTube, a reel, a 4:5 post, the web, a 5.1 television and headphones.
- [*A room of sound*](https://github.com/beeth73/niveuler/blob/main/docs/notebooks/room.ipynb): sound placed round
  a 5.1 room, from niveuler's own examples, delivered as AC-3, a stereo reel, binaural and AmbiX.

![Moonlight's title page](../notebooks/moonlight.png)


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

The example clip is a smooth gradient with no fine detail, so its sharpness is 0; real footage moves all four lines.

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

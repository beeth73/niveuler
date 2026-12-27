# Your media as a table

## Scanning a folder

`nl.scan(folder)` reads a folder and returns a pandas `DataFrame` with one row per file. The folder is only read:
niveuler never writes, moves or renames anything inside it, and from then on refuses to write there at all (see
[Plans and safety](safety.md)).

```python
import niveuler as nl

lib = nl.scan(nl.example("folder"))
print(lib[["kind", "path", "w", "h", "dur_s"]])
```

The main columns:

| Column | Meaning |
|---|---|
| `path` | the file's path, relative to the folder |
| `kind` | `photo`, `video`, `audio` or `other` |
| `taken_at` | when it was taken: from the camera's metadata where there is any, otherwise the file's time |
| `w`, `h`, `orientation` | the picture's size, as it is meant to be seen (a phone's rotation applied) |
| `dur_s`, `fps` | length and frame rate of a clip or a sound |
| `id` | the SHA-256 of the file's contents, so a file keeps its id when it is renamed or moved |
| `error` | why a file could not be read, if it could not; it stays in the table rather than vanishing |

A second scan of the same folder is fast: files whose size and time have not changed are not read again.

## Filtering with pandas

The table is a plain `DataFrame`, so pandas does the choosing. Nothing niveuler-specific is needed:

```python
photos = lib[lib.kind == "photo"]
upright = lib[lib.h > lib.w]
recent = lib.sort_values("taken_at").tail(2)
print(len(photos), len(upright), len(recent))
```

## The `.nl` accessor

niveuler adds an accessor, `.nl`, to every `DataFrame` it makes, for jobs that need more than pandas: the full
paths, near-duplicate photos, scores and contact sheets.

```python
paths = lib.nl.paths()                 # absolute paths, in table order
groups = lib.nl.copies()               # groups of photos that look the same (burst shots, edits of one photo)
once = lib.nl.unique()                 # the table with one of each group kept
print(len(paths), groups, len(once))
```

## Looking at it

`nl.look(rows)` makes a numbered contact sheet. In a notebook it shows as a picture; elsewhere save it with
`.save("sheet.png")`.

```python
sheet = nl.look(lib[lib.kind != "audio"])
sheet.save("sheet.png")
```

## Scores

`lib.nl.scores()` judges how usable each photo and clip is, from 0 to 1, on sharpness, exposure and steadiness
(and faces, with `faces=True` and the optional face model). `nl.scoring.best_moment(path, seconds)` finds the best
stretch of a clip to cut in.

```python
print(lib.nl.scores().round(2))
start, score = nl.scoring.best_moment(nl.example("clip"), 2.0)
print(f"best 2 s start at {start:.1f} s (score {score:.2f})")
```

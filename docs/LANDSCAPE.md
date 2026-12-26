# What others do well, and what niveuler takes (2026-12-26)

The user asked to go through what other tools do and the approach that made seaborn great, and take the best of each into every phase. This is from what each project documents about itself; nothing here was benchmarked.

## seaborn: why it worked

| seaborn | What it means | niveuler |
|---|---|---|
| A tidy table in (`data=`, column names) | One shape of input that every function understands | The media table: one row per file, SHA-256 id, the same columns for photos, clips and sound (D2) |
| Good-looking defaults | Nobody should have to tune a plot to make it presentable | Titles readable over any picture, mixes at -14 LUFS, light that never clips, encode once (D23, D28, D29) |
| `set_theme` once | Style is set in one place, not repeated in every call | `nl.set_theme(...)` and `with nl.theme(...)` (D29) |
| Figure-level calls on top of axes-level ones | One line for the common job; the layer underneath stays reachable | `nl.title`, `nl.subtitle`, `nl.light` return plans built from `text`, `speech`, `effects` (D29) |
| `load_dataset` | Every example runs on anyone's machine | `nl.example("clip" / "song" / "photo" / "portrait" / "folder")`, made locally, no download (D29) |
| Returns objects you can keep working with | Axes, FacetGrid | Results with `str()` and `to_dict()`; plans you can read before `apply()` (D4, D6) |

## Other tools

| Tool | Best idea | Weak spot for personal films | niveuler |
|---|---|---|---|
| MoviePy | Clips as Python objects you compose | Re-encodes at every step, holds frames in memory, slow on long 4K | Compose as plans; FFmpeg encodes once (D23) |
| ffmpeg-python | Filter graphs from Python | Still FFmpeg's vocabulary; no judgement about the result | Used underneath, never the user's vocabulary |
| Remotion | A video as declarative, reviewable code | JavaScript and a browser renderer; graphics first, footage second | The edit as a timeline you can print, save as JSON and diff (D30) |
| OpenTimelineIO | One timeline format every editor reads | A format, not an editor | `Timeline.to_otio`, so Resolve opens the cut (D31) |
| Descript | Edit speech by editing its text | Closed, cloud | Local transcripts already timed by word; cutting by words is on the roadmap |
| CapCut templates | Cuts snapped to the beat | Templates look like templates | Beats, bars, phrases and drops from the song itself (D21) |
| auto-editor | Cut silences automatically | Only silence | Shots chosen by sharpness, exposure, steadiness and faces (D44); cutting silences is not built |

## What changed because of this

- D29: theme, examples, one-line calls.
- The example song found that a synthetic kick with no attack misleads beat tracking; the example now has a realistic attack, and its known tempo and drop are a test.

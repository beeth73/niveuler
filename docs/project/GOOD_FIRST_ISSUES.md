# Good first issues (drafts)

Drafts for issues a newcomer can finish in an evening or a weekend (#20). None is filed yet. Read
[CONTRIBUTING.md](https://github.com/beeth73/niveuler/blob/main/CONTRIBUTING.md) first: a failing test comes before
the change, `scripts/check.sh` runs what CI runs, and a change a user can see gets a line in the changelog. Run one
test file while you work, such as `pytest tests/test_layers014.py`.

## 1. A "hard light" blend for layers

- **Files:** `src/niveuler/_layers.py` (`BLENDS`), `tests/test_layers014.py`, `docs/howto/layers.md`
- **Done when:** `tl.layer(..., blend="hard light")` renders with FFmpeg's `hardlight` mode, a test compares the
  pixels of a flat layer over a flat picture with the expected value, and the guide lists the name.

## 2. An "in cubic" ease for layer keyframes

- **Files:** `src/niveuler/_layers.py` (`EASES`, `_eased` for FFmpeg's expression, `value_at` for the critic),
  `tests/test_layers014.py`
- **Done when:** the expression given to FFmpeg and `value_at` agree at several times, and the error for an unknown
  ease names the new one.

## 3. A new stone for 3D titles

- **Files:** `src/niveuler/scene.py` (`MATERIALS`), `tests/test_scene014.py`, `docs/howto/scenes.md`
- **Done when:** `nl.scene.title(..., stone="red sandstone")` is accepted, the recipe prints it, its cache key differs
  from sandstone's, and a still rendered in Blender is shown in the pull request. The recipe tests need no Blender.

## 4. An evening light for 3D titles

- **Files:** `src/niveuler/scene.py` (`LIGHTS`), `tests/test_scene014.py`, `docs/howto/scenes.md`
- **Done when:** `light="evening"` is a low sun from the right, described in its `about` text, with a still in the
  pull request.

## 5. Three-letter codes for more subtitle languages

- **Files:** `src/niveuler/text.py` (`ISO639_2`), a test beside the subtitle tests
- **Done when:** Nepali (`ne`), Sanskrit (`sa`), Assamese (`as`) and Odia (`or`) subtitles are tagged with their
  ISO 639-2 codes in the output file, read back with ffprobe.

## 6. The title card example saves without the write rules

- **Files:** `src/niveuler/text.py` (the module's docstring)
- **Why:** `text.card()` returns a plain Pillow image, so the `.save("title.png")` in the example writes without
  the check that keeps originals safe.
- **Done when:** the example saves through `nl.plan.check_write`, or says plainly that Pillow's `save` is unchecked,
  and a test runs the example.

## 7. A tiled HEIC sample

- **Files:** `tests/data/`, `tests/test_formats.py`, `tests/conftest.py`
- **Why:** phones write HEIC as a grid of tiles; the stored sample has one.
- **Done when:** a small synthetic tiled HEIC (no real photograph) is stored, with how it was made, and a test checks
  that the whole picture is decoded, skipping by capability where FFmpeg cannot.

## 8. Clips with known faults for the critic

- **Files:** a new `scripts/test_clips.py`, `tests/`
- **Done when:** the script makes short generated clips, each with one known fault (a black stretch, a frozen picture,
  a flash), and a test shows `nl.critique.review` reports that fault and nothing on a clean clip. No real media.

## 9. Installing on a clean Windows or Linux machine

- **Files:** `docs/using/install.md`, `docs/using/troubleshooting.md`
- **Done when:** someone has followed [Your first hour](../using/first-hour.md) on a machine without FFmpeg, and every
  step that failed or confused is fixed in the docs or filed as a bug with the output of `niveuler doctor`.

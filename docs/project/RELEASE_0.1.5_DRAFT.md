# Release notes for 0.1.5 (draft)

A draft from the CHANGELOG's `[Unreleased]` section, as of dev-mac 9009f8f. It has no release
name or theme: the maintainer chooses them. Add what lands after these commits, and check every line against the
final CI run.

Most new features are minimum viable versions: they do one useful thing, and say what they do not yet do. Their new
names are Provisional in the [public API](API.md).

## Hardening

- Saving a contact sheet or grade preview over a hard link to an original changed the original. Every save now writes
  a new file and renames it into place.
- What an agent sends is bounded (list lengths, text length, nesting, total size, request and batch size) before any
  work starts.
- A timed-out or interrupted FFmpeg run now ends the whole process tree, not only the program niveuler started.
- Each review issue says what it rests on: a measurement, an editorial rule of thumb, or a model's opinion.
- New tests at the MCP boundary: links and `..` out of the allowed folders, and instructions hidden in file names,
  speech or metadata.
- HDR and wide-gamut clips are refused on FFmpeg older than 8 instead of being labelled Rec.709.
- A `with nl.theme(...)` block now belongs to the thread or task that opened it.
- A picture in a folder such as `50% off` is read on FFmpeg 9.
- Models and connectors warn that they are experimental when used; they get no new features until tried against a
  real service.
- The 0.1.5 modules listed in `pyproject.toml` are held to mypy's strict rules.
- The documentation claims only what is tested. In particular, no import into Resolve, Premiere or Final Cut has
  been tried.
- CI installs the built wheel and uses it as a user would, and runs tests it used to skip.

## New, by issue

| Issue | What is new (minimum viable) | Not yet |
|---|---|---|
| #5 How a release is judged | pass criteria written down; a script comparing frames with stored ones | the test set, measurements, stored frames, reviewers |
| #6 Newcomers | `niveuler doctor` says what works feature by feature and lists FFmpeg's hardware encoders; a first-hour page; how to deliver at 24 fps; new how-to guides | example clips, a published docs site, GPU, core and memory report, hardware drafts |
| #7 Sync and multicam | `nl.sync` matches videos to recordings by sound and lists what did not match; `nl.multicam` cuts between angles over one sound | choosing angles by what is in them |
| #8 Captions | `nl.captions.check`; two languages in one subtitle file | SCC, matched weight of the two scripts when burned in |
| #9 Vow and consent | `tl.vow` holds the cut to your rules, and the review notes each break; `tl.consent` makes `tl.plan` refuse a file of someone who said no | the vow in the manifest or binding the agent tools and recipes, a consent column, faces |
| #10 Speed, titles, cleanup | speed, reverse, freeze; `tl.title_spot`; denoise and wind with what was removed | ramps, timing to music, sound kept in pitch |
| #11 Holds and rhythm | holds, breathe, reveal, rhythm table, intensity curve for shot lengths | the curve driving sound and colour, rhythm per act |
| #12 Proposals | transitions with reasons, rhyming shots, colour story, kuleshov, `tl.snap("against")` and a note when nearly every cut is on a beat | movement matches, grading along an arc |
| #13 Sound that leads | proposed J cuts, chosen silence, a drop-out before a shot, a note on wall-to-wall music | L cuts proposed, cutting music to picture, the rising drone, all but one sound ducked |
| #14 Cues | anchored cues, prompt book, music cue sheet, chapter cues, a pada between spoken parts, one look held across shots | fading between looks over a count, acts and curtain calls, chapters in the delivered file, show report |
| #15 Speech and words | verses timed from taps; a mixed transcript labelled by script | better recognition of mixed speech, a tapping screen |
| #16 Performances | takes side by side, an integrity report, repeats meant as repeats, `nl.answer` for two performers | aligning two nights, more than two performers, self-tapes |
| #17 Pipeline | selects and stringouts, client notes, the konte, openers to compare | turnovers, delivery to a spec, dailies |
| #18 Masks | shapes and keys without a model; a pop-up book move over a still | moving masks, selective grade, slides, depth, model masks |
| #19 Archive | restoration records, museum labels, photographs ordered by year | speed and tonic correction of transfers |
| #20 Good first issues | drafted | filed |
| #22 CI | fonts and optional packages installed; an optional Blender job | a camera RAW sample, a weekly Blender run, a skip-count check |

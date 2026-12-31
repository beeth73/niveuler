# Release notes for 0.1.5 (draft)

A draft from the CHANGELOG's `[Unreleased]` section, as of dev-mac 1b5fb3b. It has no release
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
| #6 Newcomers | `niveuler doctor` says what the computer is, what works feature by feature and FFmpeg's hardware encoders; a first-hour page; how to deliver at 24 fps; new how-to guides | example clips, a published docs site |
| #7 Sync and multicam | `nl.sync` matches videos to recordings by sound and lists what did not match; `nl.multicam` cuts between angles over one sound, in turn or, with `by="sound"`, to whoever is sounding | keeping accompanists in frame by detection |
| #8 Captions | `nl.captions.check`; two languages in one subtitle file; SCC; no break inside a conjunct; a check that two fonts look about as heavy | SCC checked against a broadcast decoder |
| #9 Vow and consent | `tl.vow` holds the cut to your rules, the review notes each break and the agent tools refuse one without a reason; `tl.consent` makes `tl.plan` refuse a file of someone who said no; a consent column in the media table; a note for a face nobody agreed to | telling who is in the frame |
| #10 Speed, titles, cleanup | speed, reverse, freeze; `tl.title_spot`; denoise and wind with what was removed; ramps and pitch-kept speed | titles following space |
| #11 Holds and rhythm | holds, breathe, reveal, rhythm table and by act, intensity curve for shot lengths and measured over sound and colour; an intensity report on the cut (`tl.intensity_report`) | a drawn curve moving sound and colour |
| #12 Proposals | transitions with reasons, rhyming shots (also by movement), colour story, kuleshov, `tl.snap("against")`, a grade arc per shot; the arc applied to the grade (`tl.grade_arc`) | judgement on real footage |
| #13 Sound that leads | proposed J and L cuts, chosen silence, a drop-out before a shot, one bar cut or repeated, a rising drone, all but one sound ducked, a note on wall-to-wall music | judgement by ear on real material |
| #14 Cues | anchored cues, prompt book, music cue sheet, chapters written into the file, a pada between spoken parts, a look held across shots and faded in, acts with an interval card, show report, curtain-call cards | use at a real performance |
| #15 Speech and words | verses timed from taps (in a terminal with `nl.captions.tap`), captions kept off faces, a mixed transcript labelled by script; mixed speech heard a stretch at a time | a change of language inside a sentence; measurement on real speech |
| #16 Performances | takes side by side, an integrity report, repeats meant as repeats, `nl.answer` for two or more performers, two nights lined up by sound, a self-tape check | judgement on real performances |
| #17 Pipeline | selects and stringouts, client notes, the konte, openers, a note on an empty opening, a textless copy, M&E stem, `tl.deliver` with a QC sheet and an optional leader, dailies; turnovers with handles; delivery to a spec you type | AAF or OMF; a built-in broadcaster's spec |
| #18 Masks | shapes and keys without a model, moving masks, a cut from a still, compositing passes, mask records in the manifest, a pop-up book move; on stills, a title behind the subject, background blur, a grade apart, double exposure; a gallery walk (`tl.gallery_walk`) | masks that follow video, depth, model masks |
| #19 Archive | restoration records, museum labels, photographs by year, a label table, speed and pitch correction of a transfer | a check of cleanup on real drones and organ |
| #20 Good first issues | drafted | filed |
| #22 CI | fonts and optional packages installed; an optional Blender job and a weekly run; a skip-count check; the FFmpeg formats of each runner printed | a camera RAW sample |

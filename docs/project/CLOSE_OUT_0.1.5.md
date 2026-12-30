# Closing the 0.1.5 issues

The rule: an issue closes only after the final `dev-ci` CI run passes, with a comment citing its commits. This page is
the plan for that day. Nothing here closes anything.

Written from dev-mac 9009f8f and the issue comments. Work done after 9009f8f is not in it: before closing, run `git log v0.1.4..dev-ci --grep '#N'` and update the row.

## What the final run must show, for every issue

- CI on `dev-ci` is off on purpose: the maintainer's choice until the work is stable. The final run is the pull
  request from `dev-ci` to main, and the maintainer decides when to open it.
- `fast`, all four `test` jobs, `consumer` and `audit` (with the strict docs build) are green.
- The test files named below ran and were not skipped on at least one job (read the `-ra` skip list).
- `blender` is optional and does not block; read its result anyway.

## Issues

"Close" means close after the run, and move what is left to a new issue. "Keep open" means an item of the issue has
no version at all, or the main part of it is missing.

| Issue | Commits | Tests the run must show | Verdict | Left over |
|---|---|---|---|---|
| #5 | 7ebe24f | test_reference015 | Keep open | test set, measurements, reference frames, reviewers |
| #6 | c127a91, e091e47, e8c56da, b514166 | test_doctor015, test_small015, test_docs | Keep open | example clips, docs site, GPU, core and memory report, hardware drafts |
| #7 | e0eeffc | test_sync015, test_docs (sync page) | Close | angles chosen by content, keeping accompanists in frame |
| #8 | 24877da, bf538c3 | test_captions015 | Close | SCC, matched weight and line breaks in burned two-script text |
| #9 | 65c39d6, 406ec38, e8c56da, 9009f8f | test_consent015, test_wiring015, test_small015, test_leftovers015, test_docs (consent page) | Close, if the maintainer accepts that the manifest part moves | the vow in the manifest and binding agent tools and recipes, consent column, faces, named shared vows |
| #10 | d611d84, 7088d9b, 2e79876 | test_cleanup015, test_speed015, test_titlespot015 | Close | ramps, timing to music, pitch kept, titles following space |
| #11 | bfb9ee1 | test_holds015 | Close | curve for sound and colour, rhythm per act, a drawn rhythm |
| #12 | 5c45210, 406ec38, b514166, 5409baf, 9009f8f | test_proposals015, test_small015, test_leftovers015 | Close | movement matches, grade arc |
| #13 | 98e87f5, 9009f8f | test_soundlead015, test_leftovers015 | Keep open | cutting music to picture, proposed L cuts, the rising drone, ducking all but one sound |
| #14 | 406ec38, 9009f8f | test_cues015, test_leftovers015, test_docs (cues page) | Keep open | a fade between looks over a count, acts and curtain calls, chapters in the file, show report |
| #15 | 24877da, bdc670b | test_speech015, test_captions015 | Close, saying plainly that recognition is unchanged | mixed speech recognised as spoken, a tapping screen, keeping text off faces |
| #16 | b7e9847, 406ec38, 521c418, 9009f8f | test_performance015, test_leftovers015 | Keep open | aligning two nights, more than two performers, self-tapes |
| #17 | d371037, 2e79876, 406ec38, e8c56da | test_pipeline015, test_wiring015, test_small015 | Keep open | turnovers, delivery to a spec, dailies, note on an empty opening |
| #18 | 38755e2, d7f5d64 | test_masks015, test_book015, test_docs (book page) | Keep open | keyframed masks, slides, compositing, depth, model masks, gallery walk, masks in the manifest |
| #19 | 00f5d3f, e8c56da | test_archive015, test_small015 | Keep open | speed and tonic correction, denoise checked on drones and organ |
| #20 | 2ac6975 | none (a document) | Keep open until the drafts are filed | filing and labelling, which needs the maintainer |
| #21 | the audit comment | every row above | Close last, once each of #5 to #20 is closed or has its leftovers filed | |
| #22 | 9023fa5, e3d7445, 7407cdc | test_ci015; the Windows FriBiDi step and the Blender job have never run on CI | Keep open | camera RAW sample, weekly Blender run, skip-count check, format list per runner |

The hardening work (a3b8dd1, 779a695, 00dc533, 758f360, 53ea217, c57a828, 40244e4, 6809118, 9a170e4) belongs to no
issue; the release notes carry it.

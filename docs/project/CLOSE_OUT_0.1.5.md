# Closing the 0.1.5 issues

The rule: an issue closes only after the final `dev-ci` CI run passes, with a comment citing its commits. This page is
the plan for that day. Nothing here closes anything.

Written from dev-mac 1b5fb3b and the issue comments, with the later commits listed below (to 2c86cfb). Before closing, run `git log v0.1.4..dev-ci --grep '#N'` once more.

## What the final run must show, for every issue

- CI on `dev-ci` is on again since 1b5fb3b; run 52920545905 (617327f + c8f5db4) passed every job, Blender included. The final run is the pull
  request from `dev-ci` to main, and the maintainer decides when to open it.
- `fast`, all four `test` jobs, `consumer` and `audit` (with the strict docs build) are green.
- The test files named below ran and were not skipped on at least one job (read the `-ra` skip list).
- `blender` is optional and does not block; read its result anyway.

## Issues

"Close" means close after the run, and move what is left to a new issue. "Needs the maintainer" names what only
they can give; the rest of that issue is done.

| Issue | Commits | Tests the run must show | Verdict | Left over |
|---|---|---|---|---|
| #5 | 7ebe24f, 730ab15 | test_reference015, test_reference_stills015 | Needs the maintainer: the go to download the test set, reviewers, and a look at a film's stored frames | pass criteria measured on the set |
| #6 | c127a91, e091e47, e8c56da, b514166, 80d5d1b | test_doctor015, test_small015, test_machine015, test_docs | Needs the maintainer: example clips, and publishing the docs site | the hardware report has not been run on macOS or Windows |
| #7 | e0eeffc, b476aeb | test_sync015, test_choose015, test_docs (sync page) | Close | keeping accompanists in frame by detection; not tried on real performances |
| #8 | 24877da, bf538c3, fe162e1, eba48db, 4bd4ce1 | test_captions015, test_scc015, test_graphemes015, test_burnplace015 | Close | SCC not read by a broadcast decoder |
| #9 | 65c39d6, 406ec38, e8c56da, 9009f8f, 3ab25e4, acb4f50, 5013e77, 9a2c928 | test_consent015, test_consent_mark015, test_wiring015, test_vowtools015, test_docs (consent page), test_last015 | Close | faces are found, not recognised; an agent that edits the cut's file can remove a vow |
| #10 | d611d84, 7088d9b, 2e79876, 90171d9 | test_cleanup015, test_speed015, test_titlespot015 | Close | titles following space; not judged on real material |
| #11 | bfb9ee1, 112ac2e, ca040b9, 4b3482d, a1d298d | test_holds015, test_actrhythm015, test_intensity015, test_leftovers015 | Close | a drawn curve moving sound and colour |
| #12 | 5c45210, 406ec38, b514166, 5409baf, 9009f8f, 9d6c88b, 2eff78e, a1d298d | test_proposals015, test_small015, test_leftovers015, test_motion015, test_arc015 | Close | movement matches and arc tried on synthetic data |
| #13 | 98e87f5, 9009f8f, 9b9a7b3, 604c0bb, effb957, fc1fd38 | test_soundlead015, test_leftovers015 | Close | joins and drone not judged by ear on real material |
| #14 | 406ec38, 9009f8f, 8b4eda3, 579a0c3, ea50e54, ca040b9, 90171d9 | test_cues015, test_leftovers015, test_showreport015, test_wiring_l14, test_docs (cues, acts pages), test_speed015 | Close | a show report has not been used at a performance |
| #15 | 24877da, bdc670b, a0c6812, 4bd4ce1, becb92a, d49d596 | test_speech015, test_captions015, test_place015, test_tap015, test_burnplace015, test_last015 | Close, saying plainly that mixed speech is not measured | a change of language inside a sentence |
| #16 | b7e9847, 406ec38, 521c418, 9009f8f, 9c39247, 0ca01c0 | test_performance015, test_leftovers015, test_nights015, test_turns015 | Close | alignment and self-tape checks tried on synthetic data only |
| #17 | d371037, 2e79876, 406ec38, e8c56da, 7904477, f1686bc, ca040b9, a20c529, df6538f, 2bd329b, 1018b05 | test_pipeline015, test_wiring015, test_small015, test_dailies015, test_opening015, test_leftovers015, test_last015 | Close | no AAF or OMF; no named broadcaster's spec; not tried in an editing suite |
| #18 | 38755e2, d7f5d64, a1c2274, 082ca47, 61cb054, df6538f, 730ab15, a1d298d | test_masks015, test_book015, test_masks_moving015, test_mask_records015, test_passes015, test_docs (book, masks pages), test_last015, test_reference_stills015, test_leftovers015 | Needs the maintainer: the go to download models (benchmark, subject masks, 2.5D depth) | masks that follow a moving subject |
| #19 | 00f5d3f, e8c56da, 5bca31d, f3605b2, 9ecf890 | test_archive015, test_small015, test_archive_table015, test_pitch015, test_denoise015 | Close | cleanup not judged by ear on real drones and organ |
| #20 | 2ac6975 | none (a document) | Needs the maintainer: the go to file the drafted issues |  |
| #21 | the audit comment | every row above | Close last, once each of #5 to #20 is closed or has its leftovers filed |  |
| #22 | 9023fa5, e3d7445, 7407cdc, 9a17362, f28bb6c, 5890ee4 | test_ci015, test_skips015, test_formats015; the Windows FriBiDi step and the Blender jobs have never run on CI | Needs the maintainer: a camera RAW sample (a download or a file of yours) | the Windows FriBiDi step and the Blender jobs have never run on CI |

The hardening work (a3b8dd1, 779a695, 00dc533, 758f360, 53ea217, c57a828, 40244e4, 6809118, 9a170e4) belongs to no
issue; the release notes carry it.


## Commits after 1b5fb3b, by issue

| Commit | What | Issues |
|---|---|---|
| e5afd15, 7b1e1d2 | close-out and release draft; skip limit set to 22, all expected | #11, #12, #18, #22 |
| 255ef89, a6613f0 | the first full dev-ci runs fixed: FriBiDi on macOS and Windows, Python 3.10, Windows types, Blender 4.5 and 5 compositor, goldens committed | #22 |
| 617327f | OTIO carries speed, reverse, ramps and freeze as time effects; CI on pinned FFmpeg 8.1 and Blender 5.3.1; Windows path fixes | #10, #17, #22 |
| c8f5db4 | licence notice on the FFmpeg script; a second colon refused on Python 3.14 (found on Linux) | #22 |
| fbfef72 | Blender: a stall watchdog instead of a time limit (found running a notebook on Iris Xe graphics) | #18 |
| daa0952 | `NIVEULER_BLENDER_GPU`, Blender frame bars, bars in Jupyter, doctor explains Blender's graphics | #6, #18 |
| 2c86cfb | the Devanagari carving golden skips without text shaping (found by a no-shaping run) | #22 |

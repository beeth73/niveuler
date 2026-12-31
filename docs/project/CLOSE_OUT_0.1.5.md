# Closing the 0.1.5 issues

The rule: an issue closes only after the final `dev-ci` CI run passes, with a comment citing its commits. This page is
the plan for that day. Nothing here closes anything.

Written from dev-mac df6538f and the issue comments. Work done after df6538f is not in it: before closing, run `git log v0.1.4..dev-ci --grep '#N'` and update the row.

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
| #6 | c127a91, e091e47, e8c56da, b514166, 80d5d1b | test_doctor015, test_small015, test_machine015, test_docs | Keep open | example clips, a published docs site; the hardware report has not been run on macOS or Windows |
| #7 | e0eeffc, b476aeb | test_sync015, test_choose015, test_docs (sync page) | Close | keeping accompanists in frame by detection; not tried on real performances |
| #8 | 24877da, bf538c3, fe162e1, eba48db, 4bd4ce1 | test_captions015, test_scc015, test_graphemes015, test_burnplace015 | Close | SCC not read by a broadcast decoder |
| #9 | 65c39d6, 406ec38, e8c56da, 9009f8f, 3ab25e4, acb4f50, 5013e77 | test_consent015, test_consent_mark015, test_wiring015, test_vowtools015, test_docs (consent page) | Close, if the maintainer accepts that faces and recipes move | recipes not bound, faces; an agent that edits the cut's file can remove a vow |
| #10 | d611d84, 7088d9b, 2e79876 | test_cleanup015, test_speed015, test_titlespot015 | Close | ramps, timing to music, pitch kept, titles following space |
| #11 | bfb9ee1, 112ac2e, ca040b9, 4b3482d | test_holds015, test_actrhythm015, test_intensity015 | Close | the intensity curve is computed but not in the timeline; a drawn rhythm moving sound and colour |
| #12 | 5c45210, 406ec38, b514166, 5409baf, 9009f8f, 9d6c88b, 2eff78e | test_proposals015, test_small015, test_leftovers015, test_motion015, test_arc015 | Close | the grade arc is computed but not applied by the grade |
| #13 | 98e87f5, 9009f8f, 9b9a7b3, 604c0bb, effb957, fc1fd38 | test_soundlead015, test_leftovers015 | Close | joins and drone not judged by ear on real material |
| #14 | 406ec38, 9009f8f, 8b4eda3, 579a0c3, ea50e54, ca040b9 | test_cues015, test_leftovers015, test_showreport015, test_wiring_l14, test_docs (cues, acts pages) | Keep open | `tl.acts(bows=)` does not put the curtain-call cards on the cut |
| #15 | 24877da, bdc670b, a0c6812, 4bd4ce1, becb92a | test_speech015, test_captions015, test_place015, test_tap015, test_burnplace015 | Close, saying plainly that recognition is unchanged | mixed speech recognised as spoken |
| #16 | b7e9847, 406ec38, 521c418, 9009f8f, 9c39247, 0ca01c0 | test_performance015, test_leftovers015, test_nights015, test_turns015 | Close | alignment and self-tape checks tried on synthetic data only |
| #17 | d371037, 2e79876, 406ec38, e8c56da, 7904477, f1686bc, ca040b9, a20c529, df6538f | test_pipeline015, test_wiring015, test_small015, test_dailies015, test_opening015, test_leftovers015 | Keep open | a named broadcaster's spec; picture turnovers with handles |
| #18 | 38755e2, d7f5d64, a1c2274, 082ca47, 61cb054, df6538f | test_masks015, test_book015, test_masks_moving015, test_mask_records015, test_passes015, test_docs (book, masks pages) | Keep open | selective grade, slides, depth and model masks, gallery walk, caching |
| #19 | 00f5d3f, e8c56da, 5bca31d, f3605b2 | test_archive015, test_small015, test_archive_table015, test_pitch015 | Keep open | denoise on drones and organ: see test_denoise015; clean()'s default rumble filter takes 2.3 dB from 55 Hz |
| #20 | 2ac6975 | none (a document) | Keep open until the drafts are filed | filing and labelling, which needs the maintainer |
| #21 | the audit comment | every row above | Close last, once each of #5 to #20 is closed or has its leftovers filed | |
| #22 | 9023fa5, e3d7445, 7407cdc, 9a17362, f28bb6c, 5890ee4 | test_ci015, test_skips015, test_formats015; the Windows FriBiDi step and the Blender jobs have never run on CI | Keep open | a camera RAW sample |

The hardening work (a3b8dd1, 779a695, 00dc533, 758f360, 53ea217, c57a828, 40244e4, 6809118, 9a170e4) belongs to no
issue; the release notes carry it.

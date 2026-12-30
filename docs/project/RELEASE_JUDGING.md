# How a release is judged

0.1.4 was judged by its tests, a code review and its film. From 0.1.5 each feature also has a pass criterion: what
is measured and the number it must reach ([issue #5](https://github.com/beeth73/niveuler/issues/5)).

Two limits of this first version. The criteria below were written **after** most of the 0.1.5 features were built,
not before, as the plan asks; from the next release they are written first. And the theme-blind test set does not
exist yet, so "on the set" means: once it does. Until then each criterion is checked on niveuler's own examples and
made-up signals, which shows that a feature does what it says, not that it does it well on hard material.

## Pass criteria for 0.1.5

| Feature | Measured | Passes when |
|---|---|---|
| Holds and rhythm (#11) | length of the film before and after `reveal`; notes on a declared hold | same length within one frame; no critic note on a held shot |
| Sound that leads (#13) | `prelap()` without arguments; volume inside a chosen silence | the timeline is unchanged; silence is below -60 dBFS |
| Sync and multicam (#7) | offset found for recordings shifted by a known amount | within one frame (40 ms at 25 fps); unrelated files are listed, never matched |
| Cleanup (#10) | noise floor in a pause, before and after `denoise`; level of a held tone | floor down by at least 6 dB; the tone changes by less than 1 dB |
| Captions (#8) | planted faults in a subtitle file; a clean file | every planted fault named; no note on the clean file |
| Mixed speech (#15) | script label of Devanagari, Latin and mixed segments | all correct; recognition itself is not judged |
| Verses by tapping (#15) | cue times against the taps | equal to the taps, to the millisecond |
| Archive (#19) | photograph pixels in a label; the manifest after saving and loading | no text on the photograph, never enlarged; the record is unchanged |
| Consent (#9) | a cut using a file marked "no", also under another name | refused every time; nothing written |
| Proposals (#12) | the timeline after proposing; after accepting | unchanged by proposing; only accepted dissolves applied |
| Hardening | the security, agent-limit and theme tests | all pass, with no new skips |

On the test set, when it exists, each feature is also run over every item it applies to, before and after: no crash,
no refusal without a reason a person can act on, and the counts above reported with their denominators.

## Reference frames

`scripts/reference_frames.py` takes frames from a film at fixed times and compares them with stored ones by SSIM
(8 x 8 windows, each of red, green and blue, the worst channel counts). The default tolerance is 0.98, a starting
value that has not been calibrated. Frames are stored and compared on one machine, because another FFmpeg can draw
them slightly differently, so none are committed yet.

```{code-block} bash
python scripts/reference_frames.py refs/ --update     # before the change: store, and look at what was stored
python scripts/reference_frames.py refs/              # after it: compare
```

## Candidate sources for the test set

Nothing here has been downloaded; downloading needs the maintainer's go. The licences are written from general
knowledge and **have not been checked online**: read each item's own page, and record its licence, before using it.

| Source | For | Licence to expect | Watch for |
|---|---|---|---|
| Wikimedia Commons | crowds, animals, water, night, Devanagari in the frame, sung voice and tabla | per file: public domain, CC0, CC BY, CC BY-SA | CC BY-SA carries over to films made from it |
| NASA image and video library | night, water, hard motion | mostly not under copyright in the United States | logos and identifiable people have their own limits |
| Library of Congress, "Free to Use and Reuse" | archival photographs and film | listed as free to use | check the rights statement on each item |
| Internet Archive (Prelinger and others) | archival transfers | per item | uploader claims are not proof; old Indian recordings need their term checked |
| Blender open movies | drawn and rendered animation | CC BY | credit as each film asks |
| The Met and Rijksmuseum open access | paintings, objects, hard texture | CC0 for open-access items | only items marked open access |
| Freesound | wind on a voice, applause, live halls | per file: CC0, CC BY, CC BY-NC | leave the NC files out |
| Musopen | recorded music | per item | it is mostly Western classical |
| Xiph.org test media | standard hard video clips | differs from clip to clip | some are for research only |

Backlit faces, hair against sky, shaky portrait phone video, an unaccompanied alaap and a stage performance are the
hardest to find under an open licence. Recording them for the set, with consent written down (`nl.consent`), may be
the honest way.

## Reviewers

Reviewers who have not seen a release's theme check each feature on the set. None has been asked yet.

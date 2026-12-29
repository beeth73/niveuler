# Craft reviews for 0.1.4 (2026-12-29)

Before 0.1.4 was built, its plan was read by eight reviewers: an outside engineering reviewer, a creative, and six
voices from craft traditions. This page keeps what they asked for, so the roadmap's choices can be traced back to
them. The 0.1.4 demo theme was kept from all of them.

**These reviewers were not real.** Every one of them, the engineering reviewer and the creative included, was an AI
persona: a fictional voice written to stand for a tradition of practice, so the plan could be tested against points
of view its author lacks. None is a real person, and none speaks for a real organisation, school, company or
production. Names such as NYFA (the New York Film Academy) and Broadway label a tradition only. No such organisation
took part, was consulted, or endorses niveuler. What the personas asked for is inspiration for the plan, not
anyone's statement.

## Where all six traditions agreed

1. **Reproducible, always.** The same inputs and choices give the same film, frame for frame. Variety comes only
   from a seed the person sees, never from defaults that drift from film to film.
2. **Machines propose, people choose.** No transition, take or trim is picked silently. The critic objects and never
   forbids, gives measurable reasons rather than claims about feelings, and says which tradition a rule comes from.
3. **Time is anchored to meaning, not to seconds.** Frames and koma, timecode, a word or a breath, the sam of a
   tala, the landing of a taan.
4. **The performance and the silence are protected.** Breaths, pauses, holds, room tone and the hush of a hall are
   never trimmed as "dead air" unasked.
5. **Dynamics are the drama.** A blanket loudness target must not flatten a quiet film or a tabla's attack.
6. **What is not real is disclosed in the film,** not only in the manifest: generated sound, restoration, altered
   pictures.
7. **The gallery walk was rejected by four of six:** it turns pictures into props. Go into the picture instead.
8. **The test set was Western-only:** no tabla, harmonium, alaap, live hall, archival transfer or Devanagari in the
   frame.

## Japanese anime and manga

Time counted in koma on a timesheet (seconds+koma); ma, the declared hold the critic leaves alone; camera slides in
whole-pixel steps on twos with named slow-in and slow-out, so stills keep their brushwork; the multiplane (BOOK):
foreground levels cut with shape masks sliding faster than the background, parallax with no model; satsuei passes
(diffusion on highlights, a para gradient, a shadow level, an add blend), with the "effects only add light" rule
replaced by "nothing changes what was filmed without a manifest entry"; cutting the music to the picture (drop a
bar, extend a phrase); silence a few koma before the impact; panel rhythm and the page turn (`tl.reveal`).
Big idea: the e-konte and timesheet as the source of truth in both directions (`tl.konte()`, `nl.from_konte()`).

## European auteur cinema

Montage as collision: an "illustration" note when picture and music always agree, `snap("against")`, a Kuleshov
test; duration as material (`tl.hold(shot, until="spent")`), long takes never flagged; no camera motion on artworks
by default; silence as a hard cut, and a note when music covers the whole film; generated or altered material
disclosed by an end card; a consent column for real people's faces. Big idea: the vow (`nl.vow(...)`): rules an
author binds themselves to, policed by the critic and certified in the manifest.

## NYFA and Los Angeles circles

Source timecode and frame rates (23.976, 24, 29.97 drop-frame), refused when mixed without a conform; selects and
stringouts with ratings and tags; sound synced by waveform; OTIO import, EDLs with handles, colour and sound
turnovers, M&E stems and textless versions; client notes imported as open items; versions with lineage and change
lists; delivery to a spec with a QC sheet; music cue sheets; caption checks (reading rate, line length, no caption
across a cut); A/B openers and a note on an empty first three seconds. Big idea: `niveuler dailies`, the overnight
assistant editor that hands an editor synced, binned, transcribed selects in the morning.

## Broadway and the stage

The performance as the unit: breaths and pauses in the transcript, protected; cues anchored to a word or a breath,
moving when the word moves, printed as a cue sheet; light as a state across shots, faded over a count; the voice
leads the live mix; multicam with one continuous sound; takes aligned by transcript for a person to choose; acts,
bows and applause respected; self-tape checks. Big idea: call the film like a show, every event a cue, every review a
stage manager's report. What wins performers over: a performance-integrity report for each of them.

## Marathi cinema

Tala, not beat: cycles, sam and khali, with confidence stated and a question asked when unsure; alaap cut on the
held note (nyas); laya that speeds up, followed by the cut; jugalbandi cut to whoever plays; the actor's pause
protected; two-script subtitles (Marathi above, English below) that never split a conjunct, and mixed
Marathi-English speech kept as spoken; archival photographs restored openly, captioned off the image, ordered by
year; song sections as acts. Big idea: find tihais and treat the third landing on the sam as the strongest cut.

## Marathi sangeet natak

The singer is the clock: a tempo map that follows the voice, never cutting inside a taan; a pada set inside spoken
drama; once-more renditions, and lines woven from different nights with the night of each recorded; the audience
as a track that cleanup leaves alone; long nights in acts with chapters; archival transfers corrected for speed and
tonic, denoised without losing the drone; verses timed by tapping along to the person's own text, since sung
Marathi defeats transcription. Big idea: the performance as the master clock.

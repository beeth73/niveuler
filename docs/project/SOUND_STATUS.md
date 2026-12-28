# Sound in 0.1.3: where it stands

Status of the sound part of 0.1.3, as of 2026-12-28 (updated the same day, after effects, AC-3, the surround critic, made sounds and spatial sound). The full list, with the rest of 0.1.3, is in the
[roadmap](ROADMAP.md); each finished item has a decision entry in [DECISIONS](DECISIONS.md).

**All 10 items done**, spatial sound (the stretch goal) and the showcase notebook included. Released in 0.1.3 (*Moonlight*). Work was on the `dev` branch; `main` stayed at 0.1.2 until it shipped.

## Done

| Item | What it gives | Decision |
|---|---|---|
| Channel layouts | mono, stereo, quad, 5.1 and 7.1 through reading, mixing, metering, limiting and writing; theme `channels`; the `cinema` preset (5.1, -24 LUFS); voices in the centre speaker | D63 |
| 5.1 delivery | six AAC channels in .mp4; multichannel WAV and FLAC tagged with their speakers | D63 |
| Showcase notebook and effects on a cut | `docs/notebooks/room.ipynb`: a 5.1 film with made sounds moving round the room, four deliveries; `Timeline.sound` puts effects on a cut | D73 |
| Spatial sound | `nl.spatial`: AmbiX for 360-degree video (from a mix, or one sound at any direction and height) and a binaural render for headphones (a spherical head, or your own measured HRTFs since D76) | D72 |
| Sounds made by models | `nl.sfx.generate` (ElevenLabs, Stable Audio, or a local server) and `nl.sfx.foley` from a shot's picture; cached, placed by the hit, licence in the credits; tested against imitations only | D71 |
| Surround critic | silent speakers, phase, cancelling in the fold-down, the LFE (above 120 Hz, bass only there), the fold-down's loudness and peak; `review().channels`; the mixer holds the fold-down under the ceiling | D70 |
| AC-3 and fold-down | AC-3 and E-AC-3 (theme `audio_codec`) with dialogue and downmix levels set to the mix; `max_channels` folds a wider mix down for stereo-only places such as Instagram, before loudness | D69 |
| Tracks, buses and stems | `place(track=)`, `Mix.track()` with volume, mute, solo and volume automation; each bus as a stem; `Timeline.stems_plan()` | D64 |
| Panning and moving sounds | `place(pan=)` by angle or name ("rear left"), or keyframes for a sound that moves; equal-power, LFE untouched | D64 |
| Effects | EQ, high and low cuts, shelves, compressor, gate, de-esser, reverb (five rooms), delay; named settings; on tracks, buses and a cut's tracks (`tl.effects`) | D66 |
| Added after the list | every common sound format out (MP3, AAC/M4A, ALAC, AIFF, Opus); narration with ducking only where it speaks, and captions; J and L cuts; a room in the rear speakers; your own measured head responses; sound effects the music hides named in the notes | D76 |

All measured, none yet listened to on a surround system.

## Left

Nothing on this list. Not done anywhere: listening on a real 5.1 system and on headphones.

Out of scope for 0.1.3: Dolby Atmos and a visual mixer.

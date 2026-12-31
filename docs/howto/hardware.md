# Settings for your computer

`niveuler doctor` starts with what the computer is: processor, cores, memory and graphics, where the system says.
A graphics processor in that list does not mean anything uses it; the list of hardware encoders further down says
what niveuler would use.

These are drafts: starting points worked out from what the settings do, not from timings. Nothing here promises a
speed. Measure on your own cut before you rely on any of them.

## Any computer

- Look at a cut as a draft first: `tl.plan("look.mp4", draft=True)` renders 640 pixels on the long side, without the
  checks. Render in full when the cut is settled.
- Read the plan before applying it: it names every step, and nothing is written until you apply it.
- Keep the originals and the cache on a local disk with room to spare. `NIVEULER_CACHE` moves the cache.

## A laptop with 16 GB or less

- Close other heavy programs, and run one render or one model at a time.
- `NIVEULER_SHOT_CACHE_GB` caps the rendered shots kept for the next render; set it lower when the disk is small.
- `NIVEULER_MAX_AUDIO_BYTES` caps the memory one audio array may take (2 GiB unless you say).
- For transcripts, point `NIVEULER_WHISPER_MODEL` at a smaller model: a larger one needs more memory.
- A thin or fanless machine slows itself when hot. Give it air, keep it plugged in, and leave long renders for when
  you are not using it.

## A slow or older computer

- `NIVEULER_FFMPEG_TIMEOUT` (seconds) gives each FFmpeg run longer than niveuler allows by itself, if a long render
  is stopped although it was still working.

## A desktop with more memory

- Raise `NIVEULER_SHOT_CACHE_GB` if you re-render long cuts often and have the disk for it.
- The other limits are there to stop a broken file, not to slow you down; they rarely need changing.

# Security policy

niveuler opens files from people's own folders, runs FFmpeg and other programs on them, talks to model endpoints and MCP servers, and can be driven by AI agents. Security reports are welcome and taken seriously.

## Reporting

Report privately through GitHub's "Report a vulnerability" (private security advisories) on the project's repository. Please include what you found, how to reproduce it, and what it could let someone do. You will get a first answer within a week, though we try to answer and resolve every report at the earliest; a fix and an advisory follow as soon as possible, with credit if you want it.

## What is in scope

- Reading or writing files outside what the person asked for (the plan protections, the agent media folders).
- Making FFmpeg, ffprobe, Blender or Whisper fetch from the network or read files they were not given.
- Leaking API keys or media off the machine without `allow_media=True`.
- Crashes or hangs from crafted media that bypass the time limits and pixel limits.
- Prompt injection through media (file names, transcripts, tags) that makes the agent tools do something the person did not ask.

## What niveuler already does

The design and its known limits are written down in `docs/project/CRITIQUE.md` (the security table) and `docs/project/DECISIONS.md`. Bugs in FFmpeg, LibRaw or Pillow themselves belong upstream; `niveuler doctor` warns when FFmpeg is old.

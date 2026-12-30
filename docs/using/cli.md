# The `niveuler` command

Installing niveuler adds a `niveuler` command. Every subcommand answers `--help`.

| Command | What it does |
|---|---|
| `niveuler cut FOLDER -o OUT [options]` | a cut of every photo and clip in FOLDER, on a song's beat, in one encode |
| `niveuler help [TOPIC]` | what niveuler can do, by topic (the same as `nl.help()`); `--open` opens the whole guide as one offline page |
| `niveuler exports` | destinations, named sizes and export choices (the same as `nl.exports()`) |
| `niveuler fonts [add PATH \| google FAMILY [--italic] \| forget PATH]` | the fonts niveuler found; add your own, fetch one from Google Fonts, or forget one |
| `niveuler doctor` | which outside programs this machine has, and, feature by feature, what works here and what is missing |
| `niveuler tools` | the tools an AI agent can call |
| `niveuler mcp` | serve those tools over MCP on stdin and stdout (an agent starts it) |
| `niveuler protected [--release FOLDER]` | the folders holding originals, where plans never write |
| `niveuler --version` | the installed version |

## `niveuler cut`

```text
niveuler cut FOLDER -o OUTPUT [--song SONG] [--from S] [--seconds S] [--start S]
             [--snap beat|bar|phrase|none] [--dissolve phrase|drop|bar] [--pace] [--day-breaks]
             [--best] [--pick N] [--faces] [--mix] [--title WORDS]
             [--for instagram|youtube|broadcast|master|cinema] [--size WxH] [--fps F]
             [--video CODEC] [--audio CODEC] [--quality high|standard|small] [--draft]
             [--narration VOICE] [--captions]
             [--otio] [--manifest] [--dry-run] [--overwrite]
```

Photos and clips are taken in the order they were taken.

| Option | Meaning |
|---|---|
| `-o`, `--output OUTPUT` | the film to write: `.mp4`, `.mov`, `.mkv`, `.webm`, a `.gif` or `.webp` (no sound), or a sound file such as `.wav` for the sound alone |
| `--song SONG` | the song to cut to |
| `--from S` | start the song S seconds in |
| `--seconds S` | length of each shot before snapping |
| `--start S` | start each clip S seconds in |
| `--snap` | move cuts to the nearest `beat` (default), `bar` or `phrase`, or leave them (`none`) |
| `--dissolve` | soften the cuts on the song's phrase changes (or drops, or bars) |
| `--pace` | shot lengths follow the song: longer when quiet, quicker when loud |
| `--day-breaks` | dissolve where the date taken changes |
| `--best` | start each clip at its best stretch (sharp, well exposed, steady) |
| `--pick N` | use only the N best-scoring photos and clips |
| `--faces` | with `--best` or `--pick`, prefer moments with faces (needs `niveuler[faces]` and the YuNet model) |
| `--mix` | alternate stills and clips instead of plain date order |
| `--title WORDS` | a title at the start (repeatable) |
| `--for PRESET` | where it is going: frame, rate, fit, container and loudness to suit |
| `--size SIZE` | frame size, such as `1080x1350`, or a named size such as `"4:5"` or `"instagram reel"` (default: the preset's, or 1920x1080) |
| `--fps F` | frame rate |
| `--video CODEC` | `h264`, `hevc`, `av1`, `vp9`, `prores`, `dnxhr` or `ffv1` (default: the file type's own) |
| `--audio CODEC` | `aac`, `ac3`, `eac3`, `opus` or `pcm` |
| `--quality` | how much a lossy encoder keeps: `high`, `standard` or `small` |
| `--draft` | a small, fast render to look at, unchecked |
| `--narration VOICE` | a voice file over the whole cut; the song dips under it |
| `--captions` | with `--narration`, captions from its transcript (needs whisper.cpp) |
| `--otio` | also write `OUTPUT.otio` for DaVinci Resolve |
| `--manifest` | also write `OUTPUT.manifest.json`: the files used and the film's checksum |
| `--dry-run` | print the timeline and the plan; write nothing |
| `--overwrite` | replace OUTPUT if it already exists |

```bash
niveuler cut ~/Movies/MyYear/media --song song.mp3 --from 31 --for instagram --mix --pace --title "My Year" -o cut.mp4
niveuler cut ~/Movies/MyYear/media --song song.mp3 --for cinema --audio ac3 -o film.mp4      # 5.1, for a television
```

A wrong argument exits with status 2 and says what was wrong; a refused plan (an output inside a protected folder,
an existing file without `--overwrite`) exits with status 1 and writes nothing.

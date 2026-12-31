# Configuration

niveuler needs no configuration to start. This page lists where it keeps things and what can be changed.

## Where things live

| What | Where |
|---|---|
| Settings (model endpoints, MCP connectors, protected folders) | `$NIVEULER_CONFIG`; else `%APPDATA%\niveuler` on Windows; else `$XDG_CONFIG_HOME/niveuler` or `~/.config/niveuler` |
| What niveuler makes for itself (scans, song maps, scores, examples, fonts fetched from Google Fonts with their licences) | `$NIVEULER_CACHE`, else `~/.cache/niveuler`; never inside a scanned folder |

Secrets are never written to the settings: they name the environment variables that hold keys.

## Folders an agent may read

An AI agent's tool calls read only these folders: by default Movies, Videos, Pictures and Music in your home folder.
Change them in Python, or with an environment variable:

```{code-block} python
import niveuler as nl
nl.config.set_media_roots(["~/Movies", "/Volumes/Archive/Photos"])
print(nl.config.media_roots())
```

## Environment variables

| Variable | Effect |
|---|---|
| `NIVEULER_CONFIG` | the settings folder |
| `NIVEULER_CACHE` | the cache folder |
| `NIVEULER_MEDIA_ROOTS` | folders agents may read, separated by the system's path separator (`:` or `;`) |
| `NIVEULER_FONTS` | extra font folders, separated the same way (or `nl.fonts.add(folder, keep=True)`) |
| `NIVEULER_FFMPEG_TIMEOUT` | seconds before a stuck FFmpeg run is stopped (so a corrupt file cannot hang a scan) |
| `NIVEULER_WHISPER_CLI` | the whisper.cpp program, if it is not `whisper-cli` on the PATH |
| `NIVEULER_WHISPER_MODEL` | the whisper.cpp model file; else the largest in `~/.cache/whisper-cpp` or `~/.cache/whisper` |
| `NIVEULER_WHISPER_TIMEOUT` | seconds before a transcription is stopped (default 7200) |
| `NIVEULER_NO_SHAPING` | `1` makes niveuler act as if text shaping were missing, to test that complex scripts are refused cleanly |
| `NIVEULER_BLENDER` | the Blender program, if it is not found by itself |
| `NIVEULER_BLENDER_GPU` | Blender's GPU backend: `vulkan`, `opengl` or `metal`; unset, Blender chooses (0.1.5) |
| `NIVEULER_FACE_MODEL` | the YuNet face model file, if it is not in the settings folder's `models/` |
| `NIVEULER_PROGRESS` | `1` forces progress bars on, `0` off; they show by themselves on a terminal and in Jupyter |
| `NIVEULER_MAX_PIXELS` | the largest picture decoded (default 400 megapixels) |
| `NIVEULER_MAX_AUDIO_BYTES` | the largest sound array held in memory (default 2 GiB) |
| `NIVEULER_ENABLE` | integrations that are found but off until listed here, comma-separated (such as `yt-dlp`) |

## The house style

The theme is set in code, not in a file, so a project's style lives with its script:

```{code-block} python
nl.set_theme("youtube", title_color="#fff3dc", font="Noto Serif")
```

[Making a film for a destination](../howto/destinations.md) lists the presets and what each changes.

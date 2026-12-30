# Installing niveuler

## The package

niveuler needs Python 3.10 or later.

```bash
pip install niveuler                 # the library and the `niveuler` command
pip install "niveuler[all]"          # plus progress bars, camera RAW, SOFA files and OpenCV for face scoring
```

The optional extras, alone or together:

| Extra | Adds |
|---|---|
| `progress` | progress bars on long scans and renders (tqdm) |
| `raw` | camera RAW photos, through LibRaw (rawpy) |
| `faces` | face-aware shot scoring with OpenCV; it also needs OpenCV's small YuNet face model, fetched once by hand (`niveuler doctor` says where from and where to put it) |
| `sofa` | measured head responses from `.sofa` files for headphone sound (h5py) |
| `all` | all four |

## FFmpeg

Video and sound need **FFmpeg 6.0** at least, and two kinds of input need a newer one (see the table below).

| System | FFmpeg | For Indic, Arabic and Hebrew titles |
|---|---|---|
| macOS | `brew install ffmpeg` | `brew install fribidi` |
| Ubuntu, Debian | `sudo apt install ffmpeg` | `sudo apt install libfribidi0` |
| Windows | `winget install Gyan.FFmpeg` | the FriBiDi library on the PATH (see Pillow's installation notes) |

Without FriBiDi, titles in those scripts are refused rather than drawn wrongly.

## Minimum versions

The oldest version each feature can use. `niveuler doctor` checks what this machine has.

| Feature | Needs | Notes |
|---|---|---|
| The library and the `niveuler` command | Python 3.10 | |
| Cuts, titles, sound, loudness checks and export | FFmpeg 6.0 | The oldest release niveuler supports: `doctor` warns below it. CI runs FFmpeg 8.0 and newer, so 6.x and 7.x are not tested there. The filters for dissolves (4.3), de-essing (4.2) and record cleaning (4.1) are all older |
| HEIC photos | FFmpeg 7.1, untiled | niveuler's tests hold only an untiled sample |
| Tiled HEIC, as phones write it | FFmpeg 8.1 | FFmpeg's changelog lists tiled HEIF in the `ffmpeg` command under 8.1; not tested by niveuler |
| HDR and wide-gamut clips | FFmpeg 8 | Older FFmpeg cannot convert their colour, so they are refused when planning |
| HEVC, AV1, VP9, MP3, Opus and animated WebP output | an FFmpeg built with that encoder's library | Depends on how FFmpeg was built, not on its version |
| 3D titles, carved stone and ink drawings (`nl.scene`) | Blender 4.2 | |
| Light effects (`nl.light`) | Blender | No minimum version is checked or established |
| Titles in Indic, Arabic, Hebrew and similar scripts | FriBiDi, and a Pillow built with text layout | Checked at run time; `doctor` says which is missing |
| Camera RAW | `niveuler[raw]` (rawpy 0.21) | |
| `.sofa` head responses | `niveuler[sofa]` (h5py 3) | |
| Face scoring | `niveuler[faces]` (OpenCV 4.8) and the YuNet model | |
| Transcripts and subtitles from speech | whisper.cpp and a model | Checked at run time |

## Other programs it can use

niveuler finds these by itself when they are installed, and works without them:

| Program | For |
|---|---|
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) and one of its models | speech to text, subtitles |
| [Blender](https://www.blender.org) | light effects rendered as real light |
| DaVinci Resolve | finishing a cut exported as OpenTimelineIO (no extra package; not yet tried inside Resolve) |

## Checking

```bash
niveuler doctor
```

lists what this machine has, each version, and what each missing piece would add.

## For development

```bash
git clone https://github.com/beeth73/niveuler
cd niveuler
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,docs]"
pytest                                # the tests
python -m sphinx -W -b html docs docs/_build/html    # this documentation
```

CONTRIBUTING.md in the repository has the rest.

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

niveuler needs **FFmpeg 6 or later** for video and sound.

| System | FFmpeg | For Indic, Arabic and Hebrew titles |
|---|---|---|
| macOS | `brew install ffmpeg` | `brew install fribidi` |
| Ubuntu, Debian | `sudo apt install ffmpeg` | `sudo apt install libfribidi0` |
| Windows | `winget install Gyan.FFmpeg` | the FriBiDi library on the PATH (see Pillow's installation notes) |

Without FriBiDi, titles in those scripts are refused rather than drawn wrongly.

## Other programs it can use

niveuler finds these by itself when they are installed, and works without them:

| Program | For |
|---|---|
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) and one of its models | speech to text, subtitles |
| [Blender](https://www.blender.org) | light effects rendered as real light |
| DaVinci Resolve | opening cuts exported as OpenTimelineIO (needs `pip install opentimelineio`) |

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

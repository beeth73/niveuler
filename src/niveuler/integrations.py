# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Which outside tools this machine has, and what niveuler can do with each (decision D17).

    >>> print(nl.integrations.available())
    tools on this machine:
      ffmpeg      found   7.1      decode, encode, filters, critique
      whisper     found   large-v3 local speech-to-text with timestamps
      blender     found   4.x      effect scenes rendered headless
      ...

Tools are detected, never assumed, and never installed by niveuler. Each entry says whether the
tool sends anything off the machine (`network`) and whether it is enabled. Source plugins such as
yt-dlp are found but stay disabled until the user lists them in NIVEULER_ENABLE.
"""
from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

from .result import Result


@dataclass
class Tool:
    name: str
    role: str
    found: bool
    path: str | None = None
    version: str | None = None
    network: bool = False          # True if using it sends data off this machine
    enabled: bool = True           # source plugins are off until the user enables them
    note: str = ""


def _version(cmd: list[str], pattern: str = r"(\d+\.\d+(?:\.\d+)?)") -> str | None:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(pattern, out.stdout + out.stderr)
    return m.group(1) if m else None


def _enabled_plugins() -> set[str]:
    return {x.strip().lower() for x in os.environ.get("NIVEULER_ENABLE", "").split(",") if x.strip()}


def whisper_model() -> Path | None:
    """The whisper.cpp model to use: $NIVEULER_WHISPER_MODEL, else the largest ggml model in
    ~/.cache/whisper-cpp or ~/.cache/whisper."""
    env = os.environ.get("NIVEULER_WHISPER_MODEL")
    if env:
        p = Path(env).expanduser()
        return p if p.is_file() else None
    found = []
    for d in (Path.home() / ".cache" / "whisper-cpp", Path.home() / ".cache" / "whisper"):
        if d.is_dir():
            found += [p for p in d.glob("ggml-*.bin") if p.is_file()]
    return max(found, key=lambda p: p.stat().st_size) if found else None


def whisper_cli() -> str | None:
    """The whisper.cpp program: $NIVEULER_WHISPER_CLI, else `whisper-cli` on the PATH; None when missing."""
    return shutil.which(os.environ.get("NIVEULER_WHISPER_CLI", "whisper-cli"))


def _blender_candidates() -> list[str]:
    """Where Blender usually lives on macOS, Windows and Linux (Steam, Snap and Flatpak included)."""
    home = Path.home()
    c = ["/Applications/Blender.app/Contents/MacOS/Blender", str(home / "Applications/Blender.app/Contents/MacOS/Blender"),
         "/snap/bin/blender", "/var/lib/flatpak/exports/bin/org.blender.Blender",
         str(home / ".local/share/flatpak/exports/bin/org.blender.Blender"),
         str(home / ".steam/steam/steamapps/common/Blender/blender")]
    for root in {os.environ.get("ProgramFiles", "C:/Program Files"), os.environ.get("ProgramFiles(x86)", "")} - {""}:
        found = sorted(Path(root, "Blender Foundation").glob("Blender*/blender.exe"), reverse=True)  # newest first
        c += [str(p) for p in found]
    c += [str(p) for p in sorted(Path("/opt").glob("blender*/blender"), reverse=True)]
    return c


def blender_path() -> str | None:
    """$NIVEULER_BLENDER, then `blender` on PATH, then the usual install places for each system."""
    for c in (os.environ.get("NIVEULER_BLENDER"), shutil.which("blender"), *_blender_candidates()):
        if c and Path(c).is_file():
            return c
    return None


def blender_version(path: str | None = None) -> str | None:
    """Blender's version (such as "4.2.1") at `path` or where niveuler finds it; None when missing."""
    bl = path or blender_path()
    return _version([bl, "--version"], r"Blender (\d+\.\d+(?:\.\d+)?)") if bl else None


RESOLVE_MODULES = [
    Path("/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/Scripting/Modules"),  # macOS
    Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Blackmagic Design/DaVinci Resolve/Support/Developer/Scripting/Modules",
    Path("/opt/resolve/Developer/Scripting/Modules"),  # Linux
]


def _shaping_note() -> str:
    """Why titles cannot be shaped here: a Pillow built without text layout (conda-forge's), or no FriBiDi."""
    refused = "titles in Indic, Arabic and similar scripts are refused rather than drawn wrongly"
    try:
        from PIL import _imagingft
        built_with = bool(getattr(_imagingft, "HAVE_RAQM", False))
    except ImportError:
        built_with = False
    if not built_with:
        return (f"this Pillow was built without text layout (as conda-forge's is): {refused}; "
                "the Pillow from pip has it")
    return f"FriBiDi not found: {refused}; install fribidi"


def _detect() -> list[Tool]:
    tools = []
    ff = shutil.which("ffmpeg")
    from PIL import features
    shaping = bool(features.check("raqm"))
    tools.append(Tool("shaping", "joined and stacked letters: Devanagari, Arabic, Tamil, Thai ...", shaping,
                      None, features.version("fribidi") if shaping else None,
                      note="" if shaping else _shaping_note()))
    from . import scoring
    faces_ok, faces_why = scoring.faces_status()
    tools.append(Tool("faces", "faces in shot scoring (optional: OpenCV YuNet)", faces_ok,
                      str(scoring._face_model_path()) if faces_ok else None, None, note=faces_why))
    tools.append(Tool("ffmpeg", "decode, encode, filters, critique", bool(ff), ff,
                      _version([ff, "-version"], r"ffmpeg version (\S+)") if ff else None,
                      note=_ffmpeg_note() if ff else "required for video and audio; install it with your package manager"))
    cli, model = whisper_cli(), whisper_model()
    tools.append(Tool("whisper", "local speech-to-text with timestamps", bool(cli and model), cli,
                      model.stem.removeprefix("ggml-") if model else None,
                      note="" if cli and model else
                      ("whisper-cli found, but no ggml model in ~/.cache/whisper-cpp" if cli else "whisper.cpp not found")))
    bl = blender_path()
    tools.append(Tool("blender", "effect scenes rendered headless", bool(bl), bl,
                      _version([bl, "--version"], r"Blender (\d+\.\d+(?:\.\d+)?)") if bl else None))
    mod = next((d for d in RESOLVE_MODULES if (d / "DaVinciResolveScript.py").is_file()), None)
    tools.append(Tool("resolve", "conform, grade and render through DaVinci Resolve's scripting API", bool(mod),
                      str(mod) if mod else None,
                      note="scripting module found; external scripting reportedly needs Resolve Studio and Resolve running"
                      if mod else "DaVinci Resolve scripting module not found"))
    yt = shutil.which("yt-dlp")
    tools.append(Tool("yt-dlp", "detected only: a planned source plugin (downloads into incoming/); niveuler does not download yet",
                      bool(yt), yt, _version([yt, "--version"], r"(\d{4}\.\d{2}\.\d{2}\S*)") if yt else None,
                      network=True, enabled="yt-dlp" in _enabled_plugins(),
                      note="off until NIVEULER_ENABLE includes yt-dlp"))
    return tools


NEEDED_ENCODERS = {"prores_ks": ".mov masters", "aac": "sound in .mp4", "png": "title cards"}
NEEDED_FILTERS = {"xfade": "dissolves", "ebur128": "loudness checks", "overlay": "titles", "showinfo": "cut checks"}


def _ffmpeg_note() -> str:
    """What this FFmpeg build lacks, and whether it is old enough to worry about (critique P2, S7)."""
    from . import _ff
    notes = []
    v = _ff.version()
    if v and v < (6, 0):
        notes.append(f"FFmpeg {v[0]}.{v[1]} is old: newer releases fix many file-parsing security bugs; please upgrade")
    if not _ff.scale_converts_colour():
        notes.append("this FFmpeg's scale cannot convert colour primaries: HDR and wide-gamut clips are refused "
                     "(FFmpeg 8 or later converts them)")
    enc, flt = _ff.encoders(), _ff.filters()
    if enc:
        try:
            h = _ff.h264()[1]
            if h != "libx264":
                notes.append(f".mp4 will use {h} (no libx264 in this build)")
        except RuntimeError as e:
            notes.append(str(e))
        notes += [f"no {n} encoder: {why} will fail" for n, why in NEEDED_ENCODERS.items() if n not in enc]
    if flt:
        notes += [f"no {n} filter: {why} will fail" for n, why in NEEDED_FILTERS.items() if n not in flt]
    return "; ".join(notes)


def _installed(module: str) -> bool:
    """Whether a Python package can be imported, without importing it."""
    return importlib.util.find_spec(module) is not None


def _features() -> list[dict]:
    """What works on this machine, feature by feature (0.1.5): {"feature", "works", "needs"}, where `needs` says
    what is missing and is empty when the feature works. It asks what is installed; it does not try each feature."""
    from . import _ff, scoring
    ff = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    v = _ff.version() if ff else ()
    enc = _ff.encoders() if ff else frozenset()
    bl = blender_path()
    bv = blender_version(bl) if bl else None
    no_ffmpeg = "FFmpeg (ffmpeg and ffprobe on the PATH)"
    out: list[dict] = []

    def add(feature: str, works: bool, needs: str) -> None:
        out.append({"feature": feature, "works": bool(works), "needs": "" if works else needs})

    add("cuts, sound and export", ff, no_ffmpeg)
    add("HEIC photos", ff and (not v or v >= (7, 1)), "FFmpeg 7.1 or later" if ff else no_ffmpeg)
    add("tiled HEIC, as phones write it", ff and (not v or v >= (8, 1)), "FFmpeg 8.1 or later" if ff else no_ffmpeg)
    add("HDR and wide-gamut clips", ff and _ff.scale_converts_colour(), "FFmpeg 8 or later" if ff else no_ffmpeg)
    for feature, names in (("HEVC output", ("libx265",)), ("AV1 output", ("libsvtav1", "libaom-av1")),
                           ("VP9 output", ("libvpx-vp9",)), ("MP3 output", ("libmp3lame",)),
                           ("Opus output", ("libopus",)), ("animated WebP", ("libwebp_anim",))):
        add(feature, any(n in enc for n in names),
            f"an FFmpeg built with {' or '.join(names)}" if ff else no_ffmpeg)
    from PIL import features as pil
    add("Indic, Arabic and Hebrew titles", bool(pil.check("raqm")),
        "FriBiDi, and a Pillow with text layout (see shaping above)")
    add("3D titles, stone and ink", bv is not None and tuple(int(x) for x in bv.split(".")[:2]) >= (4, 2),
        "Blender 4.2 or later" + (f" (found {bv})" if bv else ""))
    add("light effects", bl is not None, "Blender")
    add("transcripts", bool(whisper_cli() and whisper_model()), "whisper.cpp (whisper-cli) and a ggml model")
    add("camera RAW", _installed("rawpy"), "pip install 'niveuler[raw]'")
    add(".sofa head responses", _installed("h5py"), "pip install 'niveuler[sofa]'")
    add("face scoring", scoring.faces_status()[0], "niveuler[faces] and the YuNet model (see faces above)")
    add("progress bars", _installed("tqdm"), "pip install 'niveuler[progress]'")
    return out


HARDWARE = ("videotoolbox", "nvenc", "qsv", "vaapi", "amf")   # FFmpeg's names for hardware encoding interfaces


def _by_hardware(names: frozenset[str]) -> list[dict]:
    """The hardware encoders among FFmpeg's encoder names, by interface: {"api", "encoders", "used"}, where `used`
    lists those niveuler would pick on this build (only ever as a stand-in for a software encoder it lacks)."""
    from . import _ff
    from .effects import VIDEO_ENCODERS
    picked = [next((n for n, _ in choices if n in names), None) for choices in (_ff.H264, VIDEO_ENCODERS["hevc"])]
    out = []
    for api in HARDWARE:
        have = sorted(n for n in names if n.endswith(f"_{api}"))
        if have:
            out.append({"api": api, "encoders": have, "used": [n for n in have if n in picked]})
    return out


def parse_hardware_encoders(text: str) -> list[dict]:
    """The hardware video encoders in what `ffmpeg -encoders` printed, by interface (videotoolbox, nvenc, qsv,
    vaapi, amf): {"api", "encoders", "used"}. A build listing an encoder does not mean this machine has the
    hardware for it: nothing is tried."""
    rows = (line.split() for line in text.splitlines())
    return _by_hardware(frozenset(p[1] for p in rows if len(p) >= 2 and len(p[0]) == 6 and p[0][0] == "V"))


class Toolbox(Result):
    """The outside tools niveuler found on this machine, with roles, versions and whether each is enabled."""

    kind = "toolbox"

    def __init__(self, tools: list[Tool], features: list[dict] | None = None, hardware: list[dict] | None = None,
                 machine: dict | None = None):
        self.tools = tools
        self.machine = machine or {}        # this computer: system, processor, cores, memory_gb, graphics
        self.hardware = hardware or []      # hardware encoders FFmpeg lists here: api, encoders, used
        self.features = features or []      # what works here, feature by feature: feature, works, needs

    def __getitem__(self, name: str) -> Tool:
        return next(t for t in self.tools if t.name == name)

    def usable(self, name: str) -> bool:
        """Whether tool `name` is both found on this machine and enabled."""
        t = self[name]
        return t.found and t.enabled

    @property
    def table(self) -> pd.DataFrame:
        return pd.DataFrame([asdict(t) for t in self.tools])

    def _fields(self) -> dict:
        return {"tools": [asdict(t) for t in self.tools], "features": self.features, "hardware": self.hardware,
                "machine": self.machine}

    def __str__(self) -> str:
        from . import _machine
        lines = [*(_machine.lines(self.machine) if self.machine else []), "tools on this machine:"]
        for t in self.tools:
            state = "found" if t.found else "missing"
            if t.found and not t.enabled:
                state = "off"
            net = "  (uses network)" if t.network else ""
            lines.append(f"  {t.name:<9} {state:<8} {t.version or '':<12} {t.role}{net}")
            if t.path:
                lines.append(f"  {'':<9} at {t.path}")
            if t.note:
                lines.append(f"  {'':<9} {t.note}")
        if self.features:
            lines.append("features on this machine:")
            lines += [f"  {'yes' if f['works'] else 'no':<4}{f['feature']}" + (f": needs {f['needs']}" if f["needs"] else "")
                      for f in self.features]
        if self.hardware:
            lines.append("hardware encoders this FFmpeg lists (not tried on this machine):")
            for h in self.hardware:
                use = f"niveuler uses {', '.join(h['used'])}" if h["used"] else "niveuler does not use them yet"
                lines.append(f"  {h['api']}: {', '.join(h['encoders'])} ({use})")
        return "\n".join(lines)


def available() -> Toolbox:
    """Detect the outside tools niveuler can use. Nothing is installed or enabled by this call.
    Paths can be pinned with NIVEULER_WHISPER_CLI, NIVEULER_WHISPER_MODEL and NIVEULER_BLENDER."""
    from . import _ff, _machine
    listed = _by_hardware(_ff.encoders()) if shutil.which("ffmpeg") else []
    return Toolbox(_detect(), _features(), listed, _machine.machine())

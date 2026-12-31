# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""What this computer is, for `niveuler doctor` (issue #6): processor, cores, memory and graphics, where the
system says. Nothing here names the computer or its owner, and nothing here may fail: what cannot be read is left
empty. A graphics processor being listed does not mean niveuler or FFmpeg uses it."""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

TIMEOUT_S = 8.0


def _run(*cmd: str) -> str:
    """What a system program printed, or "" when it is missing, fails or takes too long."""
    exe = shutil.which(cmd[0])
    if not exe:
        return ""
    try:
        done = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=TIMEOUT_S)
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""
    return done.stdout if done.returncode == 0 else ""


def _read(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")[:1_000_000]
    except OSError:
        return ""


def _tidy(name: str) -> str:
    return " ".join(name.split())[:120]


def _cim(kind: str, field: str) -> list[str]:
    """One field of a Windows CIM class, a value for each instance."""
    said = _run("powershell", "-NoProfile", "-NonInteractive", "-Command",
                f"(Get-CimInstance {kind}).{field}")
    return [line.strip() for line in said.splitlines() if line.strip()]


def parse_cpuinfo(text: str) -> str:
    """The processor's name in /proc/cpuinfo, or ""."""
    found = re.search(r"^(?:model name|Hardware)\s*:\s*(.+)$", text, re.MULTILINE)
    return _tidy(found[1]) if found else ""


def parse_lspci(text: str) -> list[str]:
    """The graphics processors in what `lspci` printed."""
    kinds = r"(?:VGA compatible controller|3D controller|Display controller)"
    return [_tidy(re.sub(r"\s*\(rev [0-9a-f]+\)$", "", m)) for m in re.findall(rf"{kinds}: (.+)", text)]


def parse_displays(text: str) -> list[str]:
    """The graphics processors in what `system_profiler SPDisplaysDataType -json` printed."""
    try:
        items = json.loads(text)["SPDisplaysDataType"]
        return [_tidy(str(i["sppci_model"])) for i in items if i.get("sppci_model")]
    except (ValueError, KeyError, TypeError, AttributeError):
        return []


def _processor(system: str) -> str:
    if system == "Linux":
        return parse_cpuinfo(_read("/proc/cpuinfo"))
    if system == "Darwin":
        return _tidy(_run("sysctl", "-n", "machdep.cpu.brand_string"))
    if system == "Windows":
        return _tidy(", ".join(_cim("Win32_Processor", "Name")))
    return ""


def _memory_gb(system: str) -> float | None:
    try:
        if sys.platform == "win32":
            size = int(_cim("Win32_ComputerSystem", "TotalPhysicalMemory")[0])
        else:
            size = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    except (AttributeError, IndexError, OSError, ValueError):
        return None
    return round(size / 1024**3, 1) if size > 0 else None


def _graphics(system: str) -> list[str]:
    if system == "Linux":
        return parse_lspci(_run("lspci"))
    if system == "Darwin":
        return parse_displays(_run("system_profiler", "SPDisplaysDataType", "-json"))
    if system == "Windows":
        return [_tidy(n) for n in _cim("Win32_VideoController", "Name")]
    return []


def machine() -> dict[str, Any]:
    """{"system", "processor", "cores" (logical), "memory_gb", "graphics" (names)}; unknown values are empty."""
    system = platform.system()
    out: dict[str, Any] = {"system": system, "processor": "", "cores": os.cpu_count(), "memory_gb": None,
                           "graphics": []}
    for key, read in (("processor", _processor), ("memory_gb", _memory_gb), ("graphics", _graphics)):
        try:
            out[key] = read(system)
        except Exception:  # a report about the computer never stops doctor
            pass
    return out


def lines(found: dict[str, Any]) -> list[str]:
    """The report's lines for `machine()`."""
    memory = f"{found['memory_gb']:g} GB" if found.get("memory_gb") else "not known"
    return ["this computer:",
            f"  processor  {found.get('processor') or 'not known'} ({found.get('cores') or '?'} logical cores)",
            f"  memory     {memory}",
            f"  graphics   {'; '.join(found.get('graphics') or []) or 'not known'}", *_blender_gpu(found)]


def _blender_gpu(found: dict[str, Any]) -> list[str]:
    """Where Blender scenes render, and how to choose its GPU backend (0.1.5, from a test on Iris Xe graphics)."""
    chosen = os.environ.get("NIVEULER_BLENDER_GPU", "").strip().lower()
    out = ["  blender    Blender renders on the graphics chip (EEVEE), not the processor: integrated graphics take "
           "several times longer than a dedicated card"]
    if chosen:
        out.append(f"             NIVEULER_BLENDER_GPU is {chosen} (vulkan, opengl or metal; unset: Blender's own choice)")
    elif found.get("system") == "Linux" and any("intel" in g.lower() for g in found.get("graphics") or []):
        out.append("             choose its backend with NIVEULER_BLENDER_GPU=vulkan, opengl or metal: on Iris Xe graphics a long "
                   "carving ran at about the same speed on Vulkan and OpenGL (17.6 and 18 s a frame); fewer samples "
                   "help most")
    return out

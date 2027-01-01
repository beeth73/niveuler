# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Where niveuler keeps its settings (model endpoints, MCP connectors), on any system.

$NIVEULER_CONFIG if set; else %APPDATA%\\niveuler on Windows; else $XDG_CONFIG_HOME/niveuler or
~/.config/niveuler (Linux and macOS). Secrets are never written here: configs name environment
variables that hold keys.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def root() -> Path:
    """niveuler's settings folder: $NIVEULER_CONFIG if set; else %APPDATA%\\niveuler on Windows; else
    $XDG_CONFIG_HOME/niveuler or ~/.config/niveuler.
    """
    env = os.environ.get("NIVEULER_CONFIG")
    if env:
        return Path(env).expanduser()
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "niveuler"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "niveuler"


def load_entries(path: Path, cls, what: str) -> dict:
    """Read a saved {name: {field: value}} file into `cls` objects. A broken file or an unknown field is
    reported with the file's name, never a bare TypeError (review finding 16)."""
    import dataclasses
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ValueError(f"{path} ({what}) is not valid JSON: {e}. Correct the file, or delete it to start again") from None
    if not isinstance(raw, dict):
        raise ValueError(f"{path} ({what}) must hold an object of named entries")
    known = {f.name for f in dataclasses.fields(cls)} - {"name"}
    out = {}
    for name, fields in raw.items():
        if not isinstance(fields, dict):
            raise ValueError(f"{path}: entry {name!r} must be an object")
        unknown = sorted(set(fields) - known - {"name"})
        if unknown:
            raise ValueError(f"{path}: entry {name!r} has unknown field(s) {unknown}; known: {sorted(known)}: remove them")
        out[name] = cls(name=name, **{k: v for k, v in fields.items() if k != "name"})
    return out


def write_bytes_atomic(path: Path, data: bytes) -> None:
    """Bytes written as write_text_atomic writes text: a new file beside it, renamed into place. The rename
    replaces a hard link at `path` instead of writing through it into the file's other names, one of which may be
    an original in a protected folder (found by the 0.1.5 path tests)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = new_temp(path.parent, f".{path.name}.", ".part")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_text_atomic(path: Path, text: str) -> None:
    """Write a file in one step: a uniquely named temporary file beside it, then a rename, so readers never see
    half a file and two writers never share a temporary name (review finding 16). The text is written as given:
    Windows' text mode made the EDL's CR LF into CR CR LF (CI on Windows, 0.1.4)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = new_temp(path.parent, f".{path.name}.", ".part")
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def temp_beside(path: Path) -> Path:
    """A new, unique, empty file next to `path` that keeps its extension (FFmpeg picks the format from it),
    for writing a result before renaming it into place. Two runs never share one (QA round 2, finding 16)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    return new_temp(path.parent, f".{path.stem}.", ".part" + path.suffix)


def new_temp(folder: Path, prefix: str, suffix: str) -> Path:
    """Create a new, empty, uniquely named file. Like tempfile.mkstemp (exclusive create, so no other run can
    share it), but with the permissions any new file gets: mode 0666 with the system applying the umask.
    mkstemp's 0600 survived the rename, so finished films were readable by their owner alone (0.1.1)."""
    import secrets
    for _ in range(100):
        p = Path(folder) / f"{prefix}{secrets.token_hex(4)}{suffix}"
        try:
            os.close(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o666))
            return p
        except FileExistsError:
            continue
    raise FileExistsError(f"could not make a temporary file in {folder}")


def settle(tmp: Path, out: Path) -> Path:
    """Rename a finished cache file into place and return the file to use. On Windows the rename can fail for a
    moment while a virus scanner, the search indexer or another render has `out` open: it is tried again, and if
    it still fails the finished file is used as it is (or the copy another render put in place), so a busy machine
    never changes what is made (0.1.5.1). Before, the failure fell back to the original picture, scaled by FFmpeg
    instead of Pillow: the same film rendered twice could differ."""
    import time
    for wait in (0.0, 0.05, 0.2, 0.5):
        time.sleep(wait)
        try:
            os.replace(tmp, out)
            return out
        except PermissionError:
            continue
    if out.exists():
        tmp.unlink(missing_ok=True)
        return out
    return tmp


def write_json(path: Path, data) -> None:
    """Write `data` as indented JSON to `path`, atomically: a crash leaves the old file or the new one, never
    half of either.
    """
    write_text_atomic(path, json.dumps(data, indent=2))


class locked:
    """Hold `path`.lock while reading and rewriting a shared config file, so two processes do not lose each
    other's change (review finding 16). Gives up waiting after `timeout` seconds and goes ahead."""

    def __init__(self, path: Path, timeout: float = 5.0):
        self.lock, self.timeout, self.fd = path.with_name(path.name + ".lock"), timeout, None

    def __enter__(self):
        import time
        self.lock.parent.mkdir(parents=True, exist_ok=True)
        end = time.monotonic() + self.timeout
        while True:
            try:
                self.fd = os.open(self.lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                return self
            except FileExistsError:
                try:
                    if time.time() - self.lock.stat().st_mtime > 30:   # left behind by a crashed process
                        self.lock.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    continue
                if time.monotonic() > end:
                    return self
                time.sleep(0.02)

    def __exit__(self, *exc):
        if self.fd is not None:
            os.close(self.fd)
            self.lock.unlink(missing_ok=True)


# ---------------------------------------------------------------- folders agents may read (critique S4)

DEFAULT_MEDIA = ("Movies", "Videos", "Pictures", "Music")


def _key(p: Path) -> str:
    """A path as the file system compares it: macOS and Windows ignore letter case."""
    s = os.path.normcase(str(p))
    return s.casefold() if sys.platform in ("darwin", "win32") else s


def _inside(p: Path, root: Path) -> bool:
    kp, kr = _key(p), _key(root).rstrip(os.sep)
    return kp == kr or kp.startswith(kr + os.sep)


def _usable(roots: list[Path]) -> list[Path]:
    """Drop a file-system root (/ or C:\\): no setting may open a whole disk to agents."""
    return [r for r in roots if r != Path(r.anchor)]


def media_roots() -> list[Path]:
    """Folders an agent's tool calls may read: $NIVEULER_MEDIA_ROOTS (separated by the system's path
    separator), else `media_roots` in roots.json here, else Movies, Videos, Pictures and Music in the
    home folder. The folder the server started in is never added by itself (review finding 1: hosts
    often start servers in / or the home folder), and a whole disk is never allowed."""
    env = os.environ.get("NIVEULER_MEDIA_ROOTS")
    if env:
        return _usable([Path(p).expanduser().resolve() for p in env.split(os.pathsep) if p])
    f = root() / "roots.json"
    if f.exists():
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            listed = data.get("media_roots", []) if isinstance(data, dict) else None
            if not isinstance(listed, list) or not all(isinstance(x, str) for x in listed):
                raise ValueError("media_roots must be a list of folder names")
        except ValueError as e:
            raise ValueError(f"{f} (roots.json) is not usable: {e}; fix it or set it again with "
                             f"nl.config.set_media_roots([...])") from None
        return _usable([Path(p).expanduser().resolve() for p in listed])
    home = Path.home()
    return [(home / d).resolve() for d in DEFAULT_MEDIA]


def set_media_roots(folders) -> list[Path]:
    """Replace the folders agents may read (saved in roots.json). A whole disk (/ or C:\\) is refused."""
    roots = [Path(p).expanduser().resolve() for p in folders]
    bad = [str(r) for r in roots if r == Path(r.anchor)]
    if bad:
        raise ValueError(f"{', '.join(bad)} is a whole disk; name the media folders inside it instead")
    f = root() / "roots.json"
    try:
        data = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except ValueError:
        data = {}
    data = data if isinstance(data, dict) else {}
    data["media_roots"] = [str(r) for r in roots]
    write_json(f, data)
    return roots


class Refused(PermissionError, ValueError):
    """A path an agent gave that it may not use (0.1.4: one exception for every such path). It is both a
    PermissionError and a ValueError, so code written for either before 0.1.4 still catches it."""


def agent_gate(paths) -> None:
    """Check every path an agent gave, all before any file is opened, and raise one Refused naming each path it
    may not use, so an error never tells an agent what exists outside its folders."""
    refused = []
    for what, path in paths:
        ok, why = allowed_for_agents(path)
        if not ok:
            refused.append(f"{what}: {why}")
    if refused:
        more = f" (and {len(refused) - 10} more)" if len(refused) > 10 else ""
        raise Refused("refused: " + "; ".join(refused[:10]) + more
                      + ". Use a file in an allowed folder, or ask the person to allow that folder")


def allowed_for_agents(path) -> tuple[bool, str]:
    """Whether an agent may read `path`: inside a media root, and not inside a hidden folder or the home
    folder's Library (keys, mail, browser data live there). Letter case is ignored where the file
    system ignores it (review finding 2)."""
    p = Path(path).expanduser().resolve()
    from . import cache
    made = [(cache.root() / d).expanduser().resolve() for d in ("examples", "cards")]
    scenes = (cache.root() / "scenes").expanduser().resolve()
    if any(_inside(p, d) for d in made) or (_inside(p, scenes) and p.suffix == ".mov"):   # clips, not photo copies
        return True, ""      # what niveuler drew itself: examples, end cards, Blender scenes (audit, 0.1.4: a cut
        #                      with an end card could not be reloaded by an agent); nobody's private files
    if any(part.startswith(".") and part not in (".", "..") for part in p.parts):
        return False, f"{p} is inside a hidden folder"
    if _inside(p, Path.home() / "Library"):
        return False, f"{p} is inside ~/Library"
    roots = media_roots()
    if any(_inside(p, r) for r in roots):
        return True, ""
    none = "none: a whole disk is never allowed, so a root such as / was dropped" \
        if os.environ.get("NIVEULER_MEDIA_ROOTS") and not roots else "none"
    return False, (f"{p} is outside the folders agents may read ({', '.join(str(r) for r in roots) or none}); "
                   f"the person can add it with nl.config.set_media_roots([...]) or NIVEULER_MEDIA_ROOTS")

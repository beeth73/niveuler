# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Where niveuler keeps what it makes. Never inside a scanned folder (decision D2)."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path


def root() -> Path:
    """The cache root: $NIVEULER_CACHE, else ~/.cache/niveuler. Always a full path: a relative one would be read
    against whatever folder a file naming it sits in (FFmpeg reads the cached pieces of a cut from a list in a
    temporary folder), so a render from cached pieces failed with a relative NIVEULER_CACHE (0.1.5.1)."""
    env = os.environ.get("NIVEULER_CACHE")
    return Path(env).expanduser().absolute() if env else Path.home() / ".cache" / "niveuler"


def folder_dir(folder: Path, *, create: bool = True) -> Path:
    """A cache directory for one scanned folder, named after its resolved path.

    The name is readable (the folder's own name) plus a short hash of the full path, so two
    folders called "media" do not collide.
    """
    folder = Path(folder).expanduser().resolve()
    key = hashlib.sha256(str(folder).encode()).hexdigest()[:12]
    d = root() / "folders" / f"{folder.name or 'root'}-{key}"
    if create:
        d.mkdir(parents=True, exist_ok=True)
    return d


def _spelling(p: Path) -> str:
    """A path as the file system compares it: Unicode NFC, and letter case ignored where names ignore it."""
    import sys
    import unicodedata
    s = unicodedata.normalize("NFC", str(p))
    return s.casefold() if sys.platform in ("darwin", "win32") else s


def inside(path: Path, folder: Path) -> bool:
    """True if path is folder itself or anywhere under it, however either is spelled (QA round 2, finding 1).
    macOS and Windows names ignore letter case, and macOS treats NFC and NFD accents as one name, so the
    test is by identity: any existing ancestor of path that is the same folder (same device and inode)
    counts. Paths not created yet are compared by their normalised spelling."""
    import os
    path, folder = Path(path).resolve(), Path(folder).resolve()
    if path == folder or folder in path.parents:
        return True
    key = _spelling(folder)
    if any(_spelling(a) == key for a in (path, *path.parents)):
        return True
    try:
        fs = folder.stat()
    except OSError:
        return False
    for a in (path, *path.parents):
        try:
            st = a.stat()
        except OSError:
            continue
        if (st.st_dev, st.st_ino) == (fs.st_dev, fs.st_ino) and os.path.samestat(st, fs):
            return True
    return False

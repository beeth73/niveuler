#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# Make a public-ready copy of niveuler with ONE fresh commit and no earlier history.
#
#   scripts/public_snapshot.sh /path/to/new-folder
#
# The private repository and its history are left exactly as they are. The copy is checked for
# personal words listed one per line in $NIVEULER_PRIVATE_PATTERNS (default: the niveuler config
# folder's private-patterns.txt, which lives outside the repository so the list is never published).
# Any hit stops the script before a commit is made. Nothing is pushed.
set -eu
dest=${1:?give a new, empty folder}
[ -e "$dest" ] && [ -n "$(ls -A "$dest" 2>/dev/null)" ] && { echo "$dest is not empty" >&2; exit 1; }
here=$(cd "$(dirname "$0")/.." && pwd)
cfg=${NIVEULER_CONFIG:-${XDG_CONFIG_HOME:-$HOME/.config}/niveuler}
patterns=${NIVEULER_PRIVATE_PATTERNS:-$cfg/private-patterns.txt}
[ -f "$patterns" ] || { echo "no pattern list at $patterns: write the personal words to check for there first" >&2; exit 1; }
[ -z "$(git -C "$here" status --porcelain)" ] || { echo "commit or stash changes first: the snapshot is of HEAD" >&2; exit 1; }

# The list as grep needs it: Windows line endings and blank lines removed (a blank line matches everything,
# and a stray carriage return made every word unmatchable; QA round 2, finding 2).
pats=$(mktemp)
trap 'rm -f "$pats"' EXIT
tr -d '\r' < "$patterns" | grep -v '^[[:space:]]*$' > "$pats" || true
[ -s "$pats" ] || { echo "the pattern list at $patterns is empty" >&2; exit 1; }

mkdir -p "$dest"
git -C "$here" archive HEAD | tar -x -C "$dest"
found=0
# text files, with the line that matched
if grep -r -n -I -i -F -f "$pats" "$dest"; then found=1; fi
# binary files too (picture metadata, fonts, archives), named but not printed
# (read line by line, so names with spaces stay whole; QA round 3)
hits=$(grep -r -l -a -i -F -f "$pats" "$dest" 2>/dev/null || true)
if [ -n "$hits" ]; then
    while IFS= read -r f; do
        grep -q -I . "$f" 2>/dev/null || { echo "$f: binary file holds a personal word"; found=1; }
    done <<EOF_HITS
$hits
EOF_HITS
fi
# file and folder names
if (cd "$dest" && find . -mindepth 1 | grep -i -F -f "$pats"); then found=1; fi
if [ "$found" -ne 0 ]; then
    echo "personal words found (above): nothing committed; fix them in the private repo and run again" >&2
    rm -rf "$dest"
    exit 1
fi
cd "$dest"
git init -q -b main
git add -A
git -c user.name="$(git -C "$here" config user.name)" -c user.email="$(git -C "$here" config user.email)" \
    commit -q -s -m "niveuler $(git -C "$here" describe --always) as a fresh public history"
echo "ready in $dest: one commit, $(git ls-files | wc -l | tr -d ' ') files, no personal words found"

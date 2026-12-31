#!/usr/bin/env bash
# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# FFmpeg 8.1 for the Linux runners (0.1.5): Ubuntu's own FFmpeg is older than the FFmpeg 8 that every feature needs
# (HDR and wide gamut to Rec.709), so CI would skip or refuse what users with a current FFmpeg get. A pinned static
# build, checked against the checksum its release publishes, then put on the PATH for the steps that follow.
set -euo pipefail
tag="autobuild-2026-12-30-12-43"
name="ffmpeg-n8.1.4-54-gc9f829d653-linux64-gpl-8.1"
sum="a37057ab6d55a4ca87edb8e70f3edb3a3c722aa1d42df18037aa7c901110ebbc"
cd "${RUNNER_TEMP:-/tmp}"
curl -fsSL --retry 3 -o "$name.tar.xz" "https://github.com/BtbN/FFmpeg-Builds/releases/download/$tag/$name.tar.xz"
echo "$sum  $name.tar.xz" | sha256sum -c -
tar -xJf "$name.tar.xz"
echo "$PWD/$name/bin" >> "$GITHUB_PATH"
"$PWD/$name/bin/ffmpeg" -hide_banner -version | head -1

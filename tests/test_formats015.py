# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The FFmpeg formats and filters niveuler relies on, printed for each runner (#22), so a difference between two
machines shows in the log. `python -m pytest -q -s tests/test_formats015.py` prints the table."""
from niveuler import _ff

# filters every build has: without one of these a cut cannot be made
NEEDED_FILTERS = ["adeclick", "aformat", "afftdn", "aresample", "blend", "color", "concat", "crop", "ebur128", "fade", "format", "fps", "gblur", "highpass", "lowpass", "overlay", "pad", "pan", "scale", "setpts", "setsar", "split", "tpad", "trim", "volume", "xfade"]
# filters only some builds have, or only one kind of source needs: recorded, never required
OTHER_FILTERS = ["colorspace", "eq", "geq", "lut3d", "subtitles", "zscale"]
NEEDED_ENCODERS = ["aac", "ffv1", "flac", "gif", "pcm_s16le", "pcm_s24le", "png"]
OTHER_ENCODERS = ["ac3", "alac", "dnxhd", "eac3", "libaom-av1", "libmp3lame", "libopus", "libsvtav1", "libvpx-vp9", "libwebp_anim", "libx264", "libx265", "prores_ks", "h264_nvenc", "h264_videotoolbox", "h264_vaapi", "h264_qsv", "h264_mf", "libopenh264"]


def test_the_runner_records_its_ffmpeg_formats():
    encoders, filters = _ff.encoders(), _ff.filters()
    print(f"\nFFmpeg {'.'.join(map(str, _ff.version())) or 'version not numbered (a git build)'}")
    for kind, have, names in (("encoder", encoders, NEEDED_ENCODERS + OTHER_ENCODERS),
                              ("filter", filters, NEEDED_FILTERS + OTHER_FILTERS)):
        for name in names:
            print(f"{kind:8} {name:20} {'yes' if name in have else 'no'}")
    missing = [n for n in NEEDED_ENCODERS if n not in encoders] + [n for n in NEEDED_FILTERS if n not in filters]
    assert not missing, (f"this FFmpeg lacks {', '.join(missing)}, which niveuler needs: install a full build "
                         "(`niveuler doctor` says how for this system)")

"""Runs the video converter: ``python -m media`` (see service/meshbot-video.service)."""
from __future__ import annotations

import logging
import os
import shutil
import sys
import time

from common.constants import (
    _FILES_DRIVE_LABEL,
    _FILES_ROOT_SUBDIR,
    _VIDEO_COPIES_SUBDIR,
    _VIDEO_FFMPEG,
    _VIDEO_FFPROBE,
    _VIDEO_LOG_ERROR,
    _VIDEO_LOG_FORMAT,
    _VIDEO_LOG_NO_FFMPEG,
    _VIDEO_SCAN_SECONDS,
)
from media.video_converter import VideoConverter
from web.storage_scanner import drive_mount_path
from web.video_copies import VideoCopies


def main() -> None:
    """Converts waiting videos until stopped, looking again every so often."""
    logging.basicConfig(level=logging.INFO, format=_VIDEO_LOG_FORMAT)
    if shutil.which(_VIDEO_FFMPEG) is None or shutil.which(_VIDEO_FFPROBE) is None:
        sys.exit(_VIDEO_LOG_NO_FFMPEG)
    drive: str = drive_mount_path(_FILES_DRIVE_LABEL)
    root: str = os.path.join(drive, _FILES_ROOT_SUBDIR)
    converter: VideoConverter = VideoConverter(root, VideoCopies(os.path.join(drive, _VIDEO_COPIES_SUBDIR)))
    while True:
        worked: bool = False
        try:
            # Never write under the mount point while the drive is away.
            if os.path.isdir(root):
                worked = converter.convert_next()
        except OSError as exc:
            logging.warning(_VIDEO_LOG_ERROR.format(error=exc))
        if not worked:
            time.sleep(_VIDEO_SCAN_SECONDS)


if __name__ == "__main__":
    main()

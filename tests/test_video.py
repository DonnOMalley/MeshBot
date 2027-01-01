"""Tests for the browser-friendly video copies: naming, planning and converting."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from media.video_converter import VideoConverter
from media.video_plan import VideoPlan
from web.video_copies import VideoCopies


def _stream(kind: str, codec: str, index: int = 0, **extra: object) -> dict:
    return {"codec_type": kind, "codec_name": codec, "index": index, **extra}


H264: dict = _stream("video", "h264", pix_fmt="yuv420p", height=1080)
MPEG2: dict = _stream("video", "mpeg2video", pix_fmt="yuv420p", height=480)


class VideoPlanTests(unittest.TestCase):
    def test_browser_ready_files_are_left_alone(self) -> None:
        self.assertTrue(VideoPlan("a.mp4", [H264, _stream("audio", "aac", 1)]).native)
        self.assertTrue(VideoPlan("a.MOV", [H264]).native)
        self.assertTrue(VideoPlan("a.mp4", [_stream("audio", "aac")]).native)

    def test_what_needs_a_copy(self) -> None:
        self.assertFalse(VideoPlan("a.mpg", [MPEG2]).native)
        self.assertFalse(VideoPlan("a.avi", [H264]).native)
        self.assertFalse(VideoPlan("a.mp4", [H264, _stream("audio", "mp2", 1)]).native)
        self.assertFalse(VideoPlan("a.mp4", [_stream("video", "hevc", pix_fmt="yuv420p")]).native)

    def test_only_the_unplayable_stream_is_re_encoded(self) -> None:
        args: list[str] = VideoPlan("a.mov", [H264, _stream("audio", "pcm_s16le", 1)]).command("out.mp4")
        self.assertEqual(args[args.index("-c:v") + 1], "copy")
        self.assertEqual(args[args.index("-c:a") + 1], "aac")
        self.assertEqual(args[-1], "out.mp4")

    def test_tape_video_is_re_encoded_with_the_standard_definition_cap(self) -> None:
        args: list[str] = VideoPlan("a.mpg", [MPEG2, _stream("audio", "mp2", 1)]).command("out.mp4")
        self.assertEqual(args[args.index("-c:v") + 1], "libx264")
        self.assertEqual(args[args.index("-maxrate") + 1], "2500k")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg is not installed")
class VideoConverterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        self.root: str = os.path.join(self.dir, "Files")
        os.makedirs(self.root)
        self.copies: VideoCopies = VideoCopies(os.path.join(self.dir, ".files-playable"))
        self.converter: VideoConverter = VideoConverter(self.root, self.copies)
        # The temp folder may be a small RAM disk.
        space = patch("media.video_converter._VIDEO_MIN_FREE_BYTES", 0)
        space.start()
        self.addCleanup(space.stop)
        # Tests change the folder between conversions.
        rescan = patch("media.video_converter._VIDEO_SCAN_SECONDS", -1.0)
        rescan.start()
        self.addCleanup(rescan.stop)

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _clip(self, name: str, codec: str) -> str:
        path: str = os.path.join(self.root, name)
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=64x48:rate=10:duration=1",
             "-c:v", codec, "-pix_fmt", "yuv420p", path], check=True,
        )
        self._age(path)
        return path

    def _age(self, path: str) -> None:
        old: float = time.time() - 3600
        os.utime(path, (old, old))

    def test_converts_once_and_keeps_the_original(self) -> None:
        source: str = self._clip("tape.mpg", "mpeg2video")
        with open(source, "rb") as file:
            before: bytes = file.read()
        key: str = self.copies.key(source)
        self.assertTrue(self.converter.convert_next())
        self.assertEqual(self.copies.state(key), "ready")
        self.assertTrue(VideoPlan.probe(self.copies.copy_path(key)).native)
        self.assertFalse(self.converter.convert_next())
        with open(source, "rb") as file:
            self.assertEqual(file.read(), before)

    def test_renamed_video_keeps_its_copy(self) -> None:
        source: str = self._clip("tape.mpg", "mpeg2video")
        self.converter.convert_next()
        renamed: str = os.path.join(self.root, "Graduation.mpg")
        os.rename(source, renamed)
        self.assertEqual(self.copies.state(self.copies.key(renamed)), "ready")

    def test_videos_that_differ_only_in_the_middle_get_their_own_names(self) -> None:
        paths: list[str] = [os.path.join(self.root, name) for name in ("a.mpg", "b.mpg")]
        for path, middle in zip(paths, (b"a", b"b")):
            with open(path, "wb") as file:
                file.write(bytes(2 * 1024 * 1024) + middle + bytes(2 * 1024 * 1024))
        self.assertNotEqual(self.copies.key(paths[0]), self.copies.key(paths[1]))

    def test_a_video_is_only_named_by_the_converter(self) -> None:
        source: str = self._clip("tape.mpg", "mpeg2video")
        self.assertEqual(self.copies.known_key(source), "")
        self.assertEqual(self.copies.state(""), "waiting")
        self.converter.convert_next()
        self.assertEqual(self.copies.known_key(source), self.copies.key(source))

    def test_playable_video_is_only_marked(self) -> None:
        source: str = self._clip("phone.mp4", "libx264")
        self.converter.convert_next()
        self.assertEqual(self.copies.state(self.copies.key(source)), "native")

    def test_changed_extension_is_looked_at_again(self) -> None:
        source: str = self._clip("phone.mp4", "libx264")
        self.converter.convert_next()
        renamed: str = os.path.join(self.root, "phone.mkv")
        os.rename(source, renamed)
        self.assertEqual(self.copies.state(self.copies.key(renamed)), "waiting")
        self.converter.convert_next()
        self.assertEqual(self.copies.state(self.copies.key(renamed)), "ready")

    def test_sound_only_file_a_browser_cannot_open_is_noted(self) -> None:
        path: str = os.path.join(self.root, "memo.avi")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", path], check=True)
        self._age(path)
        self.converter.convert_next()
        self.assertEqual(self.copies.state(self.copies.key(path)), "failed")

    def test_unreadable_video_is_noted_and_not_retried(self) -> None:
        path: str = os.path.join(self.root, "broken.avi")
        # A playlist pretending to be a video must not be followed.
        with open(path, "w", encoding="utf-8") as file:
            file.write("#EXTM3U\n#EXTINF:1,\nfile:///etc/hostname\n")
        self._age(path)
        self.assertTrue(self.converter.convert_next())
        self.assertEqual(self.copies.state(self.copies.key(path)), "failed")
        self.assertFalse(self.converter.convert_next())

    def test_failure_note_holds_the_end_of_the_error_output(self) -> None:
        source: str = self._clip("tape.mpg", "mpeg2video")
        script: str = "head -c 100000 /dev/zero | tr '\\0' x >&2; echo boom >&2; exit 1"
        with patch.object(VideoPlan, "command", return_value=["sh", "-c", script]):
            self.converter.convert_next()
        with open(self.copies.failed_path(self.copies.key(source)), encoding="utf-8") as file:
            note: str = file.read()
        self.assertTrue(note.endswith("boom\n"))
        self.assertLessEqual(len(note), 2000)

    def test_trouble_with_the_machine_is_retried_later(self) -> None:
        source: str = self._clip("tape.mpg", "mpeg2video")
        key: str = self.copies.key(source)
        for script in ("echo 'No space left on device' >&2; exit 1", "exit 255", "kill -9 $$"):
            converter: VideoConverter = VideoConverter(self.root, self.copies)
            with patch.object(VideoPlan, "command", return_value=["sh", "-c", script]):
                self.assertTrue(converter.convert_next(), script)
            self.assertEqual(self.copies.state(key), "waiting", script)
            self.assertFalse(converter.convert_next(), script)
        with patch("media.video_converter._VIDEO_RETRY_SECONDS", -1.0):
            converter = VideoConverter(self.root, self.copies)
            with patch.object(VideoPlan, "command", return_value=["sh", "-c", "exit 255"]):
                converter.convert_next()
            self.assertTrue(converter.convert_next())
        self.assertEqual(self.copies.state(key), "ready")

    def test_copy_that_filled_the_drive_waits_for_more_room(self) -> None:
        self._clip("tape.mpg", "mpeg2video")
        script: str = "echo 'No space left on device' >&2; exit 1"
        usage = shutil.disk_usage(self.dir)._replace(free=5 * 1000 ** 3)
        with patch("media.video_converter._VIDEO_RETRY_SECONDS", -1.0), \
                patch("media.video_converter.shutil.disk_usage", return_value=usage) as disk:
            with patch.object(VideoPlan, "command", return_value=["sh", "-c", script]):
                self.assertTrue(self.converter.convert_next())
                self.assertFalse(self.converter.convert_next())
            disk.return_value = usage._replace(free=7 * 1000 ** 3)
            self.assertTrue(self.converter.convert_next())

    def test_untried_videos_go_before_retries_and_waits_double(self) -> None:
        first: str = self._clip("a.mpg", "mpeg2video")
        second: str = os.path.join(self.root, "b.mpg")
        shutil.copy(first, second)
        with open(second, "ab") as file:
            file.write(b"\0" * 4096)
        self._age(second)
        key: str = self.copies.key(first)
        with patch("media.video_converter.time.monotonic", return_value=0.0) as clock:
            with patch.object(VideoPlan, "command", return_value=["sh", "-c", "exit 255"]):
                self.converter.convert_next()
                clock.return_value = 3601.0
                self.converter.convert_next()
                self.assertEqual(self.converter._retry_at[self.copies.key(second)], 7201.0)
                self.converter.convert_next()
                self.assertEqual(self.converter._retry_at[key], 3601.0 + 7200.0)

    def test_video_too_big_for_the_space_is_passed_over(self) -> None:
        small: str = self._clip("small.mpg", "mpeg2video")
        big: str = os.path.join(self.root, "big.mpg")
        with open(big, "wb") as file:
            file.truncate(10 * 1000 ** 2)
        self._age(big)
        usage = shutil.disk_usage(self.dir)._replace(free=5 * 1000 ** 2)
        with patch("media.video_converter.shutil.disk_usage", return_value=usage):
            self.assertTrue(self.converter.convert_next())
            self.assertFalse(self.converter.convert_next())
        self.assertEqual(self.copies.state(self.copies.key(small)), "ready")
        self.assertEqual(self.copies.state(self.copies.key(big)), "waiting")

    def test_copy_finished_during_the_check_reads_as_ready(self) -> None:
        os.makedirs(self.copies.folder)

        def finish(_: str) -> float:
            with open(self.copies.copy_path("key"), "wb"):
                pass
            raise FileNotFoundError

        with patch("web.video_copies.os.path.getmtime", side_effect=finish):
            self.assertEqual(self.copies.state("key"), "ready")

    def test_copy_growing_into_the_space_kept_free_is_stopped(self) -> None:
        source: str = self._clip("tape.mpg", "mpeg2video")
        key: str = self.copies.key(source)
        part: str = self.copies.part_path(key)
        usage = shutil.disk_usage(self.dir)._replace(free=10 ** 12)
        low = usage._replace(free=0)
        script: str = 'touch "$0"; exec sleep 30'
        started: float = time.monotonic()
        with patch("media.video_converter._VIDEO_MIN_FREE_BYTES", 10 ** 9), \
                patch("media.video_converter._VIDEO_WATCH_SECONDS", 0.1), \
                patch("media.video_converter.shutil.disk_usage",
                      side_effect=lambda _: low if os.path.exists(part) else usage), \
                patch.object(VideoPlan, "command", return_value=["sh", "-c", script, part]):
            self.assertTrue(self.converter.convert_next())
        self.assertLess(time.monotonic() - started, 10.0)
        self.assertFalse(os.path.exists(part))
        self.assertEqual(self.copies.state(key), "waiting")

    def test_one_look_at_the_drive_serves_until_it_is_old(self) -> None:
        self._clip("a.mpg", "mpeg2video")
        with patch("media.video_converter._VIDEO_SCAN_SECONDS", 3600.0), \
                patch("media.video_converter.os.walk", wraps=os.walk) as walk:
            self.converter.convert_next()
            self.converter.convert_next()
        self.assertEqual(walk.call_count, 1)

    def test_waits_while_the_drive_is_nearly_full(self) -> None:
        source: str = self._clip("tape.mpg", "mpeg2video")
        with patch("media.video_converter._VIDEO_MIN_FREE_BYTES", shutil.disk_usage(self.dir).total + 1):
            self.assertFalse(self.converter.convert_next())
        self.assertEqual(self.copies.state(self.copies.key(source)), "waiting")

    def test_file_still_arriving_is_left_for_later(self) -> None:
        path: str = os.path.join(self.root, "new.mpg")
        with open(path, "wb") as file:
            file.write(b"partial")
        self.assertFalse(self.converter.convert_next())


if __name__ == "__main__":
    unittest.main()

"""Builds a ZIP of one folder under the Files root while it is being downloaded."""
from __future__ import annotations

import io
import os
import zipfile
from collections.abc import Iterator

from common.constants import (
    _FILES_INLINE_TYPES,
    _FILES_ZIP_COPY_BYTES,
    _FILES_ZIP_ROOT_NAME,
    _FILES_ZIP_SKIPPED_HEADER,
    _FILES_ZIP_SKIPPED_NAME,
    _FILES_ZIP_STORED_PREFIXES,
)
from web.file_browser import FileBrowser


class _ZipSink(io.RawIOBase):
    """Holds what ``zipfile`` has written until it is sent. Unseekable on purpose."""

    # region Protected Variables
    _data: bytearray
    # endregion Protected Variables

    # region Constructor
    def __init__(self) -> None:
        super().__init__()
        self._data = bytearray()
    # endregion Constructor

    # region Public Functions
    def writable(self) -> bool:
        """Always True."""
        return True

    def write(self, data: bytes) -> int:
        """Keeps *data* for the next ``take``."""
        self._data.extend(data)
        return len(data)

    def take(self) -> bytes:
        """Returns and forgets everything written since the last call."""
        data: bytes = bytes(self._data)
        self._data.clear()
        return data
    # endregion Public Functions


class FileZipper:
    """Zips a folder, with everything in it, a block at a time.

    Nothing is written to disk and only one block is held in memory, so a folder of
    any size can be downloaded and the first bytes go out at once. What goes in is
    what the Files page lists: no symlinks, and no musings folder unless allowed.
    Anything that can't be read is named in a note added to the ZIP.
    """

    # region Protected Variables
    _browser: FileBrowser
    # endregion Protected Variables

    # region Constructor
    def __init__(self, browser: FileBrowser) -> None:
        """Initialises the zipper.

        Args:
            browser: The browser for the root folder; its listings and path checks are reused.
        """
        self._browser = browser
    # endregion Constructor

    # region Protected Functions
    def _entry_name(self, top: str, folder: str, path: str) -> str:
        """The name inside the ZIP for *path*, under a folder named after *folder*."""
        inner: str = path[len(folder):].lstrip("/")
        name: str = f"{top}/{inner}"
        return name.encode("utf-8", "replace").decode("utf-8")

    def _compression(self, path: str) -> int:
        """Stores pictures, sound, video and PDFs as they are; compresses everything else."""
        kind: str = _FILES_INLINE_TYPES.get(os.path.splitext(path)[1].lower(), "")
        return zipfile.ZIP_STORED if kind.startswith(_FILES_ZIP_STORED_PREFIXES) else zipfile.ZIP_DEFLATED

    def _add_file(
        self, archive: zipfile.ZipFile, sink: _ZipSink, path: str | None, name: str, skipped: list[str]
    ) -> Iterator[bytes]:
        """Adds one file, yielding the ZIP bytes as they are produced."""
        source: io.BufferedReader | None = None
        info: zipfile.ZipInfo | None = None
        if path is not None:
            try:
                info = zipfile.ZipInfo.from_file(path, name, strict_timestamps=False)
                source = open(path, "rb")
            except OSError:
                source = None
        if source is None or info is None:
            skipped.append(name)
        else:
            info.compress_type = self._compression(path)
            with source, archive.open(info, "w") as target:
                block: bytes = source.read(_FILES_ZIP_COPY_BYTES)
                while block:
                    target.write(block)
                    yield sink.take()
                    block = source.read(_FILES_ZIP_COPY_BYTES)
    # endregion Protected Functions

    # region Public Functions
    def folder_name(self, folder: str) -> str:
        """The name of the ZIP's top folder, and of the ZIP itself without ``.zip``.

        Args:
            folder: Root-relative folder path; "" is the root.
        """
        return folder.rsplit("/", 1)[-1] or _FILES_ZIP_ROOT_NAME

    def stream(self, folder: str, show_protected: bool = False) -> Iterator[bytes]:
        """The ZIP of one folder, in pieces.

        Args:
            folder: Root-relative path of an existing folder, as ``listing`` returns it.
            show_protected: Include the musings folder.

        Returns:
            The bytes of the ZIP file, in order.
        """
        top: str = self.folder_name(folder)
        sink: _ZipSink = _ZipSink()
        skipped: list[str] = []
        pending: list[str] = [folder]
        with zipfile.ZipFile(sink, "w") as archive:
            while pending:
                current: str = pending.pop()
                listing: dict | None = self._browser.listing(current, show_protected)
                if listing is None:
                    skipped.append(self._entry_name(top, folder, current))
                elif not listing["entries"]:
                    archive.writestr(self._entry_name(top, folder, current).rstrip("/") + "/", b"")
                for entry in listing["entries"] if listing is not None else []:
                    path: str = str(entry["path"])
                    if entry["dir"]:
                        pending.append(path)
                    else:
                        yield from self._add_file(
                            archive, sink, self._browser.file_path(path, show_protected),
                            self._entry_name(top, folder, path), skipped,
                        )
                yield sink.take()
            if skipped:
                archive.writestr(
                    f"{top}/{_FILES_ZIP_SKIPPED_NAME}", "\n".join([_FILES_ZIP_SKIPPED_HEADER, *skipped]) + "\n"
                )
        yield sink.take()
    # endregion Public Functions

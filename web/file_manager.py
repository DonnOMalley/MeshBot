"""Changes files under the Files root: chunked uploads, new folders, renames, and deletes to a trash folder."""
from __future__ import annotations

import os
import re
import shutil
import tempfile
import threading
import time
from collections import OrderedDict
from datetime import datetime
from http import HTTPStatus
from typing import BinaryIO

from common.constants import (
    _FILES_COMPLETED_UPLOADS_KEPT,
    _FILES_EDIT_ENCODING,
    _FILES_EDIT_MAX_BYTES,
    _FILES_EDIT_TEMP_SUFFIX,
    _FILES_EDITABLE_EXTENSIONS,
    _FILES_ERR_EDIT_TOO_BIG,
    _FILES_ERR_BAD_UPLOAD,
    _FILES_ERR_EXISTS,
    _FILES_ERR_NAME_CHARS,
    _FILES_ERR_NAME_DOTS,
    _FILES_ERR_NAME_EMPTY,
    _FILES_ERR_NAME_END,
    _FILES_ERR_NAME_LONG,
    _FILES_ERR_NO_SPACE,
    _FILES_ERR_NOT_DIR,
    _FILES_ERR_NOT_EDITABLE,
    _FILES_ERR_NOT_FILE,
    _FILES_ERR_NOT_FOLDER,
    _FILES_ERR_OS,
    _FILES_ERR_ROOT,
    _MUSINGS_PROTECTED_MESSAGE,
    _FILES_ERR_TOO_DEEP,
    _FILES_ERR_UNIQUE,
    _FILES_ERR_UPLOAD_OFFSET,
    _FILES_ERR_UPLOAD_SIZE,
    _FILES_MARKDOWN_EXTENSION,
    _FILES_NAME_FIRST_PRINTABLE,
    _FILES_NAME_FORBIDDEN_CHARS,
    _FILES_NAME_MAX_BYTES,
    _FILES_NOT_FOUND,
    _FILES_PART_MAX_AGE_SECONDS,
    _FILES_PART_SUFFIX,
    _FILES_TRASH_STAMP_FORMAT,
    _FILES_UNIQUE_NAME_FORMAT,
    _FILES_UNIQUE_NAME_TRIES,
    _FILES_UPLOAD_CHUNK_BYTES,
    _FILES_UPLOAD_COPY_BYTES,
    _FILES_UPLOAD_ID_PATTERN,
    _FILES_UPLOAD_MAX_DEPTH,
    _FILES_UPLOAD_PATH_SEPARATOR,
    _FILES_UPLOAD_RESERVE_BYTES,
)
from web.file_action_error import FileActionError
from web.file_browser import FileBrowser


class FileManager:
    """Makes the changes the Files page asks for, always inside the browser's root.

    Deleted files and folders are moved, not erased: they go to
    ``<trash dir>/<time>/<their old path>``, which is outside the root (so the
    page can't see it) but on the same drive (so the move is instant). Uploads
    arrive in chunks into ``<uploads dir>/<upload id>.part``; when the last chunk
    lands the file is moved into its folder, getting a ``name (1).ext`` style name
    if the name is taken, so nothing is ever overwritten. A folder upload sends each
    file's path inside the folder; its folders are made (one level at a time, never
    through a symlink) only when a file in them has fully arrived. Chunks of one upload are
    handled one at a time, and a finished upload is remembered so a retried last
    chunk gets the saved file back instead of a second copy.

    Every method raises ``FileActionError`` with a plain-English message when the
    change can't be made.
    """

    # region Protected Variables
    _browser: FileBrowser
    _trash_dir: str
    _uploads_dir: str
    _lock: threading.Lock
    _upload_locks: dict[str, threading.Lock]
    _completed: OrderedDict[str, tuple[int, str]]
    # endregion Protected Variables

    # region Constructor
    def __init__(self, browser: FileBrowser, trash_dir: str, uploads_dir: str) -> None:
        """Initialises the manager.

        Args:
            browser: The browser for the root folder; its path checks are reused.
            trash_dir: Where deleted items are moved. Must be outside the root, on the same drive.
            uploads_dir: Where unfinished uploads are kept. Must be outside the root, on the same drive.
        """
        self._browser = browser
        self._trash_dir = trash_dir
        self._uploads_dir = uploads_dir
        self._lock = threading.Lock()
        self._upload_locks = {}
        self._completed = OrderedDict()
    # endregion Constructor

    # region Protected Functions
    def _refuse_protected(self, path: str) -> None:
        """Refuses a change to the musings folder, which only the musings-agent writes."""
        if self._browser.is_protected(self._browser.relative(path)):
            raise FileActionError(_MUSINGS_PROTECTED_MESSAGE, HTTPStatus.FORBIDDEN)

    def _existing(self, rel: str) -> str:
        """Absolute path of an existing file or folder (not the root itself)."""
        path: str | None = self._browser.resolve(rel)
        if path is None or not os.path.lexists(path):
            raise FileActionError(_FILES_NOT_FOUND, HTTPStatus.NOT_FOUND)
        if path == self._browser.root:
            raise FileActionError(_FILES_ERR_ROOT, HTTPStatus.BAD_REQUEST)
        self._refuse_protected(path)
        return path

    def _folder(self, rel: str) -> str:
        """Absolute path of an existing folder inside the root (the root itself is allowed)."""
        path: str | None = self._browser.resolve(rel)
        if path is None or not os.path.isdir(path):
            raise FileActionError(_FILES_ERR_NOT_FOLDER, HTTPStatus.NOT_FOUND)
        self._refuse_protected(path)
        return path

    def _unique_path(self, folder: str, name: str) -> str:
        """*folder*/*name*, or the first free ``name (n).ext`` when that is taken."""
        stem, ext = os.path.splitext(name)
        candidate: str = os.path.join(folder, name)
        tries: int = 0
        while os.path.lexists(candidate) and tries < _FILES_UNIQUE_NAME_TRIES:
            tries += 1
            candidate = os.path.join(folder, _FILES_UNIQUE_NAME_FORMAT.format(stem=stem, n=tries, ext=ext))
        if os.path.lexists(candidate):
            raise FileActionError(_FILES_ERR_UNIQUE.format(name=name), HTTPStatus.CONFLICT)
        return candidate

    def _remove_stale_parts(self) -> None:
        """Deletes unfinished uploads that have not been touched for a day."""
        cutoff: float = time.time() - _FILES_PART_MAX_AGE_SECONDS
        try:
            with os.scandir(self._uploads_dir) as found:
                for item in found:
                    if item.name.endswith(_FILES_PART_SUFFIX) and item.is_file(follow_symlinks=False) and item.stat().st_mtime < cutoff:
                        os.remove(item.path)
        except OSError:
            pass

    def _upload_lock(self, upload_id: str) -> threading.Lock:
        """The lock that keeps chunks of one upload from being written at the same time."""
        with self._lock:
            lock: threading.Lock = self._upload_locks.setdefault(upload_id, threading.Lock())
        return lock

    def _make_dirs(self, base: str, dirs: list[str]) -> str:
        """Makes each folder in *dirs* inside *base*, one level at a time, and returns the last.

        The whole chain is checked before anything is made: folders that already exist
        are reused, and a name taken by a file, or by a symlink (which could lead outside
        the root), is refused rather than followed. If making a folder still fails, the
        folders made by this call are removed again, so a failed upload leaves nothing
        behind. The caller holds the manager lock.
        """
        chain: list[str] = []
        current: str = base
        for name in dirs:
            current = os.path.join(current, name)
            chain.append(current)
            if os.path.islink(current) or (os.path.lexists(current) and not os.path.isdir(current)):
                raise FileActionError(_FILES_ERR_NOT_DIR.format(name=name), HTTPStatus.CONFLICT)
        made: list[str] = []
        try:
            for folder in chain:
                if not os.path.lexists(folder):
                    os.mkdir(folder)
                    made.append(folder)
        except OSError as exc:
            for folder in reversed(made):
                try:
                    os.rmdir(folder)
                except OSError:
                    pass
            raise FileActionError(_FILES_ERR_OS.format(error=exc.strerror), HTTPStatus.INTERNAL_SERVER_ERROR)
        return current

    def _finish_upload(self, upload_id: str, part: str, folder: str, path: list[str], size: int) -> dict:
        """Moves a complete upload into its folder (making any folders in *path*) under a free name and remembers it."""
        with self._lock:
            target: str = self._unique_path(self._make_dirs(folder, path[:-1]), path[-1])
            try:
                os.rename(part, target)
            except OSError as exc:
                raise FileActionError(_FILES_ERR_OS.format(error=exc.strerror), HTTPStatus.INTERNAL_SERVER_ERROR)
            rel: str = self._browser.relative(target)
            self._completed[upload_id] = (size, rel)
            while len(self._completed) > _FILES_COMPLETED_UPLOADS_KEPT:
                self._completed.popitem(last=False)
            self._upload_locks.pop(upload_id, None)
        self._browser.invalidate()
        return {"received": size, "done": True, "path": rel}

    def _store_chunk(self, upload_id: str, folder: str, path: list[str], offset: int, size: int, stream: BinaryIO) -> dict:
        """Checks where a chunk starts, appends it, and finishes the upload when it is complete.

        The caller holds this upload's lock.
        """
        finished: tuple[int, str] | None = self._completed.get(upload_id)
        result: dict
        if finished is not None and finished[0] == size:
            result = {"received": size, "done": True, "path": finished[1]}
        else:
            os.makedirs(self._uploads_dir, exist_ok=True)
            part: str = os.path.join(self._uploads_dir, upload_id + _FILES_PART_SUFFIX)
            if offset == 0:
                self._remove_stale_parts()
                self._check_space(size)
                open(part, "wb").close()
            if not os.path.isfile(part) or os.path.getsize(part) != offset:
                raise FileActionError(_FILES_ERR_UPLOAD_OFFSET, HTTPStatus.CONFLICT)
            stored: int = offset + self._append(part, stream, size - offset)
            if stored > size:
                os.remove(part)
                raise FileActionError(_FILES_ERR_UPLOAD_SIZE, HTTPStatus.BAD_REQUEST)
            result = self._finish_upload(upload_id, part, folder, path, size) if stored == size else {"received": stored}
        return result

    def _check_space(self, needed: int) -> None:
        """Refuses an upload that would leave less than the reserve free on the drive."""
        free: int = shutil.disk_usage(self._browser.root).free
        if needed + _FILES_UPLOAD_RESERVE_BYTES > free:
            raise FileActionError(_FILES_ERR_NO_SPACE, HTTPStatus.INSUFFICIENT_STORAGE)

    def _append(self, part: str, stream: BinaryIO, limit: int) -> int:
        """Copies *stream* onto the end of *part*, reading at most *limit* + 1 bytes.

        Reading one byte past the limit is how a chunk that is too long gets noticed.

        Returns:
            How many bytes were written.
        """
        written: int = 0
        remaining: int = limit + 1
        with open(part, "ab") as out:
            block: bytes = stream.read(min(_FILES_UPLOAD_COPY_BYTES, remaining))
            while block:
                out.write(block)
                written += len(block)
                remaining -= len(block)
                block = stream.read(min(_FILES_UPLOAD_COPY_BYTES, remaining)) if remaining > 0 else b""
        return written
    # endregion Protected Functions

    # region Public Functions
    @staticmethod
    def clean_name(name: str) -> str:
        """Checks a new file or folder name and returns it trimmed.

        Args:
            name: The name typed or uploaded (no folder part).

        Returns:
            The name without surrounding spaces.

        Raises:
            FileActionError: When the name is empty, only dots, too long, ends with a
                dot or space, or has a character Windows can't use.
        """
        cleaned: str = name.strip()
        if not cleaned:
            raise FileActionError(_FILES_ERR_NAME_EMPTY, HTTPStatus.BAD_REQUEST)
        if set(cleaned) == {"."}:
            raise FileActionError(_FILES_ERR_NAME_DOTS, HTTPStatus.BAD_REQUEST)
        if any(ch in _FILES_NAME_FORBIDDEN_CHARS or ord(ch) < _FILES_NAME_FIRST_PRINTABLE for ch in cleaned):
            raise FileActionError(_FILES_ERR_NAME_CHARS, HTTPStatus.BAD_REQUEST)
        if cleaned.endswith("."):
            raise FileActionError(_FILES_ERR_NAME_END, HTTPStatus.BAD_REQUEST)
        if len(cleaned.encode("utf-8")) > _FILES_NAME_MAX_BYTES:
            raise FileActionError(_FILES_ERR_NAME_LONG, HTTPStatus.BAD_REQUEST)
        return cleaned

    @staticmethod
    def clean_upload_path(name: str) -> list[str]:
        """Checks an uploaded file's name, which may include folders (``Trip/Day 1/photo.jpg``).

        Args:
            name: The file name, or its path inside an uploaded folder.

        Returns:
            Each checked part: the folders, then the file name last.

        Raises:
            FileActionError: When any part is not a valid name, or there are too many levels.
        """
        parts: list[str] = name.split(_FILES_UPLOAD_PATH_SEPARATOR)
        if len(parts) > _FILES_UPLOAD_MAX_DEPTH:
            raise FileActionError(_FILES_ERR_TOO_DEEP, HTTPStatus.BAD_REQUEST)
        return [FileManager.clean_name(part) for part in parts]

    def create_folder(self, parent_rel: str, name: str) -> str:
        """Makes a new, empty folder.

        Args:
            parent_rel: Root-relative folder to make it in.
            name: The new folder's name.

        Returns:
            The new folder's root-relative path.
        """
        parent: str = self._folder(parent_rel)
        target: str = os.path.join(parent, self.clean_name(name))
        with self._lock:
            try:
                os.mkdir(target)
            except FileExistsError:
                raise FileActionError(_FILES_ERR_EXISTS.format(name=os.path.basename(target)), HTTPStatus.CONFLICT)
            except OSError as exc:
                raise FileActionError(_FILES_ERR_OS.format(error=exc.strerror), HTTPStatus.INTERNAL_SERVER_ERROR)
        self._browser.invalidate()
        return self._browser.relative(target)

    def create_markdown(self, parent_rel: str, name: str) -> str:
        """Makes a new, empty Markdown file.

        Args:
            parent_rel: Root-relative folder to make it in.
            name: The new file's name; ``.md`` is added unless it already ends with it.

        Returns:
            The new file's root-relative path.

        Raises:
            FileActionError: For a bad name, a missing folder, a name already taken, or a drive error.
        """
        parent: str = self._folder(parent_rel)
        cleaned: str = self.clean_name(name)
        if os.path.splitext(cleaned)[1].lower() != _FILES_MARKDOWN_EXTENSION:
            cleaned = self.clean_name(cleaned + _FILES_MARKDOWN_EXTENSION)
        target: str = os.path.join(parent, cleaned)
        with self._lock:
            try:
                # "x" creates exclusively: nothing already there is overwritten or followed.
                with open(target, "xb"):
                    pass
            except FileExistsError:
                raise FileActionError(_FILES_ERR_EXISTS.format(name=cleaned), HTTPStatus.CONFLICT)
            except OSError as exc:
                raise FileActionError(_FILES_ERR_OS.format(error=exc.strerror), HTTPStatus.INTERNAL_SERVER_ERROR)
        self._browser.invalidate()
        return self._browser.relative(target)

    def rename(self, rel: str, name: str) -> str:
        """Renames a file or folder where it is (it stays in the same folder).

        Args:
            rel: Root-relative path of the item.
            name: Its new name. Changing only upper/lower case is allowed.

        Returns:
            The item's new root-relative path.
        """
        source: str = self._existing(rel)
        target: str = os.path.join(os.path.dirname(source), self.clean_name(name))
        with self._lock:
            if os.path.lexists(target) and not os.path.samefile(source, target):
                raise FileActionError(_FILES_ERR_EXISTS.format(name=os.path.basename(target)), HTTPStatus.CONFLICT)
            try:
                os.rename(source, target)
            except OSError as exc:
                raise FileActionError(_FILES_ERR_OS.format(error=exc.strerror), HTTPStatus.INTERNAL_SERVER_ERROR)
        self._browser.invalidate()
        return self._browser.relative(target)

    def save_text(self, rel: str, text: str) -> int:
        """Replaces the contents of an existing text file.

        The new text is written to a temporary file next to it and then swapped in,
        so a failure part-way never leaves a half-written file. Only an existing
        file of an editable type can be changed; nothing new is created.

        Args:
            rel: Root-relative path of the file.
            text: The complete new contents.

        Returns:
            The new size in bytes.
        """
        path: str = self._existing(rel)
        if not os.path.isfile(path):
            raise FileActionError(_FILES_ERR_NOT_FILE, HTTPStatus.BAD_REQUEST)
        if os.path.splitext(path)[1].lower() not in _FILES_EDITABLE_EXTENSIONS:
            raise FileActionError(_FILES_ERR_NOT_EDITABLE, HTTPStatus.BAD_REQUEST)
        data: bytes = text.encode(_FILES_EDIT_ENCODING)
        if len(data) > _FILES_EDIT_MAX_BYTES or os.path.getsize(path) > _FILES_EDIT_MAX_BYTES:
            raise FileActionError(_FILES_ERR_EDIT_TOO_BIG, HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        with self._lock:
            temp: str = ""
            try:
                # mkstemp makes a new, uniquely named file (created exclusively, never following a link),
                # so no existing file or symlink next to the target can be overwritten or followed.
                handle: int
                handle, temp = tempfile.mkstemp(suffix=_FILES_EDIT_TEMP_SUFFIX, dir=os.path.dirname(path))
                with os.fdopen(handle, "wb") as stream:
                    stream.write(data)
                shutil.copymode(path, temp)
                os.replace(temp, path)
            except OSError as exc:
                if temp and os.path.lexists(temp):
                    os.remove(temp)
                raise FileActionError(_FILES_ERR_OS.format(error=exc.strerror), HTTPStatus.INTERNAL_SERVER_ERROR)
        self._browser.invalidate()
        return len(data)

    def delete(self, rel: str) -> str:
        """Moves a file or folder (with everything in it) to the trash folder.

        Args:
            rel: Root-relative path of the item.

        Returns:
            Where it went, relative to the trash folder (``<time>/<old path>``).
        """
        source: str = self._existing(rel)
        old_rel: str = self._browser.relative(source)
        with self._lock:
            batch: str = self._unique_path(self._trash_dir, datetime.now().strftime(_FILES_TRASH_STAMP_FORMAT))
            target: str = os.path.join(batch, old_rel)
            try:
                os.makedirs(os.path.dirname(target))
                shutil.move(source, target)
            except OSError as exc:
                raise FileActionError(_FILES_ERR_OS.format(error=exc.strerror), HTTPStatus.INTERNAL_SERVER_ERROR)
        self._browser.invalidate()
        return os.path.relpath(target, self._trash_dir).replace(os.sep, "/")

    def received(self, upload_id: str) -> int:
        """How many bytes of an upload the server has: all of them once it has finished, 0 if it has none.

        Args:
            upload_id: The upload's id.
        """
        part: str = os.path.join(self._uploads_dir, upload_id + _FILES_PART_SUFFIX)
        valid: bool = re.fullmatch(_FILES_UPLOAD_ID_PATTERN, upload_id) is not None
        finished: tuple[int, str] | None = self._completed.get(upload_id)
        count: int = 0
        if finished is not None:
            count = finished[0]
        elif valid and os.path.isfile(part):
            count = os.path.getsize(part)
        return count

    def receive_chunk(self, folder_rel: str, name: str, upload_id: str, offset: int, size: int, stream: BinaryIO, length: int) -> dict:
        """Stores one chunk of an upload, and files the upload away once it is complete.

        A chunk at offset 0 starts (or restarts) the upload. Later chunks must start
        exactly where the stored data ends; if not, nothing is written and the
        error tells the page how much the server has, so it can carry on from there.
        Chunks of the same upload are handled one at a time, and any chunk of an
        upload that has already finished gets the finished reply again.

        Args:
            folder_rel: Root-relative folder the file goes in.
            name: The file's name, or for a folder upload its path inside the folder
                (``Trip/Day 1/photo.jpg``); missing folders are made when the file is complete.
            upload_id: 32 lowercase hex characters chosen by the page for this upload.
            offset: Where this chunk starts in the file.
            size: The whole file's size.
            stream: The request body holding the chunk.
            length: The chunk's length in bytes, from the request's Content-Length.

        Returns:
            ``{"received": <bytes stored>}`` while incomplete; once complete,
            ``{"received": size, "done": True, "path": <root-relative path>}``.

        Raises:
            FileActionError: For a bad request, a bad name, a missing folder, too little
                space, a chunk that doesn't line up (409, with ``received`` known), or a
                drive error.
        """
        folder: str = self._folder(folder_rel)
        path: list[str] = self.clean_upload_path(name)
        if (
            re.fullmatch(_FILES_UPLOAD_ID_PATTERN, upload_id) is None
            or offset < 0 or size < 0 or length < 0
            or length > _FILES_UPLOAD_CHUNK_BYTES or offset + length > size
        ):
            raise FileActionError(_FILES_ERR_BAD_UPLOAD, HTTPStatus.BAD_REQUEST)
        # A folder upload names a path, which could lead into the musings folder.
        self._refuse_protected(os.path.join(folder, *path))
        with self._upload_lock(upload_id):
            result: dict = self._store_chunk(upload_id, folder, path, offset, size, stream)
        return result
    # endregion Public Functions

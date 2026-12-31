"""The file tools for one home folder."""
from __future__ import annotations

from dataclasses import dataclass

from web.file_browser import FileBrowser
from web.file_manager import FileManager
from web.file_zipper import FileZipper


@dataclass(frozen=True)
class DriveHomeSpace:
    """A browser, manager and zipper that can't reach outside one home folder.

    Attributes:
        browser: Lists, searches and serves the folder's files.
        manager: Makes changes in the folder.
        zipper: Downloads folders in it.
    """

    browser: FileBrowser
    manager: FileManager
    zipper: FileZipper

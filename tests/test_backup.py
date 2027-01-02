"""Round trip of the nightly backup and restore scripts, on throwaway folders."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from common.constants import _SECRET_CONFIG_KEYS

_SERVICE: Path = Path(__file__).resolve().parent.parent / "service"


@unittest.skipUnless(shutil.which("gpg"), "gpg is not installed")
class BackupTests(unittest.TestCase):
    """Backs up a fake installation and restores it into an empty checkout."""

    # region Public Functions
    def setUp(self) -> None:
        """Builds a fake installation and a key pair."""
        self.root: Path = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        source: Path = self.root / "source"
        (source / "data" / "tiles").mkdir(parents=True)
        (source / "meshbot.config").write_text("secret = 1\n")
        (source / "data" / "salt.bin").write_bytes(b"salt")
        (source / "data" / "tiles" / "cached").write_text("tile")
        (self.root / "musings" / "log").mkdir(parents=True)
        (self.root / "musings" / "log" / "2026-12.md").write_text("a thought")
        secrets: Path = self.root / "home" / ".config" / "meshbot" / "secrets"
        secrets.mkdir(parents=True)
        (secrets / "app-api.token").write_text("token")
        keys: Path = self.root / "keys"
        keys.mkdir(mode=0o700)
        gpg: list[str] = ["gpg", "--homedir", str(keys), "--batch", "--quiet"]
        subprocess.run([*gpg, "--pinentry-mode", "loopback", "--passphrase", "", "--quick-generate-key",
                        "test", "rsa3072", "encr", "never"], check=True, capture_output=True)
        for name, option in (("public.asc", "--export"), ("secret.asc", "--export-secret-keys")):
            exported: bytes = subprocess.run([*gpg, "--armor", option], check=True, capture_output=True).stdout
            (self.root / name).write_bytes(exported)
        subprocess.run(["gpgconf", "--homedir", str(keys), "--kill", "all"], check=False)
        self.env: dict[str, str] = {
            **os.environ,
            "HOME": str(self.root / "home"),
            "MESHBOT_DIR": str(source),
            "BACKUP_DRIVE": "/",
            "BACKUP_DIR": str(self.root / "backups"),
            "PUBLIC_KEY": str(self.root / "public.asc"),
            "POCKET_ID_HOME": str(self.root / "no-pocket-id"),
            "CADDYFILE": str(self.root / "no-caddyfile"),
            "KEEP": "2",
            "MUSINGS_DIR": str(self.root / "musings"),
        }

    def test_restores_what_was_backed_up_without_the_tile_cache(self) -> None:
        """The config and data come back; downloaded tiles are left out."""
        self._run("backup.sh")
        archive: Path = next((self.root / "backups").iterdir())
        self.assertNotIn(b"secret = 1", archive.read_bytes())
        target: Path = self.root / "target"
        target.mkdir()
        self._run("restore.sh", str(archive), str(self.root / "secret.asc"),
                  MESHBOT_DIR=str(target), RESTORE_DIR=str(self.root / "out"), SKIP_INSTALL="1",
                  SECRETS_DIR=str(self.root / "restored-secrets"))
        self.assertEqual((self.root / "restored-secrets" / "app-api.token").read_text(), "token")
        self.assertEqual((target / "meshbot.config").read_text(), "secret = 1\n")
        self.assertEqual((target / "data" / "salt.bin").read_bytes(), b"salt")
        self.assertFalse((target / "data" / "tiles").exists())
        self.assertEqual((self.root / "out" / "musings" / "log" / "2026-12.md").read_text(), "a thought")

    def test_keeps_only_the_newest(self) -> None:
        """Older backups are removed."""
        folder: Path = self.root / "backups"
        folder.mkdir()
        for day in ("01", "02", "03"):
            (folder / f"meshbot-2000-01-{day}_000000.tar.gz.gpg").write_text("old")
        self._run("backup.sh")
        names: list[str] = sorted(path.name for path in folder.iterdir())
        self.assertEqual(len(names), 2)
        self.assertEqual(names[0], "meshbot-2000-01-03_000000.tar.gz.gpg")

    def test_saves_but_keeps_old_backups_when_the_musings_are_missing(self) -> None:
        """The rest is still saved, the run fails and nothing older is removed."""
        folder: Path = self.root / "backups"
        folder.mkdir()
        for day in ("01", "02", "03"):
            (folder / f"meshbot-2000-01-{day}_000000.tar.gz.gpg").write_text("old")
        with self.assertRaises(subprocess.CalledProcessError):
            self._run("backup.sh", MUSINGS_DIR=str(self.root / "gone"))
        self.assertEqual(len(list(folder.iterdir())), 4)

    def test_saves_the_rest_when_some_musings_cannot_be_read(self) -> None:
        """A partial copy still makes a readable backup, and nothing older is removed."""
        folder: Path = self.root / "backups"
        folder.mkdir()
        for day in ("01", "02", "03"):
            (folder / f"meshbot-2000-01-{day}_000000.tar.gz.gpg").write_text("old")
        locked: Path = self.root / "musings" / "log"
        locked.chmod(0o000)
        self.addCleanup(locked.chmod, 0o700)
        with self.assertRaises(subprocess.CalledProcessError):
            self._run("backup.sh")
        self.assertEqual(len(list(folder.iterdir())), 4)
        target: Path = self.root / "target"
        target.mkdir()
        self._run("restore.sh", str(max(folder.iterdir())), str(self.root / "secret.asc"),
                  MESHBOT_DIR=str(target), RESTORE_DIR=str(self.root / "out"), SKIP_INSTALL="1",
                  SECRETS_DIR=str(self.root / "restored-secrets"))
        self.assertEqual((target / "meshbot.config").read_text(), "secret = 1\n")

    def test_keeps_old_backups_when_a_named_secret_is_not_included(self) -> None:
        """A secret file outside the folder, or missing, fails the run without pruning."""
        folder: Path = self.root / "backups"
        folder.mkdir()
        for day in ("01", "02", "03"):
            (folder / f"meshbot-2000-01-{day}_000000.tar.gz.gpg").write_text("old")
        (self.root / "elsewhere").write_text("token")
        for named in (self.root / "elsewhere", "~/.config/meshbot/secrets/gone"):
            (self.root / "source" / "meshbot.config").write_text(f"AppApiTokenFile = {named}\n")
            with self.assertRaises(subprocess.CalledProcessError):
                self._run("backup.sh")
        self.assertTrue((folder / "meshbot-2000-01-01_000000.tar.gz.gpg").exists())

    def test_rejects_an_empty_secret_file_without_printing_the_value(self) -> None:
        """An empty file fails the run, and the message names only the setting."""
        secrets: Path = self.root / ".config" / "meshbot" / "secrets"
        secrets.mkdir(parents=True, exist_ok=True)
        (secrets / "blank.token").write_text("")
        for named in ("~/.config/meshbot/secrets/blank.token", "pasted-by-mistake"):
            (self.root / "source" / "meshbot.config").write_text(f"AppApiTokenFile = {named}\n")
            with self.assertRaises(subprocess.CalledProcessError) as caught:
                self._run("backup.sh")
            output: str = str(caught.exception.stderr)
            self.assertNotIn(named.rsplit("/", 1)[-1], output)

    def test_accepts_a_secret_in_the_folder(self) -> None:
        """A named file inside the secrets folder is a complete backup."""
        (self.root / "source" / "meshbot.config").write_text(
            "AppApiTokenFile = ~/.config/meshbot/secrets/app-api.token\n")
        self._run("backup.sh")

    def test_checks_every_secret_key(self) -> None:
        """The script's key list matches the bot's."""
        script: str = (_SERVICE / "backup.sh").read_text()
        listed: str = script.split("secret_keys='")[1].split("'")[0]
        self.assertEqual(set(listed.split("|")), set(_SECRET_CONFIG_KEYS))

    def test_musings_can_be_turned_off(self) -> None:
        """An empty setting backs up everything else without complaint."""
        self._run("backup.sh", MUSINGS_DIR="")

    def test_refuses_an_unmounted_drive(self) -> None:
        """Nothing is written when the drive is not mounted."""
        with self.assertRaises(subprocess.CalledProcessError):
            self._run("backup.sh", BACKUP_DRIVE=str(self.root))
        self.assertFalse((self.root / "backups").exists())
    # endregion Public Functions

    # region Protected Functions
    def _run(self, script: str, *args: str, **env: str) -> None:
        """Runs one of the service scripts against the fake installation."""
        subprocess.run(["bash", str(_SERVICE / script), *args], check=True, capture_output=True,
                       env={**self.env, **env})
    # endregion Protected Functions


if __name__ == "__main__":
    unittest.main()

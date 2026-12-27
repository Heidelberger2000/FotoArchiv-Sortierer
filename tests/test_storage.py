import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app import main


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        original = (main.ROOT, main.DATA)
        self.addCleanup(setattr, main, "ROOT", original[0])
        self.addCleanup(setattr, main, "DATA", original[1])
        main.ROOT = base / "photos"
        main.ROOT.mkdir()
        main.DATA = base / "data"

    def test_fresh_database_and_restart_preserves_settings(self):
        main.init()
        with main.db() as db:
            password = db.execute("SELECT password FROM users WHERE username='admin'").fetchone()[0]
            db.execute("UPDATE settings SET value='persisted-test' WHERE key='developer'")
        main.init()
        with main.db() as db:
            self.assertEqual(db.execute("SELECT password FROM users WHERE username='admin'").fetchone()[0], password)
            self.assertEqual(db.execute("SELECT value FROM settings WHERE key='developer'").fetchone()[0], "persisted-test")
        self.assertEqual((main.DATA / "sorter.sqlite3").stat().st_mode & 0o777, 0o600)
        self.assertFalse(list(main.DATA.glob(".fotoarchiv-writecheck-*")))

    def test_denied_storage_explains_problem(self):
        with patch("app.main.tempfile.NamedTemporaryFile", side_effect=PermissionError("permission denied")):
            with self.assertRaisesRegex(RuntimeError, r"Datenbank-Speicher nicht verfügbar: .*Prozess .*sorter-data"):
                main.init()
        self.assertFalse((main.DATA / "sorter.sqlite3").exists())

    def test_sqlite_failure_does_not_replace_database(self):
        main.init()
        database = main.DATA / "sorter.sqlite3"
        previous = database.read_bytes()
        with patch("app.main.sqlite3.connect", side_effect=sqlite3.OperationalError("unable to open database file")):
            with self.assertRaisesRegex(RuntimeError, "unable to open database file"):
                main.init()
        self.assertEqual(database.read_bytes(), previous)

    def test_rejects_database_symlink(self):
        main.DATA.mkdir()
        target = main.DATA.parent / "other.sqlite3"
        target.write_bytes(b"untouched")
        (main.DATA / "sorter.sqlite3").symlink_to(target)
        with self.assertRaisesRegex(RuntimeError, "Symbolischer Link"):
            main.init()
        self.assertEqual(target.read_bytes(), b"untouched")

import base64
import hashlib
import io
import os
from pathlib import Path
import sys
import tarfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github/scripts"))
import deployed
import sync


class Pages(unittest.TestCase):
    def setUp(self):
        self.expected = {"example": dict(version="1.0.0.2-1", sha256="a" * 64,
                                          signature=hashlib.sha256(b"sig").hexdigest())}

    def index(self, ver="1.0.0.2-1", digest="a" * 64, sig=b"sig", files=False):
        data = io.BytesIO()
        fields = {"NAME": "example", "ARCH": "x86_64", "VERSION": ver,
                  "FILENAME": sync.filename("example", ver), "SHA256SUM": digest,
                  "PGPSIG": base64.b64encode(sig).decode()}
        values = {"desc": "".join(f"%{k}%\n{v}\n\n" for k, v in fields.items())}
        if files:
            values["files"] = "%FILES%\nusr/bin/example\n"
        with tarfile.open(fileobj=data, mode="w:gz") as archive:
            for name, value in values.items():
                info = tarfile.TarInfo("example-" + ver + "/" + name)
                info.size = len(value)
                archive.addfile(info, io.BytesIO(value.encode()))
        return data.getvalue()

    def test_check_both_indexes_and_signature(self):
        db, files = self.index(), self.index(files=True)
        with patch.object(deployed, "get", side_effect=[db, files]):
            self.assertTrue(deployed.healthy(self.expected, attempts=1))
        for pair in [[db, db], [db, b"bad"], [self.index(ver="1.0.0.1-1"), files],
                     [self.index(digest="b" * 64), files], [db, self.index(sig=b"bad", files=True)]]:
            with patch.object(deployed, "get", side_effect=pair):
                self.assertFalse(deployed.healthy(self.expected, attempts=1))

    def test_eventual_consistency(self):
        with patch.object(deployed, "check", side_effect=[OSError(), None]) as check, \
                patch.object(deployed.time, "sleep") as sleep:
            self.assertTrue(deployed.healthy(self.expected, full=True))
            sleep.assert_called_once()
            check.assert_called_with(self.expected, True)

    def test_dispatch_only_accepts_registered_id(self):
        apps = {"example": {"repository_id": 123}}
        with patch.dict(os.environ, GITHUB_EVENT_NAME="workflow_dispatch", SOURCE_ID=""):
            self.assertTrue(sync.manual_rebuild(apps))
            os.environ["SOURCE_ID"] = "123"
            self.assertFalse(sync.manual_rebuild(apps))
            for invalid in ["456", "123 ", "https://invalid", "0123"]:
                os.environ["SOURCE_ID"] = invalid
                with self.assertRaises(ValueError):
                    sync.manual_rebuild(apps)

    def test_coalesced_notifications_recheck_all_sources(self):
        apps = {"one": {"repository_id": 1}, "two": {"repository_id": 2}}
        old = dict(version="1.0.0.1-1")
        new = dict(version="1.0.0.2-1")
        with patch.dict(os.environ, GITHUB_EVENT_NAME="workflow_dispatch", SOURCE_ID="2"), \
                patch.object(sync, "registry", return_value=apps), \
                patch.object(sync, "source", return_value=({}, new)), \
                patch.object(sync, "previous", return_value=[(old, {})]), \
                patch.object(sync, "history", return_value={}), \
                patch.object(sync, "download"), patch.object(sync, "fetch") as fetch, \
                patch.object(sync, "WORK"):
            os.environ.pop("GITHUB_OUTPUT", None)
            sync.prepare()
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual([c.args[0] for c in fetch.call_args_list], list(apps.values()))

    def test_restore_only_on_drift(self):
        item = self.expected["example"]
        for event, ok in [("schedule", True), ("schedule", False), ("workflow_dispatch", True)]:
            with patch.dict(os.environ, GITHUB_EVENT_NAME=event, SOURCE_ID="1"), \
                    patch.object(sync, "registry", return_value={"example": {"repository_id": 1}}), \
                    patch.object(sync, "source", return_value=({}, item)), \
                    patch.object(sync, "previous", return_value=[(item, {})]), \
                    patch.object(sync, "history", return_value={}), \
                    patch.object(sync, "deployed_state", return_value=self.expected), \
                    patch.object(deployed, "healthy", return_value=ok), \
                    patch.object(sync, "download") as download, patch.object(sync, "fetch") as fetch, \
                    patch.object(sync, "WORK") as work, patch.dict(os.environ, clear=False):
                os.environ.pop("GITHUB_OUTPUT", None)
                sync.prepare()
                self.assertEqual(download.call_count, 0 if ok else 2)
                fetch.assert_not_called()
                work.mkdir.assert_called_once()

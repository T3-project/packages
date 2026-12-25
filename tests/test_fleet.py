import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github/scripts"))
import fleet


class Inventory(unittest.TestCase):
    def test_synchronized_and_mixed_versions(self):
        url = f"https://github.com/{fleet.SDK}/releases/download/v0.2.0/pleiades-desktop-0.2.0.tgz"
        lock = {"packages": {"node_modules/@pleiades/desktop": {
            "version": "0.2.0", "resolved": url, "integrity": "sha512-example"}}}
        sha = "a" * 40
        repo = "T3-project/example"
        app = dict(repository=repo, tier="balanced", platforms=["arch"])
        entry = dict(repository=repo, arch=dict(commit=sha, version="1.2.3.4-1"))
        release = dict(name="Rolling 1.2.3+4", body="Source commit " + sha)
        for ver, expected in [("0.2.0", "ok"), ("0.1.0", "sdk")]:
            native = (f'[[package]]\nname="pleiades-desktop"\nversion="{ver}"\n'
                      f'source="git+https://github.com/{fleet.SDK}?rev={sha}#{sha}"')
            with patch.object(fleet, "api", side_effect=[dict(sha=sha), release]), \
                    patch.object(fleet, "read", side_effect=[json.dumps(lock), native.encode()]):
                self.assertEqual(fleet.report(app, entry, "0.2.0")[0], expected)

    def test_paused_and_missing_need_no_source_access(self):
        with patch.object(fleet, "api") as api:
            app = dict(repository="T3-project/example")
            self.assertEqual(fleet.report(app, None, "0.2.0")[0], "missing")
            self.assertEqual(fleet.report(dict(app, paused=True), None, "0.2.0")[0], "paused")
            api.assert_not_called()

    def test_in_progress_and_missing_downloads(self):
        repo = "T3-project/example"
        app = dict(repository=repo, platforms=["arch", "deb"])
        live = dict(repository=repo, arch=dict(commit="old", version="1.0.0.1-1"))
        with patch.object(fleet, "api", side_effect=[{"sha": "new"}, dict(name="Rolling 1.0.0+2", body="")]):
            self.assertEqual(fleet.report(app, live, "0.2.0")[0], "distribution,main,installers")

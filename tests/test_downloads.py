from pathlib import Path
import hashlib
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github/scripts"))
import catalog
import registry
import sync


class Downloads(unittest.TestCase):
    def setUp(self):
        self.app = dict(package="example", repository="T3-project/example", repository_id=1,
                        display_name='App "<>"', description="<script>alert(1)</script>",
                        category="productivity", platforms=["arch", "windows"],
                        channels=["rolling", "stable"], tier="balanced", paused=False)
        self.arch = dict(version="1.2.3.4-1", commit="a" * 40, sha256="b" * 64)
        self.exe = dict(name="example-1.2.3+4-setup.exe", sha256="c" * 64, bytes=100)

    def prepare(self, exe, channel="rolling"):
        version = "1.2.3+4" if channel == "rolling" else "1.2.3"
        payload = json.dumps(dict(schema=1, channel=channel, repository=self.app["repository"],
                                  version=version, commit=self.arch["commit"],
                                  artifacts=dict(arch=self.arch, windows=exe))).encode()
        bot = {"login": "github-actions[bot]"}
        def asset(name, sha, size):
            return dict(name=name, digest="sha256:" + sha, state="uploaded", id=7, uploader=bot, size=size)
        release = dict(name="Rolling " + version, tag_name="v" + version, author=bot,
                       prerelease=False, draft=False,
                       assets=[asset("release-manifest.json", hashlib.sha256(payload).hexdigest(), len(payload)),
                               asset(exe["name"], self.exe["sha256"], self.exe["bytes"])])
        return release, payload

    def test_escaped_static_pages_without_javascript(self):
        release, payload = self.prepare(self.exe)
        with patch.object(sync, "gh", return_value=payload), patch.object(sync, "api", return_value=[]):
            channels = sync.channels(self.app, release, self.arch)
        plan = {"example": dict(current=self.arch, installers=channels)}
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            catalog.render(site, plan, {"example": self.app})
            self.assertEqual(json.loads((site / "catalog.json").read_text())[0]["installers"], channels)
            self.assertEqual((site / "LICENSE-pleiades").read_bytes(),
                             (registry.ROOT / "third_party/pleiades/LICENSE").read_bytes())
            html = (site / "example.html").read_text()
            self.assertIn("example-1.2.3%2B4-setup.exe", html)
            self.assertIn(self.exe["sha256"], html)
            self.assertIn("sudo pacman -Syu example", html)
            self.assertNotIn("<script>alert", html)
            self.assertNotIn("Stable ·", html)
            self.assertIn('href="example.html"', (site / "index.html").read_text())

    def test_changed_and_unsafe_files_are_omitted(self):
        for change in [dict(bytes=99), dict(sha256="d" * 64), dict(name="../1.2.3+4-setup.exe")]:
            release, payload = self.prepare(dict(self.exe, **change))
            with patch.object(sync, "gh", return_value=payload), patch.object(sync, "api", return_value=[]):
                self.assertEqual(sync.channels(self.app, release, self.arch), {})

    def test_stable_requires_successful_tag_build(self):
        release, payload = self.prepare(dict(self.exe, name="example-1.2.3-setup.exe"), "stable")
        run = dict(head_repository={"id": 1}, head_sha=self.arch["commit"], event="push",
                   head_branch="v1.2.3", path=".github/workflows/release.yml", conclusion="success")
        for state in ["success", "failure"]:
            data = [[release], dict(sha=self.arch["commit"]), {"workflow_runs": [dict(run, conclusion=state)]}]
            with patch.object(sync, "api", side_effect=data), patch.object(sync, "gh", return_value=payload):
                if state == "success":
                    self.assertEqual(sync.stable(self.app)["version"], "1.2.3")
                else:
                    with self.assertRaises(ValueError):
                        sync.stable(self.app)

    def test_artwork_cannot_be_an_external_url(self):
        for path in ("../icon.png", "https://example.org/a.png", "image.svg", "image?a.png"):
            with self.assertRaises(ValueError):
                registry.validate_catalog(dict(self.app, artwork={"icon": path, "preview": "screen.png"}))

import concurrent.futures
import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".github/scripts"))
import registry
import snapshot
import sync


class Publication(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(contextlib.chdir(directory.name))
        self.app = dict(package="rs-notes", repository="T3-project/rs_notes", repository_id=123,
                        architecture="x86_64", enabled=True, channel="rolling", format="pkg.tar.zst")
        self.enterContext(patch.object(sync, "registry", return_value={"rs-notes": self.app}))

    def test_registry(self):
        path = Path("apps")
        for value in [[], [self.app, self.app], [dict(self.app, enabled=False)],
                      [dict(self.app, repository="other/rs_notes")],
                      [dict(self.app, architecture="any")], [dict(self.app, enabled=1)],
                      [dict(self.app, package="../bad")], [dict(self.app, url="https://example.org")]]:
            path.write_text(json.dumps(value))
            with self.assertRaises(ValueError):
                registry.registry(path)

    def test_versions(self):
        self.assertEqual(registry.version("0.1.7+2"), "0.1.7.2-1")
        for invalid in ["0.1.7+02", "0.1.7+0", "0.1.7+65536", "1.2.3", "v1.2.3+4", "a"]:
            with self.assertRaises(ValueError):
                registry.version(invalid)
        snapshot.check_version("0.1.7.10-1", "0.1.7.9-1")
        for old in ["0.1.7.10-1", "0.1.8.1-1"]:
            with self.assertRaises(ValueError):
                snapshot.check_version("0.1.7.10-1", old)

    def test_untrusted_source(self):
        with patch.object(sync, "gh", return_value=b'{"full_name":"other/repo"}'):
            with self.assertRaises(ValueError):
                sync.source(self.app)

    def test_release_commit_run_and_digest(self):
        commit = "a" * 40
        app = self.app
        bot = {"login": "github-actions[bot]"}
        digest = "b" * 64
        body = (f"Source commit {commit}\n\nBuild version 1.2.3+4\n\n"
                f"Source repository https://github.com/{app['repository']}\n\nArch SHA256 {digest}")
        release = dict(author=bot, tag_name="rolling", name="Rolling 1.2.3+4", body=body,
                       prerelease=True, draft=False, assets=[dict(state="uploaded", uploader=bot,
                       name=registry.filename("rs-notes", "1.2.3.4-1"), digest="sha256:" + digest)])
        run = dict(head_repository={"id": app["repository_id"]}, event="push", head_branch="main",
                   head_sha=commit, path=".github/workflows/release.yml", conclusion="success", run_number=4)
        info = dict(full_name=app["repository"], id=app["repository_id"], default_branch="main", private=False)

        def read(tag=commit, job=run, item=release):
            data = [item, {"object": {"sha": tag}}, {"sha": commit}, {"workflow_runs": [job]}]
            with patch.object(sync, "gh", return_value=json.dumps(info)), patch.object(sync, "api", side_effect=data):
                return sync.source(app)[1]
        self.assertEqual(read()["sha256"], digest)
        for bad in [dict(tag="moved"), dict(job=dict(run, conclusion="failure")),
                    dict(job=dict(run, run_number=5)), dict(item=dict(release, body=body[:-1]))]:
            with self.assertRaises(ValueError):
                read(**bad)

    def test_bad_checksum(self):
        path = Path("SHA256SUMS")
        path.write_text("bogus")
        with patch.object(sync, "download", return_value=path), self.assertRaises(ValueError):
            sync.fetch(self.app, {}, dict(version="0.1.7.2-1", sha256="a" * 64))

    def test_retention_retry_and_collision(self):
        records = [(dict(version=f"1.2.3.{i}-1", sha256=str(i)), {}) for i in range(6, 0, -1)]
        for n, digest, count in [(7, "7", 3), (6, "6", 4), (6, "changed", None)]:
            Path(str(digest)).mkdir()
            with contextlib.chdir(digest), patch.object(sync, "history", return_value={}), \
                    patch.object(sync, "source", return_value=({}, dict(version=f"1.2.3.{n}-1", sha256=digest))), \
                    patch.object(sync, "previous", return_value=records), patch.object(sync, "fetch") as fetch, \
                    patch.object(sync, "download") as download:
                if count is None:
                    with patch.object(sync, "warn") as warning:
                        sync.prepare()
                    warning.assert_called_once()
                    fetch.assert_not_called()
                    plan = json.loads(Path("work/plan.json").read_text())["rs-notes"]
                    self.assertEqual(plan["current"], records[0][0])
                    self.assertFalse(plan["new"])
                    continue
                sync.prepare()
                plan = json.loads(Path("work/plan.json").read_text())["rs-notes"]
                self.assertEqual(plan["old"], [r for r, _ in records[:count]])
                self.assertEqual(download.call_count, count * 2)
                self.assertEqual(fetch.call_count, int(n == 7))
                self.assertEqual(plan["new"], n == 7)

    def test_update_keeps_other_application(self):
        other = dict(self.app, package="other", repository="T3-project/other", repository_id=456)
        apps = {"rs-notes": self.app, "other": other}
        Path("apps").write_text(json.dumps(list(apps.values())))
        self.assertEqual(registry.registry(Path("apps")), apps)
        old = dict(version="1.0.0.1-1", sha256="a" * 64)
        new = dict(version="1.0.0.2-1", sha256="b" * 64)
        with patch.object(sync, "registry", return_value=apps), patch.object(sync, "history", return_value={}), \
                patch.object(sync, "previous", return_value=[(old, {})]), \
                patch.object(sync, "source", side_effect=[({}, new), ({}, old)]), \
                patch.object(sync, "fetch") as fetch, patch.object(sync, "download") as download:
            sync.prepare()
            fetch.assert_called_once_with(self.app, {}, new)
            download.assert_any_call(sync.CENTRAL, {}, registry.filename("other", old["version"]))
            plan = json.loads(Path("work/plan.json").read_text())
            self.assertEqual(plan["other"], dict(current=old, new=False, old=[old]))
            self.assertEqual(plan["rs-notes"], dict(current=new, new=True, old=[old]))

    def test_source_failure_and_first_release_do_not_block_sibling(self):
        apps = {"rs-notes": self.app, "other": {}, "first": {}}
        old = dict(version="1.0.0.1-1", sha256="a" * 64)
        new = dict(version="1.0.0.2-1", sha256="b" * 64)
        with patch.object(sync, "registry", return_value=apps), patch.object(sync, "history", return_value={}), \
                patch.object(sync, "previous", side_effect=[[(old, {})], [(old, {})], []]), \
                patch.object(sync, "source", side_effect=[ValueError(), ({}, new), KeyError()]), \
                patch.object(sync, "fetch") as fetch, patch.object(sync, "download"), \
                patch.object(sync, "warn") as warning:
            sync.prepare()
            fetch.assert_called_once_with(apps["other"], {}, new)
            self.assertEqual(warning.call_count, 2)
        plan = json.loads(Path("work/plan.json").read_text())
        self.assertEqual(plan["rs-notes"], dict(current=old, new=False, old=[old]))
        self.assertEqual(plan["other"], dict(current=new, new=True, old=[old]))
        self.assertNotIn("first", plan)

    def test_rejection_removes_partial_download_and_blocks_downgrade(self):
        old = dict(version="1.0.0.2-1", sha256="a" * 64)
        new = dict(version="1.0.0.3-1", sha256="b" * 64)
        Path("work").mkdir()
        def broken(repo, release, file):
            path = Path("work") / file
            if file == "SHA256SUMS":
                path.write_text(new["sha256"] + "  ./" + registry.filename("rs-notes", new["version"]))
                return path
            path.write_bytes(b"partial")
            raise ValueError("bad digest")
        with patch.object(sync, "download", side_effect=broken) as download, \
                patch.object(sync, "source", side_effect=[({}, new), ({}, dict(new, version="0.9.0.1-1"))]):
            for _ in range(2):
                self.assertEqual(sync.resolve("rs-notes", self.app, [(old, {})]), (old, False))
            self.assertEqual(download.call_count, 2)
            self.assertEqual(list(Path("work").iterdir()), [])

    def test_invalid_candidate_is_never_signed(self):
        old = dict(version="1.0.0.1-1")
        pkg = self.package("rs-notes", "1.0.0.2-1", "aarch64")
        item = dict(version="1.0.0.2-1", sha256=registry.sha(pkg))
        Path("work").mkdir()
        pkg.rename(Path("work") / pkg)
        plan = {"rs-notes": dict(new=True, current=item, old=[old])}
        path = Path("work/plan.json")
        path.write_text(json.dumps(plan))
        rejected = snapshot.invalid_candidates(plan, {"rs-notes": self.app})
        self.assertEqual(rejected, ["rs-notes"])
        sync.drop_invalid(rejected)
        self.assertFalse((Path("work") / pkg).exists())
        self.assertEqual(json.loads(path.read_text())["rs-notes"], dict(new=False, current=old, old=[old]))

    def test_corrupt_central_history_is_fatal(self):
        with patch.object(sync, "history", return_value={}), \
                patch.object(sync, "previous", side_effect=ValueError("Corrupt history")), \
                self.assertRaisesRegex(ValueError, "Corrupt history"):
            sync.prepare()

    def test_competing_publications(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/publish.yml").read_text())
        self.assertEqual(workflow["concurrency"], {"group": "t3-publication", "cancel-in-progress": False})
        new = {"arch-example-v1": dict(id=1, body="", draft=False, assets=[])}
        with patch.dict(os.environ, GITHUB_REPOSITORY=sync.CENTRAL, GITHUB_SHA="head"), \
                patch.object(sync, "api", return_value={"sha": "head"}), patch.object(sync, "history", return_value=new), \
                concurrent.futures.ThreadPoolExecutor(2) as pool:
            stale, latest = [pool.submit(sync.guard, sync.state(value)) for value in ({}, new)]
            self.assertIsInstance(stale.exception(), ValueError)
            self.assertIsNone(latest.result())

    def test_missing_key(self):
        result = subprocess.run(["bash", ROOT / ".github/scripts/sign.sh"], env={}, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"Missing signing key", result.stderr)

    def package(self, name, ver, arch="x86_64"):
        folder = Path("usr/bin")
        folder.mkdir(exist_ok=True, parents=True)
        (folder / name).write_text("example")
        Path(".PKGINFO").write_text(f"pkgname = {name}\npkgver = {ver}\narch = {arch}\nsize = 7\n")
        pkg = Path(registry.filename(name, ver))
        subprocess.run(["bsdtar", "--zstd", "-cf", pkg, ".PKGINFO", "usr"], check=True)
        (folder / name).unlink()
        return pkg

    def test_metadata(self):
        ver = "0.1.7.2-1"
        for name, arch in [("wrong", "x86_64"), ("rs-notes", "aarch64")]:
            with self.assertRaises(ValueError):
                snapshot.metadata(self.package(name, ver, arch), "rs-notes", ver)

    def test_multiple_packages(self):
        # Dummy signature bytes here only exercise repo-add's embedding, never signing.
        other = self.package("other", "0.1.0.1-1")
        digest = registry.sha(other)
        for value in ["0.1.7.2-1", "0.1.7.3-1"]:
            current = self.package("rs-notes", value)
            dest = Path(value)
            dest.mkdir()
            for pkg in (current, other):
                (dest / pkg).write_bytes(pkg.read_bytes())
                (dest / (pkg.name + ".sig")).write_bytes(b"fixture")
            snapshot.database(dest, {"other": "0.1.0.1-1", "rs-notes": value})
            self.assertEqual(digest, registry.sha(dest / other))
            self.assertFalse(any(p.is_symlink() for p in dest.iterdir()))

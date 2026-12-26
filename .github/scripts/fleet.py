"""Read-only release inventory for maintainers. No signing or deployment rights."""
import argparse
import json
import re
import sys
import tomllib

import automation
import deployed
from registry import registry, require, version
from sync import api, gh, SOURCE_ERRORS

SDK = "T3-project/pleiadesUIKit"


def read(repo, sha, path):
    return gh("api", "-H", "Accept: application/vnd.github.raw+json",
              f"repos/{repo}/contents/{path}?ref={sha}")


def consumer_versions(read_at):
    lock = json.loads(read_at("package-lock.json"))["packages"]
    selected = {key: item for key, item in lock.items() if key.startswith("node_modules/@pleiades/")}
    require(selected, "No Balanced npm modules")
    versions = set()
    for key, item in selected.items():
        value = item["version"]
        name = key.rsplit("/", 1)[1]
        expected = f"https://github.com/{SDK}/releases/download/v{value}/pleiades-{name}-{value}.tgz"
        require(item["resolved"] == expected and item["integrity"].startswith("sha512-"), "Unpinned SDK")
        versions.add(value)
    if "node_modules/@pleiades/desktop" in selected:
        native = tomllib.loads(read_at("src-tauri/Cargo.lock").decode())
        desktop, = [p for p in native["package"] if p["name"] == "pleiades-desktop"]
        require(re.fullmatch(r"git\+https://github\.com/T3-project/pleiadesUIKit\?rev=([0-9a-f]{40})#\1",
                             desktop["source"]), "Unpinned native SDK")
        versions.add(desktop["version"])
    return sorted(versions)


def lightweight_release():
    pages = json.loads(gh("api", "--paginate", "--slurp", f"repos/{SDK}/releases?per_page=100"))
    tags = [r["tag_name"] for page in pages for r in page
            if not r["prerelease"] and not r["draft"] and r["author"]["login"] == "github-actions[bot]"
            and re.fullmatch(r"lightweight-v[0-9]+\.[0-9]+\.[0-9]+", r["tag_name"])]
    if not tags:
        return None
    tag = max(tags, key=lambda t: tuple(map(int, t.removeprefix("lightweight-v").split("."))))
    return tag.removeprefix("lightweight-v"), api(SDK, "git/ref/tags/" + tag)["object"]["sha"]


def lightweight_pin(read_at):
    crate = "pleiades-lightweight"
    manifest = tomllib.loads(read_at("Cargo.toml").decode())["build-dependencies"][crate]
    lock = tomllib.loads(read_at("Cargo.lock").decode())
    pkg, = [p for p in lock["package"] if p["name"] == crate]
    rev = manifest["rev"]
    url = f"https://github.com/{SDK}.git"
    require(re.fullmatch("[a-f0-9]{40}", rev) and manifest["git"] == url
            and manifest["version"] == "=" + pkg["version"]
            and pkg["source"] == f"git+{url}?rev={rev}#{rev}", "Invalid Lightweight pin")
    return pkg["version"], rev


def report(app, entry, latest, lightweight=None):
    repo = app["repository"]
    if app.get("paused"):
        return ["paused", "-", "-", "-"]
    if not entry:
        return ["missing", "-", "-", "-"]
    require(entry["repository"] == repo, "Repository mismatch")
    head = api(repo, "commits/main")["sha"]
    release = api(repo, "releases/tags/rolling")
    rolling = version(release["name"].removeprefix("Rolling "))
    current = entry["arch"]
    issues = []
    if current["version"] != rolling or f'Source commit {current["commit"]}' not in release["body"].splitlines():
        issues.append("distribution")
    if current["commit"] != head:
        issues.append("main")
    versions = []
    if app.get("tier") == "balanced":
        versions = consumer_versions(lambda path: read(repo, head, path))
        if versions != [latest]:
            issues.append("sdk")
    if app.get("tier") == "lightweight":
        pin = lightweight_pin(lambda path: read(repo, head, path))
        versions = [pin[0]]
        if pin != lightweight:
            issues.append("sdk")
    if set(app.get("platforms", [])) - {"arch"} - entry.get("installers", {}).get("rolling", {}).get("files", {}).keys():
        issues.append("installers")
    return [",".join(issues) or "ok", ",".join(versions) or "-", rolling, current["version"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--automation", action="store_true",
                        help="also audit repo variables, App grants and deployed notifications")
    args = parser.parse_args()
    apps = registry()
    latest = api(SDK, "releases/latest")["tag_name"].removeprefix("v")
    live = json.loads(deployed.get("catalog.json", base="https://t3-project.github.io/packages/"))
    entries = {entry["package"]: entry for entry in live}
    require(len(entries) == len(live), "Duplicate live catalog entry")
    print("Balanced", latest)
    lightweight = None
    if any(app.get("tier") == "lightweight" and not app.get("paused") for app in apps.values()):
        lightweight = lightweight_release()
        print("Lightweight", lightweight[0] if lightweight else "unreleased")
    print("PACKAGE\tSTATE\tSDK (main)\tROLLING\tARCH (Pages)")
    failed = False
    for name, app in sorted(apps.items()):
        try:
            row = report(app, entries.get(name), latest, lightweight)
        except SOURCE_ERRORS + (OSError,) as error:
            row = ["unverified-" + type(error).__name__, "-", "-", "-"]
        print("\t".join([name, *row]))
        failed |= row[0] not in {"ok", "paused"}
    for name in sorted(entries.keys() - apps.keys()):
        print(name, "unregistered", sep="\t")
        failed = True
    if args.automation:
        print("REPOSITORY\tCHECK\tSTATE")
        for repo, check, state in automation.audit(SDK, apps, entries):
            print(repo, check, state, sep="\t")
            failed |= state not in {"enabled", "configured", "sent"}
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())

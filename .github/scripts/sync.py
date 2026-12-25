"""Only read from configured repositories. Never execute release content."""
import catalog
import deployed
import hashlib
import json
import os
import re
import subprocess
import sys

from registry import WORK, filename, registry, require, sha, version

CENTRAL = "T3-project/packages"


def gh(*args):
    return subprocess.check_output(["gh", *args], timeout=90)


def api(repo, endpoint):
    return json.loads(gh("api", f"repos/{repo}/{endpoint}"))


def asset(release, name):
    (item,) = [a for a in release["assets"] if a["name"] == name]
    require(item["state"] == "uploaded" and item["uploader"]["login"] == "github-actions[bot]"
            and re.fullmatch(r"sha256:[0-9a-f]{64}", item["digest"]), "Untrusted asset")
    return item


def download(repo, release, name):
    item = asset(release, name)
    require(0 < item["size"] <= 512 * 1024**2 and type(item["id"]) is int, "Invalid asset")
    path = WORK / name
    with path.open("xb") as out:
        subprocess.run(["gh", "api", f"repos/{repo}/releases/assets/{item['id']}",
                        "-H", "Accept: application/octet-stream"], check=True, stdout=out, timeout=180)
    require(path.stat().st_size == item["size"] and "sha256:" + sha(path) == item["digest"],
            "Asset checksum mismatch")
    return path


def source(app):
    repo = app["repository"]
    info = json.loads(gh("api", "repos/" + repo))
    require(info["full_name"] == repo and info["id"] == app["repository_id"]
            and not info["private"] and info["default_branch"] == "main", "Source mismatch")
    release = api(repo, "releases/tags/rolling")
    require(release["tag_name"] == "rolling" and release["prerelease"] and not release["draft"]
            and release["author"]["login"] == "github-actions[bot]", "Unexpected release")
    value = release["name"].removeprefix("Rolling ")
    ver = version(value)
    match = re.match(r"Source commit ([0-9a-f]{40})\n\nBuild version ([^\n]+)\n",
                     release["body"].replace("\r\n", "\n"))
    require(match and match[2] == value and release["name"] == "Rolling " + value,
            "Invalid release metadata")
    commit = match[1]
    require(api(repo, "git/ref/tags/rolling")["object"]["sha"] == commit ==
            api(repo, "commits/main")["sha"], "Moved tag or stale release")
    runs = api(repo, "actions/workflows/release.yml/runs?event=push&branch=main&head_sha=" + commit)
    require(any(run["head_repository"]["id"] == info["id"] and run["head_sha"] == commit
                and run["head_branch"] == "main" and run["event"] == "push"
                and run["path"] == ".github/workflows/release.yml"
                and run["conclusion"] == "success" and run["run_number"] == int(value.split("+")[1])
                for run in runs["workflow_runs"]), "No matching successful release run")
    file = filename(app["package"], ver)
    digest = asset(release, file)["digest"][7:]
    if digest != app.get("bootstrap_sha256"):
        lines = release["body"].splitlines()
        require(lines.count("Source repository https://github.com/" + repo) == 1
                and lines.count("Arch SHA256 " + digest) == 1, "Missing source or Arch digest")
    return release, dict(version=ver, commit=commit, repository=repo, sha256=digest)


def fetch(app, release, record):
    file = filename(app["package"], record["version"])
    try:
        sums = download(app["repository"], release, "SHA256SUMS")
        lines = [line for line in sums.read_text().splitlines() if line.endswith(file)]
        require(lines == [record["sha256"] + "  ./" + file], "Missing or ambiguous SHA256SUMS")
        download(app["repository"], release, file)
    except Exception:
        (WORK / file).unlink(missing_ok=True)
        raise
    finally:
        (WORK / "SHA256SUMS").unlink(missing_ok=True)


def history():
    pages = json.loads(gh("api", "--paginate", "--slurp", f"repos/{CENTRAL}/releases?per_page=100"))
    return {r["tag_name"]: r for page in pages for r in page if r["tag_name"].startswith("arch-")}


def state(releases):
    entries = sorted((tag, r["id"], r["body"], r["draft"],
                      sorted((a["id"], a["digest"]) for a in r["assets"]))
                     for tag, r in releases.items())
    return hashlib.sha256(json.dumps(entries).encode()).hexdigest()


def previous(name, app, releases):
    records = []
    for tag, release in releases.items():
        if tag.rpartition("-v")[0] != "arch-" + name:
            continue
        require(not release["draft"], "Incomplete history release. Inspect draft before retrying")
        item = json.loads(release["body"])
        file = filename(name, item["version"])
        require(tag == f"arch-{name}-v{item['version']}" and item["repository"] == app["repository"]
                and re.fullmatch("[a-f0-9]{40}", item["commit"])
                and asset(release, file)["digest"] == "sha256:" + item["sha256"],
                "Corrupt history")
        records.append((item, release))
    return sorted(records, key=lambda pair: list(map(int, pair[0]["version"][:-2].split("."))),
                  reverse=True)


def deployed_state(apps, releases):
    expected = {}
    for name, app in apps.items():
        records = previous(name, app, releases)
        if records:
            item, release = records[0]
            sig = filename(name, item["version"]) + ".sig"
            expected[name] = dict(item, signature=asset(release, sig)["digest"][7:])
    return expected


def verify():
    releases = history()
    guard(os.environ["EXPECTED"])
    require(state(releases) == os.environ["EXPECTED"], "Superseded deployment")
    require(deployed.healthy(deployed_state(registry(), releases), full=True, attempts=6),
            "Pages does not serve the signed release")


SOURCE_ERRORS = (ValueError, KeyError, TypeError, AttributeError, IndexError,
                 subprocess.CalledProcessError, subprocess.TimeoutExpired)


def version_order(item):
    return tuple(map(int, item["version"].removesuffix("-1").split(".")))


def warn(name, reason, retained):
    action = "keeping signed version" if retained else "omitting unverified first version"
    # Do not emit arbitrary release content as runner commands.
    message = f"{name}: {reason}, {action}"
    print("::warning::" + message)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
            print("- " + message, file=out)


def installers(app, release, channel, commit, value, arch_digest=None):
    """Accept a bot-produced manifest only for this exact release and commit."""
    entry = asset(release, "release-manifest.json")
    require(0 < entry["size"] <= 65536 and type(entry["id"]) is int, "Invalid manifest size")
    repo = app["repository"]
    data = gh("api", f"repos/{repo}/releases/assets/{entry['id']}", "-H", "Accept: application/octet-stream")
    require(entry["digest"] == "sha256:" + hashlib.sha256(data).hexdigest(), "Manifest digest mismatch")
    manifest = json.loads(data)
    require((manifest["schema"], manifest["repository"], manifest["channel"], manifest["version"],
             manifest["commit"]) == (1, repo, channel, value, commit), "Unexpected manifest")
    if arch_digest:
        require(manifest["artifacts"]["arch"]["sha256"] == arch_digest, "Arch manifest mismatch")
    files = {}
    for platform in app["platforms"]:
        if platform == "arch":
            continue
        item = manifest["artifacts"][platform]
        name = item["name"]
        candidate = asset(release, name)
        require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._+-]{1,200}", name)
                and name.endswith(catalog.FORMATS[platform]) and value in name
                and candidate["digest"] == "sha256:" + item["sha256"]
                and type(item["bytes"]) is int and 0 < item["bytes"] == candidate["size"],
                "Unexpected installer")
        files[platform] = {key: item[key] for key in ("name", "bytes", "sha256")}
    return {"version": value, "commit": commit, "files": files}


def stable(app):
    repo = app["repository"]
    releases = api(repo, "releases?per_page=100")
    releases = [r for r in releases if not r["prerelease"] and not r["draft"]
                and re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", r["tag_name"])]
    if not releases:
        return None
    release = max(releases, key=lambda r: tuple(map(int, r["tag_name"][1:].split("."))))
    tag = release["tag_name"]
    commit = api(repo, "commits/" + tag)["sha"]
    require(release["author"]["login"] == "github-actions[bot]" and re.fullmatch("[a-f0-9]{40}", commit),
            "Untrusted stable release")
    runs = api(repo, "actions/workflows/release.yml/runs?event=push&head_sha=" + commit)
    require(any(run["head_repository"]["id"] == app["repository_id"] and run["head_sha"] == commit
                and run["head_branch"] == tag and run["event"] == "push"
                and run["path"] == ".github/workflows/release.yml" and run["conclusion"] == "success"
                for run in runs["workflow_runs"]), "Missing stable build")
    return installers(app, release, "stable", commit, tag[1:])


def channels(app, release, item):
    result = {}
    for channel in app.get("channels", []):
        try:
            if channel == "rolling":
                value = release["name"].removeprefix("Rolling ")
                result[channel] = installers(app, release, channel, item["commit"], value, item["sha256"])
            elif channel == "stable":
                verified = stable(app)
                if verified:
                    result[channel] = verified
        except SOURCE_ERRORS as error:
            print(f"::warning::{app['package']}: {channel} installers unavailable ({type(error).__name__})")
    return result


def resolve(name, app, records, web=None):
    previous_item = records[0][0] if records else None
    if app.get("paused"):
        return previous_item, False
    try:
        release, item = source(app)
        if item != previous_item:
            if previous_item:
                require(version_order(item) > version_order(previous_item),
                        "Downgrade or changed release at the same version")
            fetch(app, release, item)
        if web is not None and app.get("channels"):
            web.update(channels(app, release, item))
        return item, item != previous_item
    except SOURCE_ERRORS as error:
        warn(name, type(error).__name__, bool(records))
    return previous_item, False


def manual_rebuild(apps):
    source_id = os.environ.get("SOURCE_ID", "")
    if source_id:
        require(any(str(app["repository_id"]) == source_id for app in apps.values()),
                "Unknown or disabled source")
    # A notification is a wake-up hint only. Never trust a supplied URL or version.
    # Re-read every source because GitHub can replace an older pending dispatch.
    return os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch" and not source_id


def prepare():
    WORK.mkdir()
    releases = history()
    plan = {}
    pending = {}
    apps = registry()
    force = manual_rebuild(apps)
    for name, app in apps.items():
        # Corruption in the central archive is always fatal.
        records = previous(name, app, releases)
        web = {}
        item, new = resolve(name, app, records, web)
        if not item:
            continue
        keep = records[:3 if new else 4]
        pending[name] = keep
        plan[name] = {"current": item, "new": new, "old": [v for v, _ in keep]}
        if web:
            plan[name]["installers"] = web
        print(name, item, "new" if new else "unchanged")
    require(plan, "No verified application to distribute")
    changed = force or any(p["new"] for p in plan.values())
    if not changed and os.getenv("GITHUB_EVENT_NAME") in ("schedule", "workflow_dispatch"):
        changed = not deployed.healthy(deployed_state(apps, releases), full=True)
        if changed:
            print("::warning::Rebuilding Pages from signed releases")
        elif any(app.get("channels") for app in apps.values()):
            try:
                live = deployed.get("catalog.json", base="https://t3-project.github.io/packages/")
                changed = live != catalog.listing(plan, apps).encode()
            except deployed.ERRORS:
                changed = True
    if changed or os.getenv("GITHUB_EVENT_NAME") not in ("schedule", "workflow_dispatch"):
        for name, keep in pending.items():
            for old, entry in keep:
                file = filename(name, old["version"])
                for path in (file, file + ".sig"):
                    download(CENTRAL, entry, path)
    (WORK / "plan.json").write_text(json.dumps(plan))
    (WORK / "before").write_text(state(releases))
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print(f"changed={str(changed).lower()}", file=out)


def drop_invalid(rejected):
    path = WORK / "plan.json"
    plan = json.loads(path.read_text())
    for name in rejected:
        entry = plan[name]
        require(entry["new"] and name in registry(), "Cannot drop signed history")
        (WORK / filename(name, entry["current"]["version"])).unlink()
        warn(name, "invalid package metadata", bool(entry["old"]))
        if entry["old"]:
            entry.pop("installers", None)
            entry.update(current=entry["old"][0], new=False)
        else:
            del plan[name]
    require(plan, "No valid application left")
    path.write_text(json.dumps(plan))


def guard(expected):
    require(os.environ["GITHUB_REPOSITORY"] == CENTRAL and
            api(CENTRAL, "commits/main")["sha"] == os.environ["GITHUB_SHA"]
            and state(history()) == expected, "Superseded snapshot")


def archive():
    plan = json.loads((WORK / "plan.json").read_text())
    guard((WORK / "before").read_text())
    apps = registry()
    require(plan and plan.keys() <= apps.keys(), "Unexpected applications")
    archived = history()
    for name, app in apps.items():
        if name not in plan:
            require(not previous(name, app, archived), "Missing archived application")
        elif plan[name]["new"]:
            require(source(app)[1] == plan[name]["current"], "Release moved during synchronization")
    for name in plan:
        item = plan[name]["current"]
        if plan[name]["new"]:
            file = filename(name, item["version"])
            require(sha(WORK / file) == item["sha256"], "Changed package")
            tag = f"arch-{name}-v{item['version']}"
            gh("release", "create", tag, WORK / file, WORK / (file + ".sig"),
               "-R", CENTRAL, "--notes", json.dumps(item, sort_keys=True),
               "--title", tag, "--latest=false", "--target", os.environ["GITHUB_SHA"])
    releases = history()
    for name in plan:
        latest, release = previous(name, apps[name], releases)[0]
        require(latest == plan[name]["current"], "Unexpected latest release")
        sig = filename(name, latest["version"]) + ".sig"
        require(asset(release, sig)["digest"] == "sha256:" + sha(WORK / sig), "Signature changed")
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("state=" + state(releases), file=out)


if __name__ == "__main__":
    if sys.argv[1] == "filter":
        drop_invalid(json.load(sys.stdin))
    elif sys.argv[1] == "guard":
        guard(os.environ["EXPECTED"])
    else:
        {"prepare": prepare, "archive": archive, "verify": verify}[sys.argv[1]]()

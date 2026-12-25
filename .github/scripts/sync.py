"""Only read from configured repositories. Never execute release content."""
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
    return subprocess.check_output(["gh", *args])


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
                        "-H", "Accept: application/octet-stream"], check=True, stdout=out)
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
    sums = download(app["repository"], release, "SHA256SUMS")
    lines = [line for line in sums.read_text().splitlines() if line.endswith(file)]
    require(lines == [record["sha256"] + "  ./" + file], "Missing or ambiguous SHA256SUMS")
    sums.unlink()
    download(app["repository"], release, file)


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


def prepare():
    WORK.mkdir()
    releases = history()
    plan = {}
    pending = {}
    apps = registry()
    for name, app in apps.items():
        release, item = source(app)
        records = previous(name, app, releases)
        same = bool(records) and records[0][0]["version"] == item["version"]
        if same:
            require(item == records[0][0], "Same version changed bytes or commit")
        keep = records[:4 if same else 3]
        pending[name] = (release, keep)
        plan[name] = {"current": item, "new": not same, "old": [v for v, _ in keep]}
        print(name, item, "new" if not same else "unchanged")
    changed = any(p["new"] for p in plan.values())
    if not changed and os.getenv("GITHUB_EVENT_NAME") == "schedule":
        changed = not deployed.healthy(deployed_state(apps, releases), full=True)
        if changed:
            print("::warning::Rebuilding Pages from signed releases")
    if changed or os.getenv("GITHUB_EVENT_NAME") != "schedule":
        for name, (release, keep) in pending.items():
            if plan[name]["new"]:
                fetch(apps[name], release, plan[name]["current"])
            for old, entry in keep:
                file = filename(name, old["version"])
                for path in (file, file + ".sig"):
                    download(CENTRAL, entry, path)
    (WORK / "plan.json").write_text(json.dumps(plan))
    (WORK / "before").write_text(state(releases))
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print(f"changed={str(changed).lower()}", file=out)


def guard(expected):
    require(os.environ["GITHUB_REPOSITORY"] == CENTRAL and
            api(CENTRAL, "commits/main")["sha"] == os.environ["GITHUB_SHA"]
            and state(history()) == expected, "Superseded snapshot")


def archive():
    plan = json.loads((WORK / "plan.json").read_text())
    guard((WORK / "before").read_text())
    apps = registry()
    require(plan.keys() == apps.keys(), "Unexpected applications")
    for name, app in apps.items():
        require(source(app)[1] == plan[name]["current"], "Release moved during synchronization")
    for name in apps:
        item = plan[name]["current"]
        if plan[name]["new"]:
            file = filename(name, item["version"])
            require(sha(WORK / file) == item["sha256"], "Changed package")
            tag = f"arch-{name}-v{item['version']}"
            gh("release", "create", tag, WORK / file, WORK / (file + ".sig"),
               "-R", CENTRAL, "--notes", json.dumps(item, sort_keys=True),
               "--title", tag, "--latest=false", "--target", os.environ["GITHUB_SHA"])
    releases = history()
    for name, app in registry().items():
        latest, release = previous(name, app, releases)[0]
        require(latest == plan[name]["current"], "Unexpected latest release")
        sig = filename(name, latest["version"]) + ".sig"
        require(asset(release, sig)["digest"] == "sha256:" + sha(WORK / sig), "Signature changed")
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("state=" + state(releases), file=out)


if __name__ == "__main__":
    if sys.argv[1] == "guard":
        guard(os.environ["EXPECTED"])
    else:
        {"prepare": prepare, "archive": archive, "verify": verify}[sys.argv[1]]()

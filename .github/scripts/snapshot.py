"""Offline Arch validation and repository assembly. No GitHub or signing credentials."""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from registry import PIN, ROOT, WORK, filename, registry, require, sha

SITE = Path("site")
KEY = ROOT / "keys/t3.asc"


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def keyring():
    require(KEY.read_text().startswith("-----BEGIN PGP PUBLIC KEY BLOCK-----")
            and "PRIVATE KEY" not in KEY.read_text(), "Expected public key")
    lines = output("gpg", "--batch", "--with-colons", "--show-keys", KEY).splitlines()
    primary = [lines[i + 1].split(":")[9] for i, line in enumerate(lines) if line.startswith("pub:")]
    require(primary == [PIN] and all(line.split(":")[1] not in {"e", "r", "d", "i"}
            for line in lines if line.startswith("pub:")), "Wrong or unusable public key")
    subprocess.run(["gpg", "--batch", "--quiet", "--import", KEY], check=True)


def check_version(current, older):
    require(output("vercmp", current, older) == "1", "Downgrade or duplicate version")


def metadata(pkg, name, ver):
    require(output("pacman", "-Qp", pkg) == f"{name} {ver}", "Wrong package identity")
    fields = output("bsdtar", "-xOf", pkg, ".PKGINFO").splitlines()
    for key, expected in {"pkgname": name, "pkgver": ver, "arch": "x86_64"}.items():
        require([line for line in fields if line.startswith(key + " = ")] == [f"{key} = {expected}"],
                "Unexpected " + key)
    subprocess.run(["pacman", "-Qip", pkg], check=True, stdout=subprocess.DEVNULL)
    paths = output("pacman", "-Qlp", pkg).splitlines()
    require(paths and all(p.startswith(name + " /usr/") and ".." not in Path(p).parts
                          for p in paths), "Only packages under /usr are supported")
    require(".INSTALL" not in output("bsdtar", "-tf", pkg).splitlines(), "Install hook rejected")


def verify(pkg):
    status = output("gpg", "--batch", "--status-fd=1", "--verify", str(pkg) + ".sig", pkg)
    valid = [line.split()[-1] for line in status.splitlines() if line.startswith("[GNUPG:] VALIDSIG ")]
    require(valid == [PIN], "Invalid package signer")


def invalid_candidates(plan, apps):
    rejected = []
    for name, entry in plan.items():
        if entry["new"]:
            require(name in apps, "Unregistered application")
            ver = entry["current"]["version"]
            pkg = WORK / filename(name, ver)
            require(sha(pkg) == entry["current"]["sha256"], "Staging checksum mismatch")
            try:
                metadata(pkg, name, ver)
            except (ValueError, subprocess.CalledProcessError):
                rejected.append(name)
    return rejected


def validate(plan, apps, signed):
    require(plan and plan.keys() <= apps.keys(), "Application set changed")
    expected = {"before", "plan.json"}
    current = {}
    for name, entry in plan.items():
        item = entry["current"]
        old = entry["old"]
        require(entry["new"] or (old and old[0] == item), "Inconsistent retry")
        items = [item] + old if entry["new"] else old
        require(1 <= len(items) <= 4, "Invalid retention")
        for i, record in enumerate(items):
            ver = record["version"]
            if i:
                check_version(items[i - 1]["version"], ver)
            file = filename(name, ver)
            pkg = WORK / file
            require(record["repository"] == apps[name]["repository"] and sha(pkg) == record["sha256"],
                    "Wrong repository or checksum")
            metadata(pkg, name, ver)
            expected.add(file)
            if signed or i or not entry["new"]:
                verify(pkg)
                expected.add(file + ".sig")
        current[name] = item["version"]
    require(all(p.is_file() and not p.is_symlink() for p in WORK.iterdir()) and
            {p.name for p in WORK.iterdir()} == expected, "Unexpected staging files")
    return current


def database(dest, current):
    files = [filename(name, ver) for name, ver in current.items()]
    subprocess.run(["repo-add", "--include-sigs", "t3.db.tar.gz", *files], cwd=dest, check=True)
    for kind in ("db", "files"):
        db = dest / ("t3." + kind)
        db.unlink()
        shutil.copyfile(str(db) + ".tar.gz", db)
        entries = output("bsdtar", "-tf", db).splitlines()
        require(sorted(p for p in entries if p.endswith("/desc")) ==
                sorted(f"{name}-{ver}/desc" for name, ver in current.items()), "Invalid index")
        for name, ver in current.items():
            file = filename(name, ver)
            desc = output("bsdtar", "-xOf", db, f"{name}-{ver}/desc").splitlines()
            for key, value in {"NAME": name, "VERSION": ver, "FILENAME": file,
                               "ARCH": "x86_64", "SHA256SUM": sha(dest / file)}.items():
                require(desc[desc.index(f"%{key}%") + 1] == value, "Invalid index " + key)
            signature = base64.b64decode(desc[desc.index("%PGPSIG%") + 1], validate=True)
            subprocess.run(["cmp", "-", dest / (file + ".sig")], input=signature, check=True)
            if kind == "files":
                require("usr/" in output("bsdtar", "-xOf", db, f"{name}-{ver}/files"), "No files")


def assemble(current, apps):
    dest = SITE / "arch/x86_64"
    dest.mkdir(parents=True)
    for pkg in WORK.glob("*.pkg.tar.zst*"):
        shutil.copyfile(pkg, dest / pkg.name)
    database(dest, current)
    (SITE / "keys").mkdir()
    shutil.copyfile(KEY, SITE / "keys/t3.asc")
    shutil.copyfile(ROOT / "install.sh", SITE / "install.sh")
    rows = []
    for name, ver in current.items():
        url = "https://github.com/" + apps[name]["repository"]
        rows.append(f'<li><a href="{url}">{name}</a> <code>{ver}</code> · '
                    f'<a href="{url}/releases">GitHub Releases</a></li>')
    page = (ROOT / "index.html").read_text().replace("<!-- applications -->", "\n".join(rows))
    (SITE / "index.html").write_text(page.replace("<!-- example -->", next(iter(current))))
    require(not any(p.is_symlink() for p in SITE.rglob("*")), "Symlink in Pages")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as home:
        os.environ["GNUPGHOME"] = home
        keyring()
        apps = registry()
        if sys.argv[1] != "config":
            plan = json.loads((WORK / "plan.json").read_text())
            if sys.argv[1] == "candidates":
                print(json.dumps(invalid_candidates(plan, apps)))
                sys.exit(0)
            current = validate(plan, apps, sys.argv[1] == "build")
            if sys.argv[1] == "build":
                assemble(current, apps)

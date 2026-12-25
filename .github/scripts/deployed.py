"""Compare the actual HTTPS repository with immutable, verified release assets."""
import base64
import hashlib
import http.client
import io
import shutil
from pathlib import Path
import subprocess
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zlib

from registry import PIN, ROOT, filename, require

BASE = "https://t3-project.github.io/packages/arch/x86_64/"
LIMIT = 64 * 1024**2
ERRORS = (http.client.HTTPException, ValueError, OSError, EOFError, tarfile.TarError, zlib.error,
          subprocess.CalledProcessError, urllib.error.URLError)


def get(name, limit=LIMIT, base=BASE):
    url = base + name
    request = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(request, timeout=30) as response:
        require(response.status == 200 and response.url == url, "Unexpected Pages response")
        data = response.read(limit + 1)
        require(0 < len(data) <= limit, "Invalid size for " + name)
        return data


def field(lines, key):
    label = "%" + key + "%"
    require(lines.count(label) == 1 and lines[-1] != label, "Missing or duplicate " + key)
    return lines[lines.index(label) + 1]


def check_index(data, kind, expected):
    # Parse in memory. Never unpack names or links supplied by the server.
    records = {name + "-" + item["version"]: (name, item) for name, item in expected.items()}
    missing = {prefix + "/" + leaf for prefix in records
               for leaf in (["desc", "files"] if kind == "files" else ["desc"])}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive:
            if member.isdir():
                continue
            require(member.isfile() and member.name in missing and member.size <= LIMIT,
                    "Unexpected entry in t3." + kind)
            missing.remove(member.name)
            prefix, leaf = member.name.split("/")
            name, item = records[prefix]
            lines = archive.extractfile(member).read().decode().splitlines()
            if leaf == "files":
                require("%FILES%" in lines and any(p.startswith("usr/") for p in lines),
                        "Missing file list for " + name)
                continue
            for key, value in {"NAME": name, "ARCH": "x86_64", "VERSION": item["version"],
                               "FILENAME": filename(name, item["version"]),
                               "SHA256SUM": item["sha256"]}.items():
                require(field(lines, key) == value, "Incorrect " + key + " for " + name)
            sig = base64.b64decode(field(lines, "PGPSIG"), validate=True)
            require(hashlib.sha256(sig).hexdigest() == item["signature"], "Wrong embedded signature")
    require(not missing, "Incomplete t3." + kind)


def verify_payload(key, file, item, destination=None):
    signature = get(file + ".sig", 1024**2)
    require(hashlib.sha256(signature).hexdigest() == item["signature"], "Wrong detached signature")
    with tempfile.TemporaryDirectory() as scratch:
        sig = Path(scratch) / "package.sig"
        sig.write_bytes(signature)
        # Stream packages so the runner never needs an in-memory copy of a large app.
        url = BASE + file
        digest = hashlib.sha256()
        size = 0
        package = Path(scratch) / file
        with urllib.request.urlopen(url, timeout=45) as response, package.open("xb") as out:
            require(response.status == 200 and response.url == url, "Unexpected package response")
            while chunk := response.read(1024**2):
                size += len(chunk)
                require(size <= 512 * 1024**2, "Oversize package")
                digest.update(chunk)
                out.write(chunk)
        require(digest.hexdigest() == item["sha256"], "Wrong deployed bytes for " + file)
        status = subprocess.check_output(["gpgv", "--homedir", scratch, "--keyring", key,
                                          "--status-fd=1", sig, package], text=True)
        require([s.split()[-1] for s in status.splitlines() if s.startswith("[GNUPG:] VALIDSIG ")]
                == [PIN], "Invalid package signer")
        if destination:
            shutil.copyfile(package, destination / file)
            shutil.copyfile(sig, destination / (file + ".sig"))


def keyring(scratch):
    key = Path(scratch) / "public.gpg"
    subprocess.run(["gpg", "--batch", "--homedir", scratch, "--dearmor", "--output",
                    key, ROOT / "keys/t3.asc"], check=True)
    return key


def check(expected, full=False):
    require(expected, "Refusing an empty distribution")
    for kind in ("db", "files"):
        check_index(get("t3." + kind), kind, expected)
    if full:
        with tempfile.TemporaryDirectory() as scratch:
            key = keyring(scratch)
            for name, item in expected.items():
                verify_payload(key, filename(name, item["version"]), item)


def healthy(expected, full=False, attempts=2):
    for attempt in range(attempts):
        try:
            check(expected, full)
            return True
        except ERRORS as exc:
            print(f"Pages verification {attempt + 1}/{attempts}: {type(exc).__name__}: {exc}")
            if attempt + 1 < attempts:
                time.sleep(min(5 * 2**attempt, 60))
    return False

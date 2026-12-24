"""Data shared by the GitHub client and the offline Arch container."""
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
WORK = Path("work")
PIN = "EB2A222EDC43DDBF276A0DAF99BBEA16A5241423"
SUFFIX = "-x86_64.pkg.tar.zst"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate field {key}")
        result[key] = value
    return result


def registry(path=ROOT / "config/applications.json"):
    data = json.loads(path.read_text(), object_pairs_hook=unique)
    require(isinstance(data, list), "Expected application array")
    result = {}
    ids = set()
    for app in data:
        if "bootstrap_sha256" in app:
            require(re.fullmatch("[a-f0-9]{64}", app["bootstrap_sha256"]), "Invalid bootstrap")
        require(set(app) - {"bootstrap_sha256"} == {"package", "repository", "architecture", "channel",
                             "format", "enabled", "repository_id"}, "Unexpected fields")
        name = app["package"]
        require(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", name) and name not in result,
                "Invalid or duplicate package")
        require(re.fullmatch(r"T3-project/[A-Za-z0-9_][A-Za-z0-9_.-]*", app["repository"])
                and type(app["repository_id"]) is int and app["repository_id"] > 0
                and app["repository_id"] not in ids, "Invalid repository")
        require((app["channel"], app["architecture"], app["format"]) ==
                ("rolling", "x86_64", "pkg.tar.zst") and type(app["enabled"]) is bool,
                "Unsupported application")
        result[name] = app
        ids.add(app["repository_id"])
    enabled = {k: v for k, v in result.items() if v["enabled"]}
    require(enabled, "Refusing empty distribution")
    return enabled


def version(value):
    require(re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}\+[1-9][0-9]{0,4}", value)
            and max(map(int, value.replace("+", ".").split("."))) <= 65535,
            "Invalid rolling version")
    return value.replace("+", ".") + "-1"


def filename(name, ver):
    base, _, build = ver.removesuffix("-1").rpartition(".")
    require(version(f"{base}+{build}") == ver, "Invalid package version")
    return f"{name}-{ver}{SUFFIX}"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

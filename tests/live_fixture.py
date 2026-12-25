"""Build the test fixture from the live repository. No access to signing keys."""
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github/scripts"))
import deployed
import sync
from registry import ROOT, filename, registry, require


def main():
    expected = sync.deployed_state(registry(), sync.history())
    item = expected["rs-notes"]
    file = filename("rs-notes", item["version"])
    dest = Path("fixture/site/arch/x86_64")
    dest.mkdir(parents=True)
    key = Path("fixture/site/keys/t3.asc")
    key.parent.mkdir()
    key.write_bytes(subprocess.check_output(["curl", "-fsS", "--max-time", "60",
                                             "https://t3-project.github.io/packages/keys/t3.asc"]))
    require(key.read_bytes() == (ROOT / "keys/t3.asc").read_bytes(), "Unexpected Pages key")
    for kind in ("db", "files"):
        data = deployed.get("t3." + kind)
        deployed.check_index(data, kind, expected)
        (dest / ("t3." + kind)).write_bytes(data)
    with tempfile.TemporaryDirectory() as scratch:
        deployed.verify_payload(deployed.keyring(scratch), file, item, destination=dest)
    (Path("fixture") / file).hardlink_to(dest / file)


if __name__ == "__main__":
    main()

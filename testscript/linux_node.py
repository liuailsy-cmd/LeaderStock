"""Install the project's Node and pnpm under .runtime on Linux x86_64."""
import base64
import hashlib
import json
import os
import platform
from pathlib import Path
import subprocess
import tarfile

RUNTIME = Path(__file__).resolve().parents[1] / ".runtime"


def fetch(url, target):
    subprocess.run(["curl", "-fsSL", "--retry", "3", "--retry-all-errors",
                    "--connect-timeout", "12", "--max-time", "180", url, "-o", target], check=True)


def package(name, version, dest):
    metadata = RUNTIME / (name + ".json")
    fetch(f"https://registry.npmjs.org/{name}/{version}", metadata)
    dist = json.loads(metadata.read_text())["dist"]
    archive = RUNTIME / (name + ".tgz")
    registry = os.getenv("NPM_CONFIG_REGISTRY", "https://registry.npmjs.org").rstrip("/")
    fetch(f"{registry}/{name}/-/{name}-{version}.tgz", archive)
    with archive.open("rb") as stream:
        digest = base64.b64encode(hashlib.file_digest(stream, "sha512").digest()).decode()
    if dist["integrity"] != "sha512-" + digest:
        raise ValueError(f"Invalid checksum for {name}")
    with tarfile.open(archive) as bundle:
        bundle.extractall(RUNTIME / dest, filter="data")


if __name__ == "__main__":
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise SystemExit("Requires Linux x86_64")
    RUNTIME.mkdir(mode=0o700, exist_ok=True)
    package("node-linux-x64", "26.14.0", "node")
    package("pnpm", "11.25.0", "pnpm")
    bin_dir = RUNTIME / "bin"
    bin_dir.mkdir(exist_ok=True)
    for name, target in (("node", "../node/package/bin/node"), ("pnpm", "../pnpm/package/bin/pnpm.mjs")):
        link = bin_dir / name
        if not link.is_symlink():
            link.symlink_to(target)
        link.chmod(0o755)

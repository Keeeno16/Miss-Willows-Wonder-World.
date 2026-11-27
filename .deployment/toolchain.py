"""Install or verify the exact Linux Godot toolchain used for mobile candidates."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile

CONFIG = Path(__file__).with_name("toolchain.json")


def load_config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def digest(path: Path, algorithm: str = "sha256") -> str:
    h = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def verify(directory: Path) -> Path:
    config = load_config()
    expected = {config["engine"]["file"]: config["engine"]["file_sha256"],
                **config["templates"]["files"]}
    for relative, checksum in expected.items():
        path = directory / relative
        if path.is_symlink() or not path.is_file() or digest(path) != checksum:
            raise ValueError("Toolchain file missing or checksum mismatch: " + relative)
    engine = directory / config["engine"]["file"]
    version = subprocess.check_output([str(engine), "--headless", "--version"], text=True).strip()
    if version != config["engine_version_output"]:
        raise ValueError("Godot executable is not the pinned build: " + version)
    return engine


def download(url: str, destination: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "WillowReleaseBuilder/1"})
    with urllib.request.urlopen(request, timeout=90) as response, destination.open("wb") as stream:
        shutil.copyfileobj(response, stream, 1024 * 1024)


def install(destination: Path) -> Path:
    if destination.exists():
        return verify(destination)
    if destination.is_symlink():
        raise ValueError("Toolchain destination must not be a symlink")
    destination.parent.mkdir(parents=True, exist_ok=True)
    config = load_config()
    with tempfile.TemporaryDirectory(prefix=".willow-toolchain-", dir=destination.parent) as tmp:
        work = Path(tmp)
        staged = work / "toolchain"
        staged.mkdir()
        for name in ("engine", "templates"):
            entry = config[name]
            archive = work / (name + ".zip")
            download(entry["url"], archive)
            for algorithm in ("sha256", "sha512"):
                if digest(archive, algorithm) != entry["archive_" + algorithm]:
                    raise ValueError(name + " download did not match the pinned official archive")
            wanted = [entry["file"]] if name == "engine" else list(entry["files"])
            with zipfile.ZipFile(archive) as package:
                for relative in wanted:
                    target = staged / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with package.open(relative) as source, target.open("wb") as sink:
                        shutil.copyfileobj(source, sink)
        engine = staged / config["engine"]["file"]
        engine.chmod(0o755)
        verify(staged)
        os.rename(staged, destination)
    return destination / config["engine"]["file"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("install", "verify"))
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    directory = args.directory.absolute()
    engine = install(directory) if args.command == "install" else verify(directory)
    print(engine)


if __name__ == "__main__":
    main()

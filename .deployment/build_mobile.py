"""Build and test a mobile candidate from one clean Git commit; never publish it."""
from __future__ import annotations

import argparse
import configparser
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

from toolchain import load_config, verify
from release import VERSION_RE

ROOT = Path(__file__).resolve().parents[1]
TESTS = (
    ("regression.gd", []),
    ("mobile_regression.gd", ["--", "--mobile-preview"]),
    ("foundation_regression.gd", ["--", "--mobile-preview"]),
    ("content_regression.gd", ["--", "--mobile-preview"]),
)


def git(*args: str) -> str:
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


def source_identity(expected: str | None = None) -> str:
    commit = git("rev-parse", "HEAD")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Expected a full Git commit SHA")
    if expected is not None and expected != commit:
        raise ValueError("Requested source commit does not match this checkout")
    if git("status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Commit the proposed changes before making a release candidate; the checkout is dirty")
    return commit


def read_version(game: Path) -> str:
    match = re.search(r'^config/version="([^"]+)"$', (game / "project.godot").read_text(), re.MULTILINE)
    if not match or not VERSION_RE.fullmatch(match.group(1)):
        raise ValueError("game/project.godot must define a valid semantic config/version")
    return match.group(1)


def export_settings(game: Path, templates: Path) -> None:
    path = game / "export_presets.cfg"
    config = configparser.ConfigParser(interpolation=None)
    config.optionxform = str
    config.read(path)
    if config["preset.0"]["platform"] != '"Web"':
        raise ValueError("Preset 0 must be the Web export")
    options = config["preset.0.options"]
    for key in ("variant/thread_support", "variant/extensions_support", "progressive_web_app/enabled"):
        if options.get(key) != "false":
            raise ValueError("Mobile profile requires " + key + "=false")
    if config["preset.0"]["name"] != '"Web Mobile Playtest"':
        raise ValueError("Expected the stable Web Mobile Playtest preset name")
    options["custom_template/release"] = json.dumps(str(templates / "web_nothreads_release.zip"))
    options["custom_template/debug"] = json.dumps(str(templates / "web_nothreads_debug.zip"))
    with path.open("w", encoding="utf-8") as stream:
        config.write(stream, space_around_delimiters=False)


def run_godot(engine: Path, game: Path, args: list[str], env: dict, log: Path) -> None:
    command = [str(engine), "--headless", "--audio-driver", "Dummy", "--path", str(game), *args]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, env=env, timeout=240)
    log.write_text(result.stdout, encoding="utf-8")
    # Godot can return 0 even after an import/script parsing error.
    errors = re.search(r"(?:^|\n)(?:SCRIPT ERROR|ERROR|Parse Error):", result.stdout)
    incomplete_test = "--script" in args and not re.search(r"RESULT: [1-9][0-9]* passed; 0 failed", result.stdout)
    if result.returncode or errors or incomplete_test:
        print(result.stdout[-12000:], file=sys.stderr)
        raise ValueError("Godot check failed: " + log.name)
    print("Passed: " + log.name, flush=True)


def snapshot_source(commit: str, destination: Path) -> Path:
    archive = subprocess.check_output(["git", "-C", str(ROOT), "archive", commit, "game"])
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as package:
        for member in package.getmembers():
            name = Path(member.name)
            if name.is_absolute() or ".." in name.parts or not (member.isfile() or member.isdir()):
                raise ValueError("The game source snapshot must contain only regular files and directories")
            target = destination / name
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with package.extractfile(member) as source, target.open("wb") as sink:
                    shutil.copyfileobj(source, sink)
    return destination / "game"


def check_output(output: Path) -> Path:
    if output.exists() or output.is_symlink():
        raise ValueError("Candidate output must be a new directory")
    resolved = output.resolve()
    for protected in (ROOT / "game", ROOT / "mobile", ROOT / ".git", ROOT / ".github", ROOT / ".deployment"):
        if resolved == protected or protected in resolved.parents:
            raise ValueError("Candidate output cannot be placed inside source or publishing directories")
    return resolved


def build(toolchain: Path, output: Path, expected_commit: str | None = None) -> dict:
    commit = source_identity(expected_commit)
    output = check_output(output)
    engine = verify(toolchain)
    config = load_config()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".willow-build-", dir=output.parent) as tmp:
        work = Path(tmp)
        game = snapshot_source(commit, work)
        version = read_version(game)
        export_settings(game, toolchain / "templates")
        shell = game / "web" / "shell.html"
        text = shell.read_text(encoding="utf-8")
        if "__WILLOW_VERSION__" not in text:
            raise ValueError("Web shell must derive its version from the build substitution")
        shell.write_text(text.replace("__WILLOW_VERSION__", version), encoding="utf-8")
        logs = work / "logs"
        logs.mkdir()
        env = os.environ.copy()
        env.update({"XDG_DATA_HOME": str(work / "user-data"),
                    "XDG_CONFIG_HOME": str(work / "user-config"),
                    "XDG_CACHE_HOME": str(work / "user-cache")})
        run_godot(engine, game, ["--editor", "--import"], env, logs / "import.log")
        for filename, extra in TESTS:
            if not (game / "tests" / filename).is_file():
                raise ValueError("Required regression suite missing: " + filename)
            run_godot(engine, game, ["--script", "res://tests/" + filename, *extra], env,
                      logs / (Path(filename).stem + ".log"))
        exported = work / "export"
        exported.mkdir()
        run_godot(engine, game, ["--export-release", "Web Mobile Playtest", str(exported / "index.html")],
                  env, logs / "export.log")
        # Boot the exported pack from an empty directory, so missing JSON,
        # renamed scenes or imports cannot be masked by the source checkout.
        pack_runtime = work / "pack-runtime"
        pack_runtime.mkdir()
        run_godot(engine, pack_runtime,
                  ["--main-pack", str(exported / "index.pck"), "--quit-after", "30"],
                  env, logs / "pack-startup.log")
        shutil.copyfile(game / "GODOT_THIRD_PARTY_NOTICES.txt", exported / "GODOT_THIRD_PARTY_NOTICES.txt")
        package = work / "candidate"
        subprocess.run([sys.executable, str(ROOT / ".deployment/release.py"), "pack",
                        "--export-dir", str(exported), "--version", version,
                        "--source-commit", commit, "--godot-version", config["godot_version"],
                        "--output-dir", str(package)], check=True)
        report = {"version": version, "source_commit": commit,
                  "source_game_tree": git("rev-parse", commit + ":game"),
                  "godot_version": config["engine_version_output"],
                  "toolchain_config_sha256": hashlib.sha256(
                      (ROOT / ".deployment/toolchain.json").read_bytes()).hexdigest(),
                  "automated_checks": ["Godot source import", *[Path(t[0]).stem for t in TESTS],
                                       "Web release export", "Exported pack startup", "Release archive validation"],
                  "browser_execution": "not_run", "physical_iphone_test": "pending",
                  "physical_ipad_test": "pending", "published": False}
        (package / "build-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        shutil.copytree(logs, package / "logs")
        # Make sure source provenance still refers to the same clean checkout.
        source_identity(commit)
        os.rename(package, output)
    print(json.dumps({"candidate": str(output), "version": version, "source_commit": commit}))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-commit")
    args = parser.parse_args()
    try:
        build(args.toolchain.resolve(), args.output_dir.absolute(), args.source_commit)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, "Candidate build refused: " + str(error) + "\n")


if __name__ == "__main__":
    main()

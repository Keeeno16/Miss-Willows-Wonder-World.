#!/usr/bin/env python3
"""Package, validate, and stage Willow browser releases. Never deploys or overwrites.

The manifest is the reviewed trust anchor. A checksum proves identity, not that a
game is ready for children or that Safari has been tested. All commands are local;
there is deliberately no publish, Git push, or Render API operation here.
"""
from __future__ import annotations

import argparse
import hashlib
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import sys
from urllib.parse import urlsplit
import zipfile


PROJECT = "willows-wonders"
SCHEMA = 1
MAX_ARCHIVE = 256 * 1024 * 1024
MAX_TOTAL = 512 * 1024 * 1024
MAX_MANIFEST = 1024 * 1024
MAX_ENTRIES = 32
LEGACY_SHA256 = "059c322df83cf7aa40579b2a9ab468c8e3b0d9edeae78c4bacbb6d996c14f4b8"
LEGACY_UPLOAD_COMMIT = "95344936074c519e6c979da5bf1ec61b6fae4efc"
LEGACY_HOSTING_SHA256 = {
    "index.html": "e2b500a70e059756419747c9f4117f6a18601aac69e32add2453c49553340a1f",
    "mobile/build.json": "d48f3d3e03125f7c0a97694c9469fe061f19f933bc01736a2fe5a1e410e79686",
    "robots.txt": "331ea9090db0c9f6f597bd9840fd5b171830f6e0b3ba1cb24dfa91f0c95aedc1",
}
REQUIRED = frozenset({
    "index.html", "index.js", "index.wasm", "index.pck",
    "GODOT_THIRD_PARTY_NOTICES.txt",
    "index.audio.worklet.js", "index.audio.position.worklet.js",
})
# Explicit Godot 4.6 browser output profile: Compatibility, single-thread, no PWA.
# A new output type must be reviewed here, not silently copied from the source tree.
OPTIONAL = frozenset({
    "index.png", "index.icon.png", "index.apple-touch-icon.png",
})
LEGACY_METADATA = frozenset({"HOSTING_README.txt", "VALIDATION.txt"})
HOSTING_PATHS = frozenset({"index.html", "robots.txt", "mobile/build.json"})
VERSION_RE = re.compile(
    r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
    r"(?:-(?:[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?\Z"
)
SHA_RE = re.compile(r"[0-9a-f]{64}\Z")
COMMIT_RE = re.compile(r"[0-9a-f]{40}\Z")
GODOT_RE = re.compile(r"4\.[0-9]+\.[0-9]+\Z")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def describe(data: bytes) -> dict:
    return {"bytes": len(data), "sha256": digest(data)}


def canonical_json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field: " + key)
        result[key] = value
    return result


def _json(data: bytes) -> dict:
    try:
        result = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Invalid UTF-8 JSON") from error
    if not isinstance(result, dict):
        raise ValueError("Expected a JSON object")
    return result


def _read_file(path: Path, maximum: int) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular file, not a symlink: " + str(path))
    if path.stat().st_size > maximum:
        raise ValueError("File exceeds size limit: " + str(path))
    with path.open("rb") as handle:
        data = handle.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError("File exceeds size limit: " + str(path))
    return data


def _flat_name(name: object) -> bool:
    if not isinstance(name, str) or not name or "\\" in name or "\x00" in name:
        return False
    path = PurePosixPath(name)
    return not path.is_absolute() and len(path.parts) == 1 and path.name == name and name not in {".", ".."}


def _file_descriptor(value: object) -> None:
    if not isinstance(value, dict) or set(value) != {"bytes", "sha256"}:
        raise ValueError("Each file needs exactly bytes and sha256")
    if type(value["bytes"]) is not int or not 0 < value["bytes"] <= MAX_TOTAL:
        raise ValueError("Invalid file size")
    if not isinstance(value["sha256"], str) or not SHA_RE.fullmatch(value["sha256"]):
        raise ValueError("Invalid SHA256")


def validate_manifest(manifest: dict) -> None:
    required_fields = {
        "schema", "project", "kind", "version", "godot_version", "source_commit",
        "provenance", "archive", "files", "published_files",
    }
    if not required_fields.issubset(manifest) or set(manifest) - required_fields - {"hosting_files"}:
        raise ValueError("Unexpected or missing release manifest fields")
    if type(manifest["schema"]) is not int or manifest["schema"] != SCHEMA:
        raise ValueError("Unsupported release manifest schema")
    if manifest["project"] != PROJECT or manifest["kind"] != "godot-web":
        raise ValueError("Manifest does not identify a Willow Godot web release")
    version = manifest["version"]
    if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
        raise ValueError("Invalid release version")
    if not isinstance(manifest["godot_version"], str) or not GODOT_RE.fullmatch(manifest["godot_version"]):
        raise ValueError("Expected an exact Godot 4.x.y version")
    provenance = manifest["provenance"]
    if not isinstance(provenance, dict):
        raise ValueError("Missing release provenance")
    legacy = "hosting_files" in manifest
    if legacy:
        if (version != "0.4.3" or manifest["source_commit"] is not None
                or provenance.get("source_status") != "unavailable"
                or provenance.get("upload_commit") != LEGACY_UPLOAD_COMMIT):
            raise ValueError("Legacy provenance must distinguish unknown source from the upload commit")
    elif (not isinstance(manifest["source_commit"], str)
            or not COMMIT_RE.fullmatch(manifest["source_commit"])
            or provenance != {"source_status": "recorded"}):
        raise ValueError("New releases require an exact source commit and recorded provenance")
    elif version == "0.4.3":
        raise ValueError("Version 0.4.3 is reserved for the preserved baseline")
    archive = manifest["archive"]
    if not isinstance(archive, dict) or set(archive) != {"filename", "bytes", "sha256"}:
        raise ValueError("Invalid archive descriptor")
    if archive["filename"] != "WillowsWonders_v" + version + "_Web_Playtest.zip":
        raise ValueError("Archive filename does not match the release version")
    _file_descriptor({key: archive[key] for key in ("bytes", "sha256")})
    if archive["bytes"] > MAX_ARCHIVE:
        raise ValueError("Archive exceeds size limit")
    if legacy and archive["sha256"] != LEGACY_SHA256:
        raise ValueError("The protected 0.4.3 archive checksum must not change")
    files = manifest["files"]
    if not isinstance(files, dict) or not 1 <= len(files) <= MAX_ENTRIES:
        raise ValueError("Invalid release file inventory")
    allowed = REQUIRED | OPTIONAL | (LEGACY_METADATA if legacy else frozenset())
    for name, details in files.items():
        if not _flat_name(name) or name not in allowed:
            raise ValueError("Unexpected file in manifest: " + str(name))
        _file_descriptor(details)
    if not REQUIRED.issubset(files):
        raise ValueError("Incomplete Godot browser export")
    if sum(details["bytes"] for details in files.values()) > MAX_TOTAL:
        raise ValueError("Uncompressed release exceeds size limit")
    published = manifest["published_files"]
    if (not isinstance(published, list) or any(not isinstance(name, str) for name in published)
            or len(set(published)) != len(published)
            or set(published) != set(files) - LEGACY_METADATA):
        raise ValueError("Published inventory must match exactly the playable export files")
    if legacy:
        hosting = manifest["hosting_files"]
        if not isinstance(hosting, dict) or set(hosting) != HOSTING_PATHS:
            raise ValueError("Legacy rollback needs all original hosting files")
        for path, details in hosting.items():
            if not isinstance(details, dict) or set(details) != {"text", "bytes", "sha256"} or not isinstance(details["text"], str):
                raise ValueError("Invalid legacy hosting file: " + path)
            data = details["text"].encode("utf-8")
            if len(data) > MAX_MANIFEST or describe(data) != {key: details[key] for key in ("bytes", "sha256")}:
                raise ValueError("Legacy hosting file checksum mismatch: " + path)
            if digest(data) != LEGACY_HOSTING_SHA256[path]:
                raise ValueError("The protected 0.4.3 hosting bytes must not change: " + path)
        original_build = _json(hosting["mobile/build.json"]["text"].encode("utf-8"))
        if (original_build.get("version") != "0.4.3"
                or original_build.get("release_archive_sha256") != LEGACY_SHA256
                or original_build.get("source_commit") != LEGACY_UPLOAD_COMMIT
                or original_build.get("files") != {name: files[name] for name in published}):
            raise ValueError("Original baseline build manifest is inconsistent")


class _LauncherAssets(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.paths: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "base":
            raise ValueError("Launcher must not relocate its relative assets with a base element")
        if tag in {"script", "img", "source", "audio", "video"} and values.get("src"):
            self.paths.append(values["src"] or "")
        if tag == "link" and values.get("href"):
            self.paths.append(values["href"] or "")


def validate_payload(data: dict[str, bytes]) -> None:
    if not REQUIRED.issubset(data):
        raise ValueError("Incomplete Godot browser export")
    if not data["index.wasm"].startswith(b"\x00asm\x01\x00\x00\x00"):
        raise ValueError("Invalid WebAssembly module header")
    if not data["index.pck"].startswith(b"GDPC"):
        raise ValueError("Invalid Godot pack header")
    try:
        html = data["index.html"].decode("utf-8")
        for name, content in data.items():
            if name.endswith(".js"):
                content.decode("utf-8")
        data["GODOT_THIRD_PARTY_NOTICES.txt"].decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError("Launcher, JavaScript and notices must be UTF-8") from error
    parser = _LauncherAssets()
    parser.feed(html)
    dependencies: set[str] = set()
    for value in parser.paths:
        if value.startswith("data:"):
            continue
        parts = urlsplit(value)
        if parts.scheme or parts.netloc or parts.path.startswith("/") or "\\" in parts.path:
            raise ValueError("Launcher assets must be self-contained relative files: " + value)
        name = parts.path.removeprefix("./")
        if not _flat_name(name) or name not in data or name in LEGACY_METADATA:
            raise ValueError("Missing or unsafe launcher dependency: " + value)
        dependencies.add(name)
    if "index.js" not in dependencies or not re.search(r'"executable"\s*:\s*"index"', html):
        raise ValueError("Launcher must load index.js and use executable index")
    sizes_match = re.search(r'"fileSizes"\s*:\s*(\{[^}]*\})', html)
    if not sizes_match:
        raise ValueError("Launcher is missing the Godot fileSizes table")
    sizes = _json(sizes_match.group(1).encode("utf-8"))
    if not {"index.wasm", "index.pck"}.issubset(sizes):
        raise ValueError("Launcher is missing the WASM or PCK size")
    for name, size in sizes.items():
        if name not in data or name in LEGACY_METADATA or type(size) is not int or size != len(data[name]):
            raise ValueError("Launcher dependency size mismatch: " + name)
    for name in data:
        if name.endswith(".png") and not data[name].startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Invalid PNG header: " + name)


def _read_archive(raw: bytes, manifest: dict) -> dict[str, bytes]:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive.infolist()
            if not 1 <= len(entries) <= MAX_ENTRIES:
                raise ValueError("Invalid archive entry count")
            seen: set[str] = set()
            total = 0
            for entry in entries:
                name = entry.filename
                if entry.orig_filename != name or not _flat_name(name) or name not in manifest["files"] or name in seen or entry.is_dir():
                    raise ValueError("Unexpected, duplicate, or unsafe archive entry: " + name)
                mode = entry.external_attr >> 16
                file_type = stat.S_IFMT(mode)
                if file_type not in (0, stat.S_IFREG) or entry.flag_bits & 1:
                    raise ValueError("Non-regular or encrypted archive entries are not allowed")
                if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise ValueError("Unsupported ZIP compression")
                if entry.file_size != manifest["files"][name]["bytes"] or entry.file_size <= 0:
                    raise ValueError("Archive entry size mismatch: " + name)
                total += entry.file_size
                if total > MAX_TOTAL:
                    raise ValueError("Archive exceeds uncompressed size limit")
                seen.add(name)
            if seen != set(manifest["files"]):
                raise ValueError("Archive does not match the complete manifest inventory")
            data = {}
            for entry in entries:
                content = archive.read(entry)
                if describe(content) != manifest["files"][entry.filename]:
                    raise ValueError("Payload checksum mismatch: " + entry.filename)
                data[entry.filename] = content
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as error:
        raise ValueError("Invalid release ZIP: " + str(error)) from error
    validate_payload(data)
    return data


def validate(manifest_path: Path, archive_path: Path) -> tuple[dict, dict[str, bytes]]:
    manifest = _json(_read_file(manifest_path, MAX_MANIFEST))
    validate_manifest(manifest)
    raw = _read_file(archive_path, MAX_ARCHIVE)
    if describe(raw) != {key: manifest["archive"][key] for key in ("bytes", "sha256")}:
        raise ValueError("Archive checksum or size mismatch")
    return manifest, _read_archive(raw, manifest)


def _check_new_destination(destination: Path) -> None:
    if os.path.lexists(destination):
        raise ValueError("Destination must not already exist: " + str(destination))
    repository = Path(__file__).resolve().parent.parent
    resolved = destination.resolve()
    for protected in (repository / "mobile", repository / ".git"):
        if resolved == protected or protected in resolved.parents:
            raise ValueError("Cannot write inside the preserved live export or Git internals")


def _write_new_tree(destination: Path, files: dict[str, bytes]) -> None:
    _check_new_destination(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    # mkdir is an exclusive claim: never replace a directory or symlink created
    # after the check above. If writing fails, remove only the directory we made.
    destination.mkdir()
    try:
        for name, content in sorted(files.items()):
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as handle:
                handle.write(content)
    except BaseException:
        shutil.rmtree(destination)
        raise


def pack(export_dir: Path, version: str, source_commit: str, godot_version: str, output_dir: Path) -> dict:
    _check_new_destination(output_dir)
    if not VERSION_RE.fullmatch(version) or not COMMIT_RE.fullmatch(source_commit) or not GODOT_RE.fullmatch(godot_version):
        raise ValueError("Provide a valid version, exact source commit, and Godot 4.x.y version")
    if export_dir.is_symlink() or not export_dir.is_dir():
        raise ValueError("Export directory must be a real directory")
    if output_dir.resolve() == export_dir.resolve() or export_dir.resolve() in output_dir.resolve().parents:
        raise ValueError("Package output must be outside the export directory")
    data: dict[str, bytes] = {}
    total = 0
    for path in sorted(export_dir.iterdir()):
        if path.name not in REQUIRED | OPTIONAL:
            raise ValueError("Unexpected export entry: " + path.name)
        content = _read_file(path, MAX_TOTAL - total)
        if not content:
            raise ValueError("Empty export file: " + path.name)
        total += len(content)
        data[path.name] = content
    validate_payload(data)
    buffer = io.BytesIO()
    # Fixed ordering, timestamp, permissions and compression level. This is
    # deterministic for identical inputs with the same Python/zlib toolchain.
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, content in sorted(data.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, content, compresslevel=9)
    raw = buffer.getvalue()
    archive_name = "WillowsWonders_v" + version + "_Web_Playtest.zip"
    manifest = {
        "schema": SCHEMA,
        "project": PROJECT,
        "kind": "godot-web",
        "version": version,
        "godot_version": godot_version,
        "source_commit": source_commit,
        "provenance": {"source_status": "recorded"},
        "archive": {"filename": archive_name, **describe(raw)},
        "files": {name: describe(content) for name, content in sorted(data.items())},
        "published_files": sorted(data),
    }
    validate_manifest(manifest)
    _read_archive(raw, manifest)
    _write_new_tree(output_dir, {archive_name: raw, "release.json": canonical_json(manifest)})
    return manifest


def stage(manifest_path: Path, archive_path: Path, destination: Path) -> dict:
    _check_new_destination(destination)
    manifest, data = validate(manifest_path, archive_path)
    files = {"mobile/" + name: data[name] for name in manifest["published_files"]}
    if "hosting_files" in manifest:
        files.update({name: value["text"].encode("utf-8") for name, value in manifest["hosting_files"].items()})
    else:
        version = manifest["version"]
        files["index.html"] = ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1,viewport-fit=cover\">\n"
            "<meta name=\"robots\" content=\"noindex,nofollow\"><meta http-equiv=\"refresh\" content=\"0;url=./mobile/\">\n"
            "<title>Willow's Wonders - Mobile Playtest " + version + "</title></head>\n"
            "<body><h1>Willow's Wonders</h1><p><a href=\"./mobile/\">Open the mobile playtest</a></p>\n"
            "<p>Version " + version + ".</p></body></html>\n").encode("utf-8")
        files["robots.txt"] = b"User-agent: *\nDisallow: /\n"
        files["mobile/build.json"] = canonical_json({
            "schema": SCHEMA, "project": PROJECT, "version": version,
            "godot_version": manifest["godot_version"],
            "source_commit": manifest["source_commit"],
            "release_archive_sha256": manifest["archive"]["sha256"],
            "files": {name: manifest["files"][name] for name in manifest["published_files"]},
            "hosting_files": {name: describe(files[name]) for name in ("index.html", "robots.txt")},
            "physical_iphone_ipad_test": "pending",
        })
    _write_new_tree(destination, files)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    package = commands.add_parser("pack", help="Create a release ZIP and manifest in a new directory")
    package.add_argument("--export-dir", type=Path, required=True)
    package.add_argument("--version", required=True)
    package.add_argument("--source-commit", required=True)
    package.add_argument("--godot-version", required=True)
    package.add_argument("--output-dir", type=Path, required=True)
    for command in ("validate", "stage"):
        sub = commands.add_parser(command, help="Validate the complete release" if command == "validate" else "Stage validated files into a new static-site directory")
        sub.add_argument("--manifest", type=Path, required=True)
        sub.add_argument("--archive", type=Path, required=True)
        if command == "stage":
            sub.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "pack":
            manifest = pack(args.export_dir, args.version, args.source_commit, args.godot_version, args.output_dir)
        elif args.command == "validate":
            manifest, _ = validate(args.manifest, args.archive)
        else:
            manifest = stage(args.manifest, args.archive, args.destination)
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        print("Release refused: " + str(error), file=sys.stderr)
        return 1
    print(json.dumps({"result": "ok", "command": args.command, "version": manifest["version"],
        "archive_sha256": manifest["archive"]["sha256"], "published_files": len(manifest["published_files"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

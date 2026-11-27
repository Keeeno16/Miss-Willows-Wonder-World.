"""Release boundary tests, including exact recovery of the real 0.4.3 export."""
from __future__ import annotations

import copy
import importlib.util
import io
import json
from pathlib import Path
import stat
import struct
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("willow_release", ROOT / ".deployment/release.py")
assert SPEC and SPEC.loader
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)
COMMIT = "1" * 40


def fixture_export() -> dict[str, bytes]:
    """Small structural fixture; these bytes are not claimed to be a playable game."""
    files = {
        "index.js": b"var Engine = {};\n",
        "index.audio.worklet.js": b"// Structural fixture for the audio worklet.\n",
        "index.audio.position.worklet.js": b"// Structural fixture for the position worklet.\n",
        "index.wasm": b"\x00asm\x01\x00\x00\x00fixture",
        "index.pck": b"GDPCfixture",
        "GODOT_THIRD_PARTY_NOTICES.txt": b"Fixture notices only.\n",
    }
    config = {"executable": "index", "fileSizes": {name: len(files[name]) for name in ("index.wasm", "index.pck")}}
    files["index.html"] = ("<!doctype html><html><script src=\"index.js\"></script><script>const cfg=" + json.dumps(config) + ";</script></html>").encode()
    return files


def zip_bytes(files: dict[str, bytes], *, extra: list[tuple[zipfile.ZipInfo | str, bytes]] | None = None, mode: tuple[str, int] | None = None, compression: int = zipfile.ZIP_DEFLATED) -> bytes:
    output = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(output, "w", compression=compression) as archive:
            for name, data in files.items():
                info = zipfile.ZipInfo(name)
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | 0o644) << 16
                if mode and mode[0] == name:
                    info.external_attr = mode[1] << 16
                info.compress_type = compression
                archive.writestr(info, data)
            for info, data in extra or []:
                archive.writestr(info, data)
    return output.getvalue()


class ReleaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.export = self.root / "export"
        self.export.mkdir()
        self.data = fixture_export()
        for name, data in self.data.items():
            (self.export / name).write_bytes(data)
        self.output = self.root / "candidate"
        self.manifest = release.pack(self.export, "0.5.0", COMMIT, "4.6.3", self.output)
        self.manifest_path = self.output / "release.json"
        self.archive_path = self.output / self.manifest["archive"]["filename"]

    def write_manifest(self) -> None:
        self.manifest_path.write_bytes(release.canonical_json(self.manifest))

    def change_archive(self, raw: bytes, *, inventory: dict[str, bytes] | None = None) -> None:
        self.archive_path.write_bytes(raw)
        self.manifest["archive"].update(release.describe(raw))
        if inventory is not None:
            self.manifest["files"] = {name: release.describe(data) for name, data in inventory.items()}
            self.manifest["published_files"] = sorted(inventory)
        self.write_manifest()

    def assert_refused_without_writes(self) -> None:
        destination = self.root / "stage"
        with self.assertRaises(ValueError):
            release.stage(self.manifest_path, self.archive_path, destination)
        self.assertFalse(destination.exists())

    def test_candidate_records_source_and_stages_only_declared_files(self):
        manifest, data = release.validate(self.manifest_path, self.archive_path)
        self.assertEqual(manifest["source_commit"], COMMIT)
        self.assertEqual(manifest["provenance"], {"source_status": "recorded"})
        self.assertEqual(data, self.data)
        destination = self.root / "site"
        release.stage(self.manifest_path, self.archive_path, destination)
        actual = {path.relative_to(destination).as_posix() for path in destination.rglob("*") if path.is_file()}
        self.assertEqual(actual, {"mobile/" + name for name in self.data} | {"index.html", "robots.txt", "mobile/build.json"})
        build = json.loads((destination / "mobile/build.json").read_text())
        self.assertEqual(build["source_commit"], COMMIT)
        self.assertEqual(build["release_archive_sha256"], manifest["archive"]["sha256"])
        self.assertEqual(build["physical_iphone_ipad_test"], "pending")
        for name, content in self.data.items():
            self.assertEqual((destination / "mobile" / name).read_bytes(), content)

    def test_pack_deterministic_despite_file_mtime(self):
        import os
        for path in self.export.iterdir():
            os.utime(path, (1760000000, 1760000000))
        other = self.root / "candidate2"
        second = release.pack(self.export, "0.5.0", COMMIT, "4.6.3", other)
        self.assertEqual(second, self.manifest)
        self.assertEqual((other / "release.json").read_bytes(), self.manifest_path.read_bytes())
        self.assertEqual((other / second["archive"]["filename"]).read_bytes(), self.archive_path.read_bytes())

    def test_archive_digest_mismatch_writes_nothing(self):
        self.archive_path.write_bytes(self.archive_path.read_bytes() + b"corruption")
        self.assert_refused_without_writes()

    def test_payload_digest_mismatch_even_with_valid_archive_digest(self):
        changed = dict(self.data)
        changed["index.js"] = b"var Engine = [];\n"
        self.assertEqual(len(changed["index.js"]), len(self.data["index.js"]))
        self.change_archive(zip_bytes(changed))
        self.assert_refused_without_writes()

    def test_missing_archive_entry(self):
        changed = {name: data for name, data in self.data.items() if name != "index.pck"}
        self.change_archive(zip_bytes(changed))
        self.assert_refused_without_writes()

    def test_dynamic_audio_worklets_are_required_even_without_html_references(self):
        for name in ("index.audio.worklet.js", "index.audio.position.worklet.js"):
            with self.subTest(name=name):
                data = (self.export / name).read_bytes()
                (self.export / name).unlink()
                with self.assertRaises(ValueError):
                    release.pack(self.export, "0.5.0", COMMIT, "4.6.3", self.root / "missing-audio")
                self.assertFalse((self.root / "missing-audio").exists())
                (self.export / name).write_bytes(data)

    def test_duplicate_entry(self):
        self.change_archive(zip_bytes(self.data, extra=[("index.js", self.data["index.js"])]))
        self.assert_refused_without_writes()

    def test_archive_paths_and_unexpected_files(self):
        for name in ("../index.html", "/index.html", "C:\\index.html", "nested/index.html", "./index.js", "private_recording.wav", "folder/"):
            with self.subTest(name=name):
                self.change_archive(zip_bytes(self.data, extra=[(name, b"bad")]))
                self.assert_refused_without_writes()

    def test_archive_symlink_fifo_and_socket_rejected(self):
        for kind in (stat.S_IFLNK, stat.S_IFIFO, stat.S_IFSOCK):
            with self.subTest(kind=kind):
                self.change_archive(zip_bytes(self.data, mode=("index.js", kind | 0o644)))
                self.assert_refused_without_writes()

    def test_encrypted_flag_rejected(self):
        raw = bytearray(zip_bytes(self.data))
        cursor = raw.index(b"PK\x01\x02")
        flags = struct.unpack_from("<H", raw, cursor + 8)[0]
        struct.pack_into("<H", raw, cursor + 8, flags | 1)
        self.change_archive(bytes(raw))
        self.assert_refused_without_writes()

    def test_bzip2_outside_supported_export_profile(self):
        self.change_archive(zip_bytes(self.data, compression=zipfile.ZIP_BZIP2))
        self.assert_refused_without_writes()

    def test_invalid_zip(self):
        self.change_archive(b"not a zip")
        self.assert_refused_without_writes()

    def test_invalid_wasm_and_pack_headers(self):
        for name in ("index.wasm", "index.pck"):
            with self.subTest(name=name):
                changed = dict(self.data)
                changed[name] = b"X" * len(changed[name])
                self.change_archive(zip_bytes(changed), inventory=changed)
                self.assert_refused_without_writes()

    def test_launcher_missing_and_external_dependencies(self):
        for extra in ('<script src="missing.js"></script>', '<script src="https://example.com/x.js"></script>', '<base href="https://example.com/">', '<link rel="icon" href="index.icon.png">'):
            with self.subTest(extra=extra):
                changed = dict(self.data)
                changed["index.html"] += extra.encode()
                self.change_archive(zip_bytes(changed), inventory=changed)
                self.assert_refused_without_writes()

    def test_launcher_sizes_must_match_actual_payload(self):
        changed = dict(self.data)
        changed["index.html"] = changed["index.html"].replace(b'"index.pck": 11', b'"index.pck": 12')
        self.assertNotEqual(changed["index.html"], self.data["index.html"])
        self.change_archive(zip_bytes(changed), inventory=changed)
        self.assert_refused_without_writes()

    def test_unapproved_pwa_and_source_files_rejected_during_pack(self):
        for name in ("index.service.worker.js", "index.manifest.json", "project.godot", "lesson_bank.gd"):
            with self.subTest(name=name):
                path = self.export / name
                path.write_bytes(b"source or unsupported output")
                with self.assertRaises(ValueError):
                    release.pack(self.export, "0.5.0", COMMIT, "4.6.3", self.root / "rejected")
                path.unlink()
                self.assertFalse((self.root / "rejected").exists())

    def test_symlink_export_file_and_directory_rejected(self):
        source = self.export / "index.js"
        source.unlink()
        source.symlink_to(self.archive_path)
        with self.assertRaises(ValueError):
            release.pack(self.export, "0.5.0", COMMIT, "4.6.3", self.root / "rejected")
        linked = self.root / "linked-export"
        linked.symlink_to(self.export, target_is_directory=True)
        with self.assertRaises(ValueError):
            release.pack(linked, "0.5.0", COMMIT, "4.6.3", self.root / "rejected")

    def test_existing_destination_is_untouched(self):
        destination = self.root / "stage"
        destination.mkdir()
        (destination / "keep.txt").write_bytes(b"keep me")
        with self.assertRaises(ValueError):
            release.stage(self.manifest_path, self.archive_path, destination)
        self.assertEqual(list(destination.iterdir()), [destination / "keep.txt"])
        self.assertEqual((destination / "keep.txt").read_bytes(), b"keep me")

    def test_broken_symlink_destination_is_untouched(self):
        destination = self.root / "stage"
        destination.symlink_to(self.root / "missing")
        with self.assertRaises(ValueError):
            release.stage(self.manifest_path, self.archive_path, destination)
        self.assertTrue(destination.is_symlink())
        self.assertFalse((self.root / "missing").exists())

    def test_existing_package_output_is_untouched(self):
        original = self.archive_path.read_bytes()
        with self.assertRaises(ValueError):
            release.pack(self.export, "0.5.0", COMMIT, "4.6.3", self.output)
        self.assertEqual(self.archive_path.read_bytes(), original)

    def test_output_cannot_be_inside_preserved_mobile_tree(self):
        with self.assertRaises(ValueError):
            release.stage(self.manifest_path, self.archive_path, ROOT / "mobile" / "forbidden-test-output")
        self.assertFalse((ROOT / "mobile" / "forbidden-test-output").exists())

    def test_source_provenance_version_and_engine_required(self):
        for version, source, engine in (("../../x", COMMIT, "4.6.3"), ("0.5.0", "main", "4.6.3"), ("0.5.0", COMMIT, "latest"), ("0.4.3", COMMIT, "4.6.3")):
            with self.subTest(version=version, source=source, engine=engine):
                with self.assertRaises(ValueError):
                    release.pack(self.export, version, source, engine, self.root / "bad-provenance")
                self.assertFalse((self.root / "bad-provenance").exists())

    def test_manifest_cannot_omit_playable_files_or_publish_metadata(self):
        for change in (lambda m: m["published_files"].remove("index.pck"), lambda m: m["published_files"].append("VALIDATION.txt"), lambda m: m["published_files"].append("index.js")):
            original = copy.deepcopy(self.manifest)
            change(self.manifest)
            self.write_manifest()
            self.assert_refused_without_writes()
            self.manifest = original

    def test_duplicate_json_keys_rejected(self):
        text = self.manifest_path.read_text().replace('"schema": 1,', '"schema": 1, "schema": 1,')
        self.manifest_path.write_text(text)
        self.assert_refused_without_writes()

    def test_archive_and_uncompressed_size_limits(self):
        with patch.object(release, "MAX_ARCHIVE", 1):
            self.assert_refused_without_writes()
        self.manifest["files"]["index.wasm"]["bytes"] = release.MAX_TOTAL + 1
        self.write_manifest()
        self.assert_refused_without_writes()

    def test_symlink_manifest_and_archive_rejected(self):
        for source in (self.manifest_path, self.archive_path):
            with self.subTest(source=source.name):
                target = self.root / (source.name + ".original")
                source.rename(target)
                source.symlink_to(target)
                self.assert_refused_without_writes()
                source.unlink()
                target.rename(source)


class PreservedBaselineTests(unittest.TestCase):
    def test_real_baseline_stages_byte_identical_original_site(self):
        protected_paths = [ROOT / "index.html", ROOT / "robots.txt", ROOT / ".deployment/publish_mobile.py", ROOT / ".github/workflows/publish-mobile.yml", ROOT / "WillowsWonders_v0.4.3_Web_Playtest.zip"] + [p for p in (ROOT / "mobile").rglob("*") if p.is_file()]
        before = {p: release.describe(p.read_bytes()) for p in protected_paths}
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "rollback"
            manifest = release.stage(ROOT / "releases/0.4.3.json", ROOT / "WillowsWonders_v0.4.3_Web_Playtest.zip", destination)
            self.assertIsNone(manifest["source_commit"])
            self.assertEqual(manifest["provenance"]["upload_commit"], release.LEGACY_UPLOAD_COMMIT)
            expected = {"index.html", "robots.txt"} | {p.relative_to(ROOT).as_posix() for p in (ROOT / "mobile").rglob("*") if p.is_file()}
            actual = {p.relative_to(destination).as_posix() for p in destination.rglob("*") if p.is_file()}
            self.assertEqual(actual, expected)
            for name in expected:
                self.assertEqual((destination / name).read_bytes(), (ROOT / name).read_bytes(), name)
        self.assertEqual(before, {p: release.describe(p.read_bytes()) for p in protected_paths})

    def test_relabelled_legacy_hosting_file_is_rejected(self):
        manifest = json.loads((ROOT / "releases/0.4.3.json").read_text())
        data = manifest["hosting_files"]["index.html"]["text"].encode() + b"changed"
        manifest["hosting_files"]["index.html"] = {"text": data.decode(), **release.describe(data)}
        with self.assertRaises(ValueError):
            release.validate_manifest(manifest)


if __name__ == "__main__":
    unittest.main()

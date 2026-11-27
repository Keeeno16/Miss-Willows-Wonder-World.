"""Promotion/rollback guards run against disposable local Git repositories only."""
from __future__ import annotations

import copy
from email.message import Message
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".deployment"))
import promotion
import release
import verify_live


def git(repository: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(repository), *args], stderr=subprocess.DEVNULL).decode().strip()


def initialize(repository: Path, branch: str) -> None:
    repository.mkdir(parents=True, exist_ok=True)
    git(repository, "init", "-b", branch)
    git(repository, "config", "user.name", "Willow Test")
    git(repository, "config", "user.email", "test@example.invalid")
    git(repository, "config", "core.hooksPath", "/dev/null")
    git(repository, "remote", "add", "origin", "https://github.com/" + promotion.REPOSITORY + ".git")


def commit_all(repository: Path, branch: str) -> str:
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Test static snapshot")
    commit = git(repository, "rev-parse", "HEAD")
    git(repository, "update-ref", "refs/remotes/origin/" + branch, commit)
    return commit


def export_fixture(directory: Path) -> None:
    directory.mkdir()
    files = {"index.js": b"var Engine={};\n", "index.wasm": b"\x00asm\x01\x00\x00\x00fixture",
        "index.pck": b"GDPCfixture", "GODOT_THIRD_PARTY_NOTICES.txt": b"Fixture notices.\n",
        "index.audio.worklet.js": b"// audio fixture\n", "index.audio.position.worklet.js": b"// position fixture\n"}
    config = {"executable": "index", "fileSizes": {name: len(files[name]) for name in ("index.pck", "index.wasm")}}
    files["index.html"] = ('<!doctype html><script src="index.js"></script><script>const cfg=' + json.dumps(config) + ';</script>').encode()
    for name, content in files.items():
        (directory / name).write_bytes(content)


def trusted_run(source: str) -> dict:
    return {"id": 123, "repository": {"full_name": promotion.REPOSITORY},
        "head_repository": {"full_name": promotion.REPOSITORY}, "path": promotion.CANDIDATE_WORKFLOW,
        "head_branch": "main", "head_sha": source, "event": "push", "status": "completed", "conclusion": "success"}


class PromotionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "source"
        initialize(self.source, "main")
        (self.source / "source.txt").write_text("Source fixture, never a live game")
        self.source_commit = commit_all(self.source, "main")
        export = self.root / "export"
        export_fixture(export)
        self.old = release.pack(export, "0.5.0", self.source_commit, "4.6.3", self.root / "old")
        (export / "index.html").write_bytes((export / "index.html").read_bytes() + b"\n<!-- candidate 0.5.1 -->\n")
        self.new = release.pack(export, "0.5.1", self.source_commit, "4.6.3", self.root / "new")
        self.publication = self.root / "publication"
        release.stage(self.root / "old/release.json", self.root / "old" / self.old["archive"]["filename"], self.publication)
        initialize(self.publication, promotion.PUBLICATION_BRANCH)
        self.live_commit = commit_all(self.publication, promotion.PUBLICATION_BRANCH)
        self.options = dict(source=self.source, publication=self.publication,
            manifest_path=self.root / "new/release.json", archive_path=self.root / "new" / self.new["archive"]["filename"],
            run_id=123, source_commit=self.source_commit, expected_release=self.new["archive"]["sha256"],
            expected_live_commit=self.live_commit, expected_live_archive=self.old["archive"]["sha256"])
        self.checked_run = patch.object(promotion, "check_run", return_value={"run_id": 123})
        self.checked_run.start()
        self.addCleanup(self.checked_run.stop)

    def site(self) -> dict[str, bytes]:
        return promotion.read_site_directory(self.publication)

    def test_default_prepare_does_not_modify_or_commit(self):
        before = self.site()
        result = promotion.promote(**self.options)
        self.assertFalse(result["applied"])
        self.assertEqual(before, self.site())
        self.assertEqual(git(self.publication, "rev-parse", "HEAD"), self.live_commit)
        self.assertEqual(git(self.publication, "status", "--porcelain"), "")

    def test_explicit_apply_changes_only_static_worktree_without_commit(self):
        self.assertNotEqual(self.old["archive"]["sha256"], self.new["archive"]["sha256"])
        source_before = git(self.source, "status", "--porcelain")
        result = promotion.promote(**self.options, apply=True, confirmation="PUBLISH WILLOW", device_tests_passed=True)
        self.assertTrue(result["applied"])
        build = promotion.validate_site(self.site())
        self.assertEqual(build["version"], "0.5.1")
        self.assertEqual(git(self.publication, "rev-parse", "HEAD"), self.live_commit)
        self.assertEqual(git(self.source, "status", "--porcelain"), source_before)

    def test_apply_requires_exact_confirmation_and_device_attestation(self):
        before = self.site()
        for phrase, devices in ((None, True), ("publish", True), ("PUBLISH WILLOW", False)):
            with self.subTest(phrase=phrase, devices=devices), self.assertRaises(ValueError):
                promotion.promote(**self.options, apply=True, confirmation=phrase, device_tests_passed=devices)
        self.assertEqual(before, self.site())

    def test_wrong_branch_and_wrong_origin_refused(self):
        git(self.publication, "branch", "-m", "main")
        with self.assertRaises(ValueError):
            promotion.promote(**self.options)
        git(self.publication, "branch", "-m", promotion.PUBLICATION_BRANCH)
        git(self.publication, "remote", "set-url", "origin", "https://github.com/someone/another-repo.git")
        with self.assertRaises(ValueError):
            promotion.promote(**self.options)

    def test_same_checkout_cannot_be_source_and_publication(self):
        options = dict(self.options, source=self.publication)
        with self.assertRaises(ValueError):
            promotion.promote(**options)

    def test_stale_head_stale_tracking_ref_or_wrong_live_digest_refused(self):
        for change in ({"expected_live_commit": "2" * 40}, {"expected_live_archive": "2" * 64}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                promotion.promote(**dict(self.options, **change))
        git(self.publication, "update-ref", "-d", "refs/remotes/origin/mobile-live")
        with self.assertRaises(ValueError):
            promotion.promote(**self.options)

    def test_dirty_publication_and_dirty_source_refused(self):
        for repository in (self.publication, self.source):
            path = repository / "unreviewed.txt"
            path.write_text("Unreviewed content")
            with self.subTest(repository=repository.name), self.assertRaises(ValueError):
                promotion.promote(**self.options)
            path.unlink()

    def test_source_commit_must_be_an_ancestor_of_main(self):
        git(self.source, "checkout", "-b", "unmerged")
        (self.source / "extra.txt").write_text("Unmerged")
        unmerged = commit_all(self.source, "unmerged")
        git(self.source, "checkout", "main")
        with self.assertRaises(ValueError):
            promotion.promote(**dict(self.options, source_commit=unmerged))

    def test_candidate_digest_and_source_identity_must_match_review(self):
        with self.assertRaises(ValueError):
            promotion.promote(**dict(self.options, expected_release="f" * 64))
        manifest = copy.deepcopy(self.new)
        manifest["source_commit"] = "f" * 40
        self.options["manifest_path"].write_bytes(release.canonical_json(manifest))
        with self.assertRaises(ValueError):
            promotion.promote(**self.options)

    def test_static_branch_may_not_contain_source(self):
        (self.publication / "project.godot").write_text("This must not be in the public branch")
        changed = commit_all(self.publication, promotion.PUBLICATION_BRANCH)
        with self.assertRaises(ValueError):
            promotion.promote(**dict(self.options, expected_live_commit=changed))

    def test_recorded_root_hash_is_checked(self):
        (self.publication / "index.html").write_text("Unexpected redirect")
        changed = commit_all(self.publication, promotion.PUBLICATION_BRANCH)
        with self.assertRaises(ValueError):
            promotion.promote(**dict(self.options, expected_live_commit=changed))

    def test_rollback_prepare_and_apply_from_git_history(self):
        baseline = self.site()
        promotion.promote(**self.options, apply=True, confirmation="PUBLISH WILLOW", device_tests_passed=True)
        current = commit_all(self.publication, promotion.PUBLICATION_BRANCH)
        options = dict(publication=self.publication, rollback_commit=self.live_commit,
            expected_release=self.old["archive"]["sha256"], expected_live_commit=current,
            expected_live_archive=self.new["archive"]["sha256"])
        prepared = promotion.rollback(**options)
        self.assertFalse(prepared["applied"])
        self.assertEqual(promotion.validate_site(self.site())["version"], "0.5.1")
        with patch.object(release, "validate", side_effect=AssertionError("No ZIP should be needed for rollback")):
            promotion.rollback(**options, apply=True, confirmation="ROLLBACK WILLOW")
        self.assertEqual(self.site(), baseline)

    def test_rollback_must_target_retained_ancestor_and_expected_archive(self):
        options = dict(publication=self.publication, rollback_commit=self.live_commit,
            expected_release=self.old["archive"]["sha256"], expected_live_commit=self.live_commit,
            expected_live_archive=self.old["archive"]["sha256"])
        for change in ({"rollback_commit": self.source_commit}, {"expected_release": "f" * 64}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                promotion.rollback(**dict(options, **change))


class RunProvenanceTests(unittest.TestCase):
    def test_untrusted_or_unsuccessful_runs_are_refused(self):
        source = "1" * 40
        original = trusted_run(source)
        promotion.validate_run_metadata(original, 123, source)
        changes = [
            {"id": 124}, {"event": "pull_request"}, {"head_branch": "proposal/reusable-releases"},
            {"head_sha": "2" * 40}, {"status": "in_progress"}, {"conclusion": "failure"},
            {"path": ".github/workflows/untrusted.yml"}, {"repository": {"full_name": "attacker/fork"}},
            {"head_repository": {"full_name": "attacker/fork"}},
        ]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                promotion.validate_run_metadata(dict(original, **change), 123, source)

    def test_matching_run_requires_exact_unexpired_artifact(self):
        source = "1" * 40
        run = trusted_run(source)
        artifact = {"id": 456, "name": "willow-mobile-" + source, "expired": False,
                    "workflow_run": {"id": 123, "head_sha": source}}
        with patch.object(promotion, "github_json", side_effect=[run, {"total_count": 1, "artifacts": [artifact]}]):
            self.assertEqual(promotion.check_run(123, source)["artifact_id"], 456)
        for artifacts in ([], [dict(artifact, expired=True)], [dict(artifact, name="willow-mobile-other")], [artifact, artifact]):
            with self.subTest(artifacts=artifacts), patch.object(promotion, "github_json", side_effect=[run, {"total_count": len(artifacts), "artifacts": artifacts}]), self.assertRaises(ValueError):
                promotion.check_run(123, source)


class RealBaselineRollbackTests(unittest.TestCase):
    def test_real_043_rollback_uses_git_bytes_after_artifacts_are_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            publication = root / "publication"
            release.stage(ROOT / "releases/0.4.3.json", ROOT / "WillowsWonders_v0.4.3_Web_Playtest.zip", publication)
            baseline = promotion.read_site_directory(publication)
            initialize(publication, promotion.PUBLICATION_BRANCH)
            original_commit = commit_all(publication, promotion.PUBLICATION_BRANCH)
            export_fixture(root / "export")
            new = release.pack(root / "export", "0.5.1", "1" * 40, "4.6.3", root / "candidate")
            release.stage(root / "candidate/release.json", root / "candidate" / new["archive"]["filename"], root / "new-site")
            promotion._apply_site(publication, promotion.read_site_directory(root / "new-site"))
            current = commit_all(publication, promotion.PUBLICATION_BRANCH)
            shutil.rmtree(root / "candidate")
            with patch.object(release, "validate", side_effect=AssertionError("No release ZIP")), patch.object(promotion, "github_json", side_effect=AssertionError("No GitHub artifact lookup")):
                promotion.rollback(publication, original_commit, release.LEGACY_SHA256, current,
                    new["archive"]["sha256"], apply=True, confirmation="ROLLBACK WILLOW")
            self.assertEqual(promotion.read_site_directory(publication), baseline)
            self.assertEqual(git(publication, "rev-parse", "HEAD"), current)


class LiveVerificationTests(unittest.TestCase):
    def response(self, data: bytes, content_type: str):
        class Response:
            status = 200
            headers = Message()
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def read(self, limit):
                return data[:limit]
        response = Response()
        response.headers["Content-Type"] = content_type
        return response

    def test_plain_http_and_cross_origin_redirects_refused(self):
        with self.assertRaises(ValueError):
            verify_live.validate_base("http://example.com")
        request = verify_live.urllib.request.Request("https://example.com/mobile/index.js")
        with self.assertRaises(ValueError):
            verify_live.SameOriginRedirects().redirect_request(request, None, 302, "moved", {}, "https://other.example.com/index.js")

    def test_download_must_match_size_hash_and_mime(self):
        expected = b"\x00asm\x01\x00\x00\x00fixture"
        with patch.object(verify_live.urllib.request, "build_opener") as factory:
            factory.return_value.open.return_value = self.response(expected, "application/wasm")
            self.assertTrue(verify_live.verify_file("https://example.com", "mobile/index.wasm", expected)["sha256_verified"])
            for data, mime in ((expected + b"extra", "application/wasm"), (b"x" * len(expected), "application/wasm"), (expected, "text/plain")):
                factory.return_value.open.return_value = self.response(data, mime)
                with self.subTest(data=data, mime=mime), self.assertRaises(ValueError):
                    verify_live.verify_file("https://example.com", "mobile/index.wasm", expected)

    def test_pck_accepts_the_mime_served_by_the_current_render_baseline(self):
        expected = b"GDPCfixture"
        with patch.object(verify_live.urllib.request, "build_opener") as factory:
            factory.return_value.open.return_value = self.response(expected, "binary/octet-stream")
            self.assertTrue(verify_live.verify_file("https://example.com", "mobile/index.pck", expected)["sha256_verified"])


if __name__ == "__main__":
    unittest.main()

"""Build provenance and false-success regression tests; no game export is faked."""
from __future__ import annotations

import contextlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".deployment"))
import build_mobile as build


class BuildIdentityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "--initial-branch=main")
        self.git("config", "user.name", "Release test")
        self.git("config", "user.email", "test@example.invalid")
        (self.repo / "game").mkdir()
        (self.repo / "game/project.godot").write_text('[application]\nconfig/version="0.5.0"\n')
        self.git("add", "game")
        self.git("commit", "-m", "Fixture source")
        self.sha = self.git("rev-parse", "HEAD")
        self.scope = patch.object(build, "ROOT", self.repo)
        self.scope.start()
        self.addCleanup(self.scope.stop)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], text=True,
                                       stderr=subprocess.DEVNULL).strip()

    def test_clean_exact_source_commit(self):
        self.assertEqual(build.source_identity(self.sha), self.sha)

    def test_modified_source_cannot_claim_old_commit(self):
        (self.repo / "game/project.godot").write_text('config/version="9.9.9"\n')
        with self.assertRaises(ValueError):
            build.source_identity(self.sha)

    def test_untracked_source_cannot_be_silently_included(self):
        (self.repo / "game/uncommitted.gd").write_text("extends Node\n")
        with self.assertRaises(ValueError):
            build.source_identity(self.sha)

    def test_wrong_expected_commit_rejected(self):
        with self.assertRaises(ValueError):
            build.source_identity("0" * 40)

    def test_snapshot_reads_git_object_not_edited_worktree(self):
        (self.repo / "game/project.godot").write_text('config/version="9.9.9"\n')
        game = build.snapshot_source(self.sha, self.root / "snapshot")
        self.assertEqual(build.read_version(game), "0.5.0")

    def test_normalized_output_cannot_target_live_or_git(self):
        for directory in ("mobile", ".git", "game"):
            with self.subTest(directory=directory), self.assertRaises(ValueError):
                build.check_output(self.repo / "build" / ".." / directory / "new")

    def test_output_symlink_alias_cannot_target_source(self):
        (self.root / "alias").symlink_to(self.repo / "game", target_is_directory=True)
        with self.assertRaises(ValueError):
            build.check_output(self.root / "alias" / "new")

    def test_existing_output_preserved(self):
        target = self.root / "candidate"
        target.mkdir()
        (target / "keep.txt").write_text("keep")
        with self.assertRaises(ValueError):
            build.check_output(target)
        self.assertEqual((target / "keep.txt").read_text(), "keep")


class GodotResultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def check(self, stdout, args):
        result = subprocess.CompletedProcess([], 0, stdout=stdout)
        with patch.object(build.subprocess, "run", return_value=result), contextlib.redirect_stderr(io.StringIO()):
            build.run_godot(Path("godot"), self.root, args, {}, self.root / "check.log")

    def test_resource_error_with_zero_exit_is_failure(self):
        with self.assertRaises(ValueError):
            self.check("Godot Engine\nERROR: Failed loading resource.\n", ["--editor", "--import"])

    def test_script_error_with_zero_exit_is_failure(self):
        with self.assertRaises(ValueError):
            self.check("SCRIPT ERROR: Parse Error: Unknown symbol.\n", ["--script", "suite.gd"])

    def test_suite_must_report_completed_assertions(self):
        with self.assertRaises(ValueError):
            self.check("Godot Engine\n", ["--script", "suite.gd"])

    def test_failed_assertions_are_rejected_even_with_zero_exit(self):
        with self.assertRaises(ValueError):
            self.check("CONTENT RESULT: 8 passed; 1 failed\n", ["--script", "suite.gd"])


if __name__ == "__main__":
    unittest.main()

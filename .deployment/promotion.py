#!/usr/bin/env python3
"""Prepare or explicitly apply a release to a separate mobile-live checkout.

Default: validate and report only. --apply edits that local checkout but never
commits, pushes, changes Render settings, or writes to the source checkout.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

import release


REPOSITORY = "Keeeno16/Miss-Willows-Wonder-World."
PUBLICATION_BRANCH = "mobile-live"
CANDIDATE_WORKFLOW = ".github/workflows/check-mobile.yml"
SITE_ROOT_FILES = {"index.html", "robots.txt", "mobile/build.json"}
SITE_ALLOWED = SITE_ROOT_FILES | {"mobile/" + name for name in release.REQUIRED | release.OPTIONAL}
MAX_API_BYTES = 2 * 1024 * 1024


def _sha(value: str, *, archive: bool = False) -> None:
    pattern = release.SHA_RE if archive else release.COMMIT_RE
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError("Expected a full lowercase SHA256" if archive else "Expected a full lowercase Git commit SHA")


def git(repository: Path, *args: str) -> bytes:
    result = subprocess.run(["git", "-C", str(repository), *args], capture_output=True)
    if result.returncode:
        raise ValueError("Git validation failed: " + " ".join(args[:2]))
    return result.stdout


def _repository(repository: Path) -> None:
    if repository.is_symlink() or not repository.is_dir():
        raise ValueError("Use a real Git working directory")
    root = Path(git(repository, "rev-parse", "--show-toplevel").decode().strip()).resolve()
    if root != repository.resolve():
        raise ValueError("The checkout path must be the repository root")
    origin = git(repository, "remote", "get-url", "origin").decode().strip()
    approved = {
        "https://github.com/" + REPOSITORY,
        "https://github.com/" + REPOSITORY + ".git",
        "git@github.com:" + REPOSITORY + ".git",
        "ssh://git@github.com/" + REPOSITORY + ".git",
    }
    if origin not in approved:
        raise ValueError("Checkout origin is not the Willow repository")


def _clean(repository: Path, *, include_ignored: bool = False) -> None:
    arguments = ["status", "--porcelain", "--untracked-files=all"]
    if include_ignored:
        arguments.append("--ignored")
    if git(repository, *arguments):
        raise ValueError("The publication/source checkout must be clean")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected redirect from the GitHub metadata API")


def github_json(path: str) -> dict:
    token = os.environ.get("GH_TOKEN")
    if not token:
        raise ValueError("GH_TOKEN is required to verify the candidate's GitHub run")
    request = urllib.request.Request("https://api.github.com/repos/" + REPOSITORY + path,
        headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "Willow-Release-Review"})
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        data = response.read(MAX_API_BYTES + 1)
    if len(data) > MAX_API_BYTES:
        raise ValueError("GitHub run metadata exceeds limit")
    return release._json(data)


def validate_run_metadata(run: dict, run_id: int, source_commit: str) -> None:
    _sha(source_commit)
    if type(run_id) is not int or run_id <= 0:
        raise ValueError("Expected a positive workflow run ID")
    if (run.get("id") != run_id or run.get("repository", {}).get("full_name") != REPOSITORY
            or run.get("head_repository", {}).get("full_name") != REPOSITORY
            or run.get("path") != CANDIDATE_WORKFLOW
            or run.get("head_branch") != "main" or run.get("head_sha") != source_commit
            or run.get("event") not in {"push", "workflow_dispatch"}
            or run.get("status") != "completed" or run.get("conclusion") != "success"):
        raise ValueError("Candidate must come from a successful main-branch check-mobile.yml run in this repository")


def check_run(run_id: int, source_commit: str) -> dict:
    _sha(source_commit)
    if type(run_id) is not int or run_id <= 0:
        raise ValueError("Expected a positive workflow run ID")
    run = github_json("/actions/runs/" + str(run_id))
    validate_run_metadata(run, run_id, source_commit)
    listing = github_json("/actions/runs/" + str(run_id) + "/artifacts?per_page=100")
    if type(listing.get("total_count")) is not int or listing["total_count"] > 100:
        raise ValueError("Unexpected candidate artifact inventory")
    artifact_name = "willow-mobile-" + source_commit
    matches = [item for item in listing.get("artifacts", []) if item.get("name") == artifact_name]
    if len(matches) != 1 or matches[0].get("expired") is not False or type(matches[0].get("id")) is not int:
        raise ValueError("Expected exactly one retained candidate artifact with the exact source SHA in its name")
    artifact = matches[0]
    association = artifact.get("workflow_run", {})
    if association and (association.get("id") != run_id or association.get("head_sha") != source_commit):
        raise ValueError("Candidate artifact is associated with a different run or source commit")
    return {"run_id": run_id, "source_commit": source_commit, "artifact_name": artifact_name,
            "artifact_id": artifact["id"]}


def validate_site(files: dict[str, bytes]) -> dict:
    """Verify a complete static snapshot, including its root redirect and robots."""
    if not SITE_ROOT_FILES.issubset(files) or set(files) - SITE_ALLOWED:
        raise ValueError("Publication checkout must contain only the expected static site")
    if sum(map(len, files.values())) > release.MAX_TOTAL + release.MAX_MANIFEST:
        raise ValueError("Static site exceeds size limit")
    build = release._json(files["mobile/build.json"])
    version = build.get("version")
    if not isinstance(version, str) or not release.VERSION_RE.fullmatch(version):
        raise ValueError("Static build manifest has an invalid version")
    _sha(build.get("release_archive_sha256"), archive=True)
    inventory = build.get("files")
    if not isinstance(inventory, dict) or not release.REQUIRED.issubset(inventory):
        raise ValueError("Incomplete static build manifest")
    if set(inventory) - release.REQUIRED - release.OPTIONAL:
        raise ValueError("Unsupported file in static build manifest")
    if set(files) != SITE_ROOT_FILES | {"mobile/" + name for name in inventory}:
        raise ValueError("Static tree does not match its complete file inventory")
    payload = {}
    for name, details in inventory.items():
        release._file_descriptor(details)
        data = files["mobile/" + name]
        if release.describe(data) != details:
            raise ValueError("Static payload hash mismatch: " + name)
        payload[name] = data
    release.validate_payload(payload)
    if version == "0.4.3":
        if (build["release_archive_sha256"] != release.LEGACY_SHA256
                or build.get("source_commit") != release.LEGACY_UPLOAD_COMMIT):
            raise ValueError("Legacy static build does not identify the protected baseline")
        for name, expected in release.LEGACY_HOSTING_SHA256.items():
            if release.digest(files[name]) != expected:
                raise ValueError("Legacy hosting bytes do not match the original baseline")
    else:
        if build.get("schema") != release.SCHEMA or build.get("project") != release.PROJECT:
            raise ValueError("Unsupported static build manifest")
        _sha(build.get("source_commit"))
        hosting = build.get("hosting_files")
        if not isinstance(hosting, dict) or set(hosting) != {"index.html", "robots.txt"}:
            raise ValueError("Static build must record the two root file hashes")
        for name, details in hosting.items():
            release._file_descriptor(details)
            if release.describe(files[name]) != details:
                raise ValueError("Static root file hash mismatch: " + name)
    return build


def read_site_tree(repository: Path, commit: str) -> dict[str, bytes]:
    _sha(commit)
    if git(repository, "cat-file", "-t", commit).strip() != b"commit":
        raise ValueError("Publication snapshot must be a commit")
    entries = git(repository, "ls-tree", "-r", "-l", "-z", "--full-tree", commit).split(b"\x00")
    files = {}
    total = 0
    for entry in entries:
        if not entry:
            continue
        metadata, raw_name = entry.split(b"\t", 1)
        mode, kind, object_id, raw_size = metadata.split()
        name = raw_name.decode("utf-8")
        if name not in SITE_ALLOWED or mode != b"100644" or kind != b"blob":
            raise ValueError("Publication commit contains source, an unexpected path, or a nonregular file")
        size = int(raw_size)
        total += size
        if size <= 0 or total > release.MAX_TOTAL + release.MAX_MANIFEST:
            raise ValueError("Invalid publication snapshot size")
        files[name] = git(repository, "cat-file", "blob", object_id.decode())
    validate_site(files)
    return files


def read_site_directory(directory: Path) -> dict[str, bytes]:
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Expected a real static-site directory")
    files = {}
    total = 0
    for path in directory.rglob("*"):
        if path.relative_to(directory).parts[0] == ".git":
            continue
        if path.is_symlink():
            raise ValueError("Static site must not contain symlinks")
        if path.is_dir():
            continue
        name = path.relative_to(directory).as_posix()
        if name not in SITE_ALLOWED:
            raise ValueError("Unexpected static-site file: " + name)
        data = release._read_file(path, release.MAX_TOTAL + release.MAX_MANIFEST - total)
        total += len(data)
        files[name] = data
    validate_site(files)
    return files


def check_publication(repository: Path, expected_commit: str, expected_archive: str) -> dict:
    _sha(expected_commit)
    _sha(expected_archive, archive=True)
    _repository(repository)
    if git(repository, "symbolic-ref", "--short", "HEAD").decode().strip() != PUBLICATION_BRANCH:
        raise ValueError("Only a separate mobile-live branch checkout can be prepared or changed")
    if (git(repository, "rev-parse", "HEAD").decode().strip() != expected_commit
            or git(repository, "rev-parse", "refs/remotes/origin/" + PUBLICATION_BRANCH).decode().strip() != expected_commit):
        raise ValueError("Publication commit is stale; review the current mobile-live head before retrying")
    _clean(repository, include_ignored=True)
    current = validate_site(read_site_tree(repository, expected_commit))
    if current["release_archive_sha256"] != expected_archive:
        raise ValueError("The current publication archive digest does not match the approved expectation")
    return current


def _apply_site(repository: Path, files: dict[str, bytes]) -> None:
    # No writes begin until both complete snapshots and all guards have passed.
    # Replacement is local only; one later Git commit is the publication unit.
    with tempfile.TemporaryDirectory(prefix=".willow-promotion-", dir=repository.parent) as tmp:
        temporary = Path(tmp)
        incoming = temporary / "site"
        release._write_new_tree(incoming, files)
        backup = temporary / "backup"
        backup.mkdir()
        moved = []
        try:
            for name in ("mobile", "index.html", "robots.txt"):
                os.replace(repository / name, backup / name)
                moved.append(name)
                os.replace(incoming / name, repository / name)
        except BaseException:
            for name in reversed(moved):
                target = repository / name
                if target.is_dir():
                    shutil.rmtree(target)
                elif os.path.lexists(target):
                    target.unlink()
                os.replace(backup / name, target)
            raise


def _confirmation(apply: bool, confirmation: str | None, expected: str, devices: bool = True) -> None:
    if apply and (confirmation != expected or not devices):
        raise ValueError("Applying requires the exact confirmation phrase and, for a new release, completed device tests")


def promote(source: Path, publication: Path, manifest_path: Path, archive_path: Path,
            run_id: int, source_commit: str, expected_release: str, expected_live_commit: str,
            expected_live_archive: str, *, apply: bool = False, confirmation: str | None = None,
            device_tests_passed: bool = False) -> dict:
    _sha(source_commit)
    _sha(expected_release, archive=True)
    _confirmation(apply, confirmation, "PUBLISH WILLOW", device_tests_passed)
    if source.resolve() == publication.resolve():
        raise ValueError("Source and publication must use separate checkouts")
    _repository(source)
    _clean(source)
    git(source, "merge-base", "--is-ancestor", source_commit, "refs/remotes/origin/main")
    current = check_publication(publication, expected_live_commit, expected_live_archive)
    run = check_run(run_id, source_commit)
    manifest, _ = release.validate(manifest_path, archive_path)
    if manifest["source_commit"] != source_commit or manifest["archive"]["sha256"] != expected_release:
        raise ValueError("Candidate source commit or archive digest differs from the reviewed release")
    with tempfile.TemporaryDirectory(prefix="willow-reviewed-candidate-") as tmp:
        destination = Path(tmp) / "site"
        release.stage(manifest_path, archive_path, destination)
        files = read_site_directory(destination)
    # Recheck after API/download validation so concurrent local edits are refused.
    check_publication(publication, expected_live_commit, expected_live_archive)
    if apply:
        _apply_site(publication, files)
    return {"operation": "promote", "applied": apply, "version": manifest["version"],
            "source_commit": source_commit, "run_id": run["run_id"],
            "archive_sha256": expected_release, "previous_archive_sha256": current["release_archive_sha256"],
            "expected_publication_commit": expected_live_commit, "publication_branch": PUBLICATION_BRANCH}


def rollback(publication: Path, rollback_commit: str, expected_release: str,
             expected_live_commit: str, expected_live_archive: str, *, apply: bool = False,
             confirmation: str | None = None) -> dict:
    _sha(rollback_commit)
    _sha(expected_release, archive=True)
    _confirmation(apply, confirmation, "ROLLBACK WILLOW")
    current = check_publication(publication, expected_live_commit, expected_live_archive)
    git(publication, "merge-base", "--is-ancestor", rollback_commit, expected_live_commit)
    files = read_site_tree(publication, rollback_commit)
    restored = validate_site(files)
    if restored["release_archive_sha256"] != expected_release:
        raise ValueError("Retained rollback commit is not the expected release archive")
    check_publication(publication, expected_live_commit, expected_live_archive)
    if apply:
        _apply_site(publication, files)
    return {"operation": "rollback", "applied": apply, "version": restored["version"],
            "rollback_commit": rollback_commit, "archive_sha256": expected_release,
            "previous_archive_sha256": current["release_archive_sha256"],
            "expected_publication_commit": expected_live_commit, "publication_branch": PUBLICATION_BRANCH}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check-run", help="Authenticate and verify the candidate run and artifact")
    check.add_argument("--run-id", type=int, required=True)
    check.add_argument("--source-commit", required=True)
    for name in ("promote", "rollback"):
        sub = commands.add_parser(name, help="Prepare only unless --apply is explicitly supplied")
        sub.add_argument("--publication-repo", type=Path, required=True)
        sub.add_argument("--expected-release-sha256", required=True)
        sub.add_argument("--expected-live-commit", required=True)
        sub.add_argument("--expected-live-sha256", required=True)
        sub.add_argument("--apply", action="store_true")
        sub.add_argument("--confirmation")
        if name == "promote":
            sub.add_argument("--source-repo", type=Path, required=True)
            sub.add_argument("--manifest", type=Path, required=True)
            sub.add_argument("--archive", type=Path, required=True)
            sub.add_argument("--run-id", type=int, required=True)
            sub.add_argument("--source-commit", required=True)
            sub.add_argument("--device-tests-passed", action="store_true")
        else:
            sub.add_argument("--rollback-commit", required=True)
    args = parser.parse_args()
    try:
        if args.command == "check-run":
            result = check_run(args.run_id, args.source_commit)
            if os.environ.get("GITHUB_OUTPUT"):
                with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
                    for key in ("artifact_name", "artifact_id", "source_commit"):
                        stream.write(key + "=" + str(result[key]) + "\n")
        elif args.command == "promote":
            result = promote(args.source_repo, args.publication_repo, args.manifest, args.archive,
                args.run_id, args.source_commit, args.expected_release_sha256, args.expected_live_commit,
                args.expected_live_sha256, apply=args.apply, confirmation=args.confirmation,
                device_tests_passed=args.device_tests_passed)
        else:
            result = rollback(args.publication_repo, args.rollback_commit, args.expected_release_sha256,
                args.expected_live_commit, args.expected_live_sha256, apply=args.apply, confirmation=args.confirmation)
    except (ValueError, OSError, subprocess.SubprocessError, urllib.error.URLError) as error:
        print("Promotion refused: " + str(error), file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

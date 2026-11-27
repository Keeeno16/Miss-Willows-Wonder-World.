# Willow release and source proposal

Prepared for review on November 26, 2026. This proposal does not activate live
publishing. Repository baseline: `d5b448932be868c038590d5e51fc5c2ea82fc27e`.

## The main finding

GitHub contained a browser export and its publisher, but no editable Godot project.
The release workflow was deliberately written for one approved ZIP. A reusable
source/build workflow therefore needed both source recovery and release tooling.

The saved `WillowsWonders_v0.5.0_Foundation_Source.zip` supplies the development
candidate. Its exact SHA256 is
`599fc91021759caeb11e278a6db6069468969c11e2c237a5172ca5c490b38401`.
The older 0.4.3 source was separately recovered to compare asset preservation.
Source provenance and the original paths are recorded in `source-origin.json`.

## Review of the existing publisher

The original [workflow](https://github.com/Keeeno16/Miss-Willows-Wonder-World./blob/d5b448932be868c038590d5e51fc5c2ea82fc27e/.github/workflows/publish-mobile.yml)
listens for changes to a specifically named 0.4.3 ZIP and deployment files on
`main`. Its [publisher](https://github.com/Keeeno16/Miss-Willows-Wonder-World./blob/d5b448932be868c038590d5e51fc5c2ea82fc27e/.deployment/publish_mobile.py)
checks a hardcoded archive SHA256, validates an exact file inventory, extracts
the approved bytes into `mobile/`, and commits them back to `main` for Render.

The strong parts are preserved: pinned checkout action, least-privilege validation,
whole-archive checks before writes, traversal/symlink/duplicate rejection, required
Godot signatures, and no force pushes. The reuse problems are:

| Finding | Effect | Proposed correction |
| --- | --- | --- |
| Version appears in triggers, filename, checksum constant, launcher text and commit message | Every release requires deployment-code edits | Derive candidate version from `game/project.godot`; record checksums in release manifests |
| Publisher/workflow maintenance on `main` triggers publication | A maintenance merge can republish the same game | Read-only candidate build; explicitly invoked promotion |
| ZIP-only pull requests are outside the old PR filter | No pre-merge archive test for that change | Source/build/release tests in candidate CI; protect preserved baseline |
| `source_commit` is the upload or workflow commit | It cannot identify the original editable source | New candidates require a full clean source commit and record the Godot build |
| Extraction writes into an existing directory | Future releases could retain obsolete files | Validate then assemble a new complete static tree |
| No editable project in Git | GitHub alone cannot reproduce the game | Recover the actual saved source into a single `game/` project |
| Successful publication does not itself check the website | A Git push is not proof of a live deployment | Verify hosted file hashes separately from browser and device tests |
| Candidate artifacts expire | Run artifacts alone are insufficient for long-term rollback | Retain original baseline ZIP and use verified publication-branch history for later rollback |

## What is prepared now

### One source project

`game/project.godot` is the only project to open. App/session logic, individual
worlds, characters, shared visual behavior, UI and content definitions have stable
homes. Scene assets stay with their scenes, following Godot's
[project organization guidance](https://docs.godotengine.org/en/4.6/tutorials/best_practices/project_organization.html).

The content catalog registers the current garden, foundation question bank and
default explorer. It validates stable IDs, question choices/answers, scene
references, safe world bounds, declared friends and appearance material targets.
Question reorderings restore progress by ID. Removed selections fall back to
defaults without clearing earned stars. Appearance overrides duplicate materials
so changing one explorer does not recolor other characters.

The existing save filename/schema and native save-directory identity are preserved.
Physical browser storage persistence must still be checked on iPhone/iPad when
testing the candidate. The source cleanup does not promise cross-browser or cloud saves.

### Reusable candidate building

`check-mobile.yml` calls `build-mobile.yml` using GitHub's
[reusable workflow mechanism](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows).
These workflows have read-only repository permission and no deployment step.

The builder requires a clean committed checkout, exports a Git snapshot, verifies
the pinned Godot engine/templates, imports all assets, runs four native suites,
exports the single-thread Compatibility Web build, boots the exported PCK from
an empty directory, and validates its final package. Version labels are substituted
only into the isolated build copy. Output includes source commit, toolchain identity,
archive checksum and per-file checksums.

The engine remains 4.6.3 for this work. Upgrading the engine is a separate reviewed
change; it is not mixed into source reorganization. The no-threads Web profile
preserves the current hosting approach described by
[Godot's Web export documentation](https://docs.godotengine.org/en/4.6/tutorials/export/exporting_for_web.html).

### Validated staging and rollback

`.deployment/release.py` provides `pack`, `validate` and `stage` commands. It refuses
existing output destinations and never pushes Git or calls Render. Both audio
worklets are required because the engine loads them dynamically.

`releases/0.4.3.json` preserves the original archive and exact hosting text. Its
rollback test reconstructs all eleven hosted files byte for byte, including the
old manifest's historical metadata. The new descriptor explicitly marks the
original Godot source commit as unknown rather than relabeling its upload commit.

The inactive production template and promotion helper support later release
promotion with expected candidate and currently published hashes. Rollback uses
a retained publication commit, so it does not require an expired Actions artifact
or a rebuild with a newer engine.

The final live audit identified a hosting prerequisite: the CDN recompresses the
launcher PNG after caching. All other ten hosted files match; the PNG's decoded
pixels are unchanged, but its bytes differ. Strict verification deliberately
reports this mismatch. The runbook proposes a PNG-scoped `Cache-Control:
no-transform` response policy and verification before activation. No hosting
setting was changed, and the preserved source/ZIP/static tree are intact.

## Proposed publishing arrangement — requires approval

| Branch/location | Purpose | Can update the live game? |
| --- | --- | --- |
| `main` | Editable source, tests, release tooling and reviewed release metadata | Candidate CI has no write/deploy operation |
| Proposal/feature branches | Review and testing | No |
| `mobile-live` | Only the approved static publication; Git history retains prior builds | Render would follow this branch after the approved switch |
| `.deployment/workflow-proposals/publish-mobile.yml.example` | Review copy of the future manual publisher | Inactive until deliberately installed |

The eventual promotion accepts a successful main-branch candidate run, exact source
commit, archive digest, expected current publication commit and current release
digest. It checks provenance, validates all files, prepares a clean static tree,
and performs a normal Git push. Concurrent publication changes make the operation
fail rather than overwrite another release. Hosted files are verified after the push.

A named GitHub environment alone is not an approval gate: GitHub can automatically
create an unprotected environment. Required reviewers must be configured and
checked during activation. See
[GitHub environment documentation](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments).

## Preserved now

The following remain byte-identical to the baseline commit:

- `WillowsWonders_v0.4.3_Web_Playtest.zip` — SHA256 `059c322df83cf7aa40579b2a9ab468c8e3b0d9edeae78c4bacbb6d996c14f4b8`.
- Every file under `mobile/`, including the original `build.json`.
- Root `index.html` and `robots.txt`.
- `.deployment/publish_mobile.py` and `.github/workflows/publish-mobile.yml`.

No Render configuration, production branch, release tag or live game has been
changed by preparing this proposal. See `VALIDATION.md` for test evidence and
`RELEASE_RUNBOOK.md` for the proposed activation sequence.

## What this does not claim

The recovered 0.5.0 source contains one garden and twelve prototype questions.
This preparation adds organization and extensibility; it does not add completed
worlds, a travel screen, a wardrobe screen, finished curriculum or teacher recordings.
Native engine checks and byte checks are recorded separately from actual browser
execution and physical-device testing.

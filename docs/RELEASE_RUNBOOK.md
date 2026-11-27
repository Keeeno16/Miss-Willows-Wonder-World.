# Release runbook

## Current state and approval boundary

The working site remains the original **0.4.3** mobile export at
<https://miss-willows-wonder-world-vrhr.onrender.com/mobile/>.
The existing active publisher is unchanged. The organized **0.5.0** source and
candidate workflows are a proposal on a separate branch.

The review copy of the future production workflow is
`.deployment/workflow-proposals/publish-mobile.yml.example`. Its location and
extension keep it inactive. Do not copy it into `.github/workflows/` or change
Render's branch until the owner has reviewed and approved activation.

## Everyday development

1. Open `game/project.godot` in the pinned Godot version. Keep the project folder
   name stable. Do not make `CURRENT`, `NEXT`, `FINAL` or numbered project copies.
2. Work on a feature branch. Add content under the relevant feature folder and
   register it in `game/content/catalog.json`.
3. Keep stable content IDs when editing questions or appearance/world definitions.
   See `SOURCE_LAYOUT.md` for the contracts and save compatibility rules.
4. Commit the change, run candidate checks, and review the result. Git history keeps
   the previous source; a new source folder is unnecessary.
5. Change `application/config/version` in `game/project.godot` when preparing a
   new release version. The builder derives all candidate version labels from it.

`game/project.godot` is the version authority. The original 0.4.3 rollback
descriptor remains separately pinned because it identifies a preserved historical
artifact. Do not rewrite that descriptor to represent a different build.

## Build a candidate locally

The complete automated release builder runs on Linux with Python's standard
library and the exact Godot engine/templates. It requires a clean Git checkout
and snapshots source from the commit, rather than exporting uncommitted editor files.

```bash
python3 .deployment/toolchain.py install --directory .toolchain/godot
python3 -m unittest discover -s tests -v
python3 .deployment/publish_mobile.py --self-test
python3 .deployment/build_mobile.py --toolchain .toolchain/godot --output-dir build/candidate
```

The installer verifies pinned SHA256 and official SHA512 archive checksums, then
checks the extracted executable and templates. It never substitutes the system's
installed Godot version. A matching verified toolchain directory can be passed
instead of downloading a second copy.

The builder:

1. Verifies exact commit identity and rejects a dirty checkout.
2. Creates an isolated Git snapshot, substitutes the version in the web launcher,
   and selects the pinned single-thread templates.
3. Imports the game and runs gameplay, mobile, foundation and content regression
   suites with isolated local data directories.
4. Exports a release Web build and boots its PCK from an empty directory, catching
   missing exported content that source files could otherwise mask.
5. Packages the export, notices and audio worklets, verifies the complete archive,
   and writes a release manifest, build report and logs.

Existing output directories are refused. Choose a new output directory or explicitly
discard an obsolete generated output before rebuilding. `build/` and `.toolchain/`
are ignored; they are never treated as editable game source.

The Windows editor workflow remains available through `game/tests/RUN_CHECKS.bat`.
Use GitHub's Linux builder for the canonical release package. Direct editor exports
are convenient local experiments; the reviewed release package comes from the
clean-commit builder, including launcher version substitution and provenance.

## Build in GitHub

**Check Willow mobile candidate** runs for relevant feature/proposal/main pushes
and pull requests. It calls the reusable workflow **Reusable Willow mobile
candidate build**, which has read-only repository permission.

Its artifact is named `willow-mobile-<full source commit>` and contains:

- `WillowsWonders_v<version>_Web_Playtest.zip` — the browser files.
- `release.json` — version, exact source commit, toolchain version, archive and
  per-file checksums.
- `build-report.json` — completed automated checks and explicit pending device status.
- `logs/` — import, native regression, export and pack-startup evidence.

GitHub wraps these files in its own downloadable artifact ZIP. The digest used
for approval/promotion is `release.json` → `archive.sha256` for the **inner game
ZIP**, not the wrapper ZIP's digest. Promote the reviewed produced artifact; a
fresh export from the same source is a new candidate and must not silently replace
it. Pinned inputs do not promise bit-identical Godot output across runs.

Candidate artifacts are retained for **30 days**. Their retention is suitable for
review, not permanent release history. After activation, the publication branch
retains each deployed static tree and its hashes. Rollback uses that retained Git
commit, not the original Actions artifact.

Manual `workflow_dispatch` controls appear only after a workflow exists on the
repository's default branch. A proposal-branch push can still exercise the configured
push-triggered checks without merging or activating publication. See
[GitHub manual workflow documentation](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow).

## Review the exact candidate

Validate and stage the downloaded package into a new directory:

```bash
python3 .deployment/release.py validate --manifest build/candidate/release.json --archive build/candidate/WillowsWonders_v0.5.0_Web_Playtest.zip
python3 .deployment/release.py stage --manifest build/candidate/release.json --archive build/candidate/WillowsWonders_v0.5.0_Web_Playtest.zip --destination build/site-preview
```

The example uses the current candidate version; subsequent package filenames are
reported by `release.json`. The staging command never commits, pushes or deploys.
It builds the whole static tree in a new destination and refuses existing paths.

For desktop testing, serve `build/site-preview` from a local HTTP server and open
`/mobile/`. Physical iPhone/iPad testing needs a separately approved HTTPS preview
host. Keep the production URL on 0.4.3 during candidate testing. Browser storage is
origin-specific, so a preview host does not prove that existing production saves
will survive an update on the production origin.

Before promoting a new version, record the actual candidate archive digest and
test the important device behavior in `game/tests/MOBILE_DEVICE_CHECKLIST.txt`:
launching, landscape/portrait handling, walking/running, interaction, questions,
audio after a gesture, menu resume and persistence after closing/reopening Safari.
Native tests and HTTP file verification do not substitute for those checks.

## Activation sequence — proposed, not performed

Activation changes how production is published and therefore requires the owner's
approval of this proposal. It can initially retain **0.4.3** live; activating the
system does not require promoting **0.5.0** immediately.

1. Recheck the current `main` commit and confirm no legacy publication is running.
   Disable the original automatic publishing workflow before modifying its triggers.
2. Stage the exact original 0.4.3 artifact using `releases/0.4.3.json`. Verify all
   eleven generated hosted files against the current site/repository. Resolve the
   observed CDN PNG transformation described below before treating this as a pass.
3. Create the new **`mobile-live`** publication branch from only that verified
   static tree. Do not include `game/`, build tools or the source ZIPs. Do not force
   an existing branch; if it already exists, inspect it before continuing.
4. Switch only the Willow Render static site's deployed branch to `mobile-live`,
   keeping the same service/URL and a root static publish directory. Confirm Render
   is live and verify every hosted file still matches the original 0.4.3 baseline.
5. Merge the reviewed source/build proposal into `main`. Replace the old
   `.github/workflows/publish-mobile.yml` with the reviewed manual-only example,
   and re-enable that workflow if it was disabled in step 1.
6. Create and inspect the `mobile-production` environment. Configure the required
   reviewer(s) and allowed production branch before relying on environment approval.
   For a sole maintainer, choose rules that still allow that maintainer to approve
   their own explicitly requested release. Merely naming an environment in YAML
   does not configure protection.
7. Run a fresh candidate build on `main`. Record its run ID, full source commit,
   archive SHA256 and device-test evidence. Only a reviewed, successful main build
   can be selected by the promotion template.

At this point normal source commits produce candidate artifacts. Only the explicit
production workflow updates `mobile-live`, which Render follows. The old
automatic commit-back-to-main behavior is retired.

### Observed hosting prerequisite

The final read-only live audit found that Cloudflare recompresses
`/mobile/index.png` after caching. Ten of eleven hosted files match their preserved
hashes; the PNG changes from 21,443 bytes to 15,648 bytes with a `cf-polished`
response header. Both versions decode to the same 800×600 pixels. The repository
and staged original file remain unchanged. This is a hosting transformation, not
a newly published game build, but it correctly fails exact-byte verification.

The proposed response-header adjustment is scoped to PNG images so normal
compression of the large WASM and PCK downloads remains available:

| Render header field | Proposed value |
| --- | --- |
| Path | `/mobile/*.png` |
| Name | `Cache-Control` |
| Value | `public, max-age=0, must-revalidate, no-transform` |

Review existing header rules before applying this setting. Treat it as a proposed
fix that must be verified, not as an already proven solution. If the edge still
rewrites the image, resolve the image-optimization setting with the host before
enabling promotion. Do not weaken or skip the hash.

After that approved hosting adjustment, invalidate/redeploy the same preserved
0.4.3 content as needed, and recheck the canonical URLs after the cache is warm.
No response headers, CDN settings or Render settings were changed during review.

References: [Render custom headers](https://render.com/docs/static-site-headers),
[Cloudflare Polish](https://developers.cloudflare.com/images/polish/), and
[Cloudflare no-transform behavior](https://developers.cloudflare.com/cache/concepts/cache-control/).

## Promote an approved candidate

The proposed workflow accepts the exact successful main candidate run, source
commit and archive SHA256, plus the expected current publication commit and release
SHA256. It requires explicit publication confirmation and completed device checks.

The helper verifies the candidate run belongs to this repository and the intended
workflow, completed successfully, came from `main`, and has the expected source SHA.
Pull-request artifacts cannot be promoted. The source must belong to the reviewed
main history. Archive and payload checks run again immediately before publication.

The publication checkout must be clean, on `mobile-live`, connected to the intended
repository, and still at the expected commit/release. A complete new static tree
is staged first. Only the approved static paths are replaced. The workflow commits
and performs a normal push; it never force-pushes or silently rebases over a
concurrent publication. A failed race requires reviewing the new live state.

After the push, hosted-file verification runs in the same workflow. A push made
with `GITHUB_TOKEN` does not automatically start another ordinary push workflow,
so live verification must not depend on that behavior. See
[GitHub workflow triggering documentation](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow).

The live verifier checks HTTP responses, MIME types, byte counts and SHA256 for the
root files, manifest and every payload file. Render startup can take time; bounded
retries allow for deployment. A timeout reports that verification is incomplete;
it does not falsely mark a release live or silently deploy a different build.

## Roll back without rebuilding

### Exact original 0.4.3

This command is safe for local rehearsal and works now:

```bash
python3 .deployment/release.py stage --manifest releases/0.4.3.json --archive WillowsWonders_v0.4.3_Web_Playtest.zip --destination build/rollback-043
```

It reconstructs the original launcher, all eight playable files, original
`mobile/build.json`, and `robots.txt` byte for byte. It never changes the current
`mobile/` directory or live site.

### Any retained publication

After activation, select a known-good commit already in `mobile-live` history.
Use the proposed workflow's rollback mode, or the helper's `rollback` command to
prepare a dry run with that exact retained commit, target archive digest and the
expected current live commit/digest. The helper verifies the stored manifest and
all retained hosted bytes, including root-file hashes for new releases. It rejects
unknown, unrelated or malformed revisions.

Applying a rollback requires the explicit `ROLLBACK WILLOW` confirmation. It
creates a new forward publication commit containing the old verified static tree;
it does not reset or force-move the branch. This retains release history and works
after Actions artifacts expire. Re-run hosted-file verification after deployment.

## Failure handling

| Failure | Result and next step |
| --- | --- |
| Source is dirty or commit differs | Builder stops; commit the intended source and build again |
| Engine/template checksum differs | Builder stops; do not silently upgrade or bypass the pin |
| Catalog/import/native test fails | Candidate is not produced; repair source and rerun |
| Missing exported content or invalid archive | Candidate/staging stops before publication files are changed |
| Candidate run/artifact expired | Build a new review candidate; use publication history for rollback |
| Current publication changed since review | Promotion stops; inspect the new commit and digest |
| Normal Git push loses a race | No force retry; refresh and review current production state |
| Render/live-byte verification times out | Inspect the observed deployment state; no automatic claim of success |
| Safari/device behavior regresses | Use the verified retained publication rollback; investigate in a new candidate |

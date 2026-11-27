# Validation record

Review date: November 26, 2026, America/New_York. No live publication was performed.

## Preserved baseline

- Repository: `Keeeno16/Miss-Willows-Wonder-World.`
- Baseline `main`: `d5b448932be868c038590d5e51fc5c2ea82fc27e`.
- ZIP: `WillowsWonders_v0.4.3_Web_Playtest.zip`, 14,729,428 bytes.
- ZIP SHA256: `059c322df83cf7aa40579b2a9ab468c8e3b0d9edeae78c4bacbb6d996c14f4b8`.
- Original active workflow, original publisher, ZIP, all `mobile/` files,
  root `index.html` and `robots.txt`: unchanged against that commit.

The new baseline descriptor stages all eleven hosted files byte-identically.
The rollback regression also restores them from a disposable publication branch's
Git history with original-archive access and candidate-artifact lookup disabled.
No rebuild or expired Actions artifact is needed for that rollback.

## Automated checks completed

| Check | Result | Scope |
| --- | --- | --- |
| Godot gameplay regression | 73 passed | Movement, camera, interaction, models and existing behavior |
| Godot mobile regression | 38 passed | Touch controls, landscape layout, mobile behavior |
| Godot foundation regression | 46 passed | Menus, save behavior, settings and rewards |
| Godot content regression | 34 passed | Registry validation, stable IDs, legacy saves, material isolation |
| Python build/release/promotion/verifier tests | 59 passed | Provenance, unsafe archives, exact rollback, stale-state/target guards and HTTPS verification |
| Original publisher self-tests | 15 passed | Existing 0.4.3 validator retained and working |
| GitHub workflow syntax/action expressions | Passed | actionlint 1.7.12; both new workflows, unchanged publisher and inactive promotion template |
| GitHub Actions candidate build | Passed | Run 45921724435 on the proposal branch, including the pinned Node 24 actions |
| Matching Godot toolchain | Verified | Godot 4.6.3 stable official `7d41c59c4`, pinned executable and templates |
| Clean-commit source import | Passed | Isolated snapshot, no source checkout fallback |
| Web release export | Passed | Compatibility renderer, threads/PWA/extensions disabled |
| Exported PCK startup | Passed | Started from an empty directory with the exact engine; no script/resource errors |
| Release ZIP validation | Passed | Complete inventory, launcher dependencies, sizes, signatures and hashes |

Total native Godot assertions: **191**. Python and native counts refer to separate
layers; they are not a claim of 265 end-to-end browser tests.

The six character/garden GLBs, daylight resource and reward sound are identical to
both recovered source versions. Existing script UIDs and asset import identities
are retained. The original twelve question records remain prototype content with
explicit `teacher_reviewed: false` status.

## Canonical review candidate built in GitHub

- Candidate version: **0.5.0**.
- Exact source commit: `025c9724e6f42442c8ab63b4c4f504aa364971b1`.
- Source game tree: `cc5598ba63066e9e1d0e8ac597b30bd68caada4f`.
- Successful [GitHub Actions run 45921724435](https://github.com/Keeeno16/Miss-Willows-Wonder-World./actions/runs/45921724435), completed at approximately **8:18 PM EST** on November 26.
- [Downloadable review artifact](https://github.com/Keeeno16/Miss-Willows-Wonder-World./actions/runs/45921724435/artifacts/15164319620): `willow-mobile-025c9724e6f42442c8ab63b4c4f504aa364971b1`.
- Archive: `WillowsWonders_v0.5.0_Web_Playtest.zip`.
- Game archive SHA256: `d91ec95454bcb914d9901fa4e84f72012b55c55b24a2330fee5a46ed6549acc1`.
- Outer GitHub artifact ZIP SHA256: `ac0aabdf0a349c675143ebafdce2c38ef9f840d90098cb76498540e04ac032ce`.
- Playable files: eight, plus generated hosting manifest/root files when staged.
- Build output contains `release.json`, `build-report.json` and per-step logs.

The game ZIP is inside the GitHub artifact download. Promotion uses the **game
archive** digest from `release.json`, not the outer download's digest. The artifact
is retained for thirty days; source is retained on the proposal branch.

The workflow installed the pinned engine/templates, passed all Python and legacy
publisher tests, imported the source, ran all four native suites, exported the Web
release, started the exported pack, validated the archive, and uploaded the result.
The later validation-record commit changes documentation only.

Local clean-snapshot builds also passed. Their exported archive hashes differed
from the GitHub-produced archive, so this record does **not** claim bit-for-bit
reproducible Godot exports across runs. Packaging is deterministic for identical
input bytes on the same Python/zlib toolchain. The release process deliberately
reviews and promotes one exact produced ZIP, with its recorded hashes, rather
than rebuilding at promotion time. A later build must be treated as a new candidate.

The new workflows use verified pinned checkout v7.0.1, upload-artifact v7.0.2 and
download-artifact v8.0.2, all targeting Node 24. The successful run verifies the
actual GitHub-hosted runner combination. The original active publisher's action
pin remains untouched.

## Live HTTPS audit

Target: <https://miss-willows-wonder-world-vrhr.onrender.com/>.

The first fresh check at **7:47 PM EST on November 26** (00:47 UTC November 27)
matched all eleven hosted files. The final aggregate check at **8:07 PM EST**
(01:07 UTC November 27) matched **ten of eleven**. The exception was
`mobile/index.png`, which the CDN recompressed after caching:

| PNG property | Preserved original | Later edge response |
| --- | --- | --- |
| Bytes | 21,443 | 15,648 |
| SHA256 | `3cb4495c0b98dfbe4b663cbf2b6836473572339beb66d902367893162a70be0e` | `eaee5dc328278137fe5cffb004a3fb40cf88e192d89d44e5bdc92210fd2d5e00` |
| Decoded pixels | 800×600 RGBA | Identical RGBA pixels |

The response includes `cf-polished: ok, orig_size=21443`, consistent with
[Cloudflare's documented cache optimization](https://developers.cloudflare.com/images/polish/).
Root files, build manifest, JavaScript, WASM, PCK, both audio worklets and notices
match exactly. PCK delivery uses `binary/octet-stream`, which the verifier supports;
WASM must still be `application/wasm`.

**The strict full-site hash check currently fails on that PNG.** It is deliberately
not bypassed. The proposed workflow checks the existing live tree before changing
publication, so it would stop before a write until the hosting transformation is
resolved. The PNG-scoped header proposal is in `RELEASE_RUNBOOK.md` and has not
been applied. This observation does not indicate a changed game release or an
observed visual change to the PNG.

## Browser and device limits

A local Chromium smoke was prepared but could not execute: the installed launcher
points to a missing browser binary, and the official Playwright Chromium download
returned HTTP 403. Browser checks executed: **zero**; game requests by that smoke:
**zero**. No browser rendering or WebAssembly execution pass is claimed.

Physical iPhone/iPad Safari testing remains pending for the organized candidate.
Native tests, exported-pack startup and HTTPS byte checks are useful independent
evidence; they do not establish device performance, audio gestures or actual
Safari storage persistence. Follow `game/tests/MOBILE_DEVICE_CHECKLIST.txt` before
promoting a candidate.

## Independent review

Separate reviews checked source organization/save compatibility and the
release/provenance/promotion boundaries. Review found and corrected mandatory
audio-worklet coverage, normalized build-output protection, zero-exit Godot error
handling and Render's observed PCK MIME type. The remaining hosting PNG mismatch
and browser/device-test limits are explicitly recorded above.

No Render changes, production branch creation, tag creation, merge or live publish
was performed as part of this preparation.

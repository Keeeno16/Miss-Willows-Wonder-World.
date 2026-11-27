# Willow's Wonders — editable game

Open **`game/project.godot`** from this repository. This is the one working Godot
project. Keep that folder name for future releases; use Git history and release
manifests to identify versions. Build output belongs in the repository's ignored
`build/` directory.

This source was recovered from the saved **0.5.0 Foundation** handoff and prepared
as a review candidate. The published **0.4.3** archive and `mobile/` export remain
separate at repository root. Importing or editing this project does not publish it.
See `../docs/source-origin.json` for the exact archive hash and asset provenance.

## What is here

The existing garden, Miss Willow, three animal friends, original child model,
touch joystick and Run toggle are retained. The recovered foundation includes
Play/Continue, settings, twelve prototype questions and device-only progress.
The new source structure adds an explicit content catalog and stable selection
IDs. Only the existing garden and original child appearance are registered.
Additional playable worlds, a travel menu and a customization screen are future
work; those features are not implied by the folder names.

## Where to work

| Task | Location |
| --- | --- |
| Application session, movement and progress | `app/` |
| Garden scene, landscape, lighting and ambient details | `worlds/garden/` |
| Character scene and model together | `characters/<character>/` |
| Touch controls, menus and model viewer helpers | `ui/` |
| Shared articulated animation | `shared/visuals/` |
| Question records | `content/questions/` |
| World definitions and question-bank assignment | `content/worlds/` |
| Appearance presets and material overrides | `content/characters/` |
| Explicit registry of all available content | `content/catalog.json` |
| Teacher recordings and sound effects | `audio/` |
| Browser launcher template | `web/shell.html` |
| Native engine regression checks | `tests/` |
| Optional original model authoring tools | `tools/` |

`project.godot` → `application/config/version` is the game version authority.
In-game labels read that setting; the release builder substitutes it into the web
shell. Do not create another `VERSION.txt`, versioned project folder, or hardcoded
version label. The legacy `config/name` value is intentionally retained as the
native save-directory identity; the visible window title is set at runtime.

## Saves and content

The existing `user://willows_progress_v1.json` filename and schema 1 remain valid.
Old saves without content IDs load normally. New saves also record `world_id`,
`appearance_id` and the next `question_id`. A reordered bank can restore the next
question by ID. A removed world or appearance falls back to the configured default
without clearing stars. Device/browser storage is local and can be lost when site
data is cleared; it is not an account or cloud save.

All twelve questions remain marked `teacher_reviewed: false`. No teacher speech
has been supplied. `teacher_studio/Voice_Studio.html` is the existing local
recording helper; approved runtime clips go in `audio/teacher/`. Original reference
photos, consent documents and raw recordings do not belong in the public source
repository. `tools/` and `teacher_studio/` have `.gdignore` and are not exported.

## Check changes

Use the Godot version pinned in `../.deployment/toolchain.json`, with matching Web
export templates. From the repository root, run the documented release builder
for the complete isolated build/check process. For a quick native check, pass that
engine path as `GODOT` to `game/tests/run_checks.sh`, or pass the Windows console
executable to `game/tests/RUN_CHECKS.bat`.

The suites exercise gameplay/input, mobile layout, menu/save behavior, catalog
validation, legacy save compatibility and material isolation. These checks do
not establish physical iPhone/iPad Safari behavior. Use
`tests/MOBILE_DEVICE_CHECKLIST.txt` on the staged candidate before release approval.

See `../docs/SOURCE_LAYOUT.md` for content contracts and the next expansion steps.

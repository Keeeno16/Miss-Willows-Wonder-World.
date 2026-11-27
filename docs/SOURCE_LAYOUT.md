# Source organization proposal

## Status and source of truth

The canonical editable project is `game/project.godot`. It was imported from
`WillowsWonders_v0.5.0_Foundation_Source.zip`, SHA-256
`599fc91021759caeb11e278a6db6069468969c11e2c237a5172ca5c490b38401`.
This archive is a later **development candidate**, not the source proven to have
produced the live 0.4.3 export. The repository previously held the export and its
publisher, with no editable Godot project on `main`.

The saved 0.4.3 source archive was recovered for comparison. Its hash is recorded
in `source-origin.json`; its six model binaries, daylight resource and reward
sound match the corresponding 0.5.0 assets exactly. Original source archives
remain the historical records. Their old `CURRENT/`, `INCOMING/`, `ARCHIVE/`
placeholder folders, stale 0.4.2 lexical validator and copied historical reports
are not replicated in the active project.

This review does not publish 0.5.0. The original root ZIP, `mobile/` output,
`index.html`, `robots.txt`, `.deployment/publish_mobile.py` and active
`publish-mobile.yml` remain outside the editable source and unchanged.

## Folder contracts

| Path | Owns | Why |
| --- | --- | --- |
| `game/app/game.tscn` and `game.gd` | Application session, player movement, camera, menus and question flow | A single entry point loads content by ID. |
| `game/app/progress_store.gd` | Schema-1 save reading/writing | Saves do not depend on folder names or release numbers. |
| `game/worlds/garden/` | The existing world scene, landscape collision, garden GLB, light resource and ambient behavior | Garden-only decoration is no longer in the application controller. |
| `game/characters/<actor>/` | Each existing actor's scene and GLB | Models and their scene wrappers move together. |
| `game/characters/appearance.gd` | Appearance construction and safe material overrides | Color changes duplicate a character's material instead of changing a shared resource. |
| `game/shared/visuals/` | Shared actor animation | All character scenes reuse one animation script. |
| `game/ui/` | Touch input, reward icon and teacher model viewer | UI components remain separate from world content. |
| `game/content/catalog.json` | Explicit references to world, bank and appearance definitions | The same registry works in editor and exported PCK files. |
| `game/content/catalog.gd` | Content validation and default fallback | Invalid references/records fail before gameplay. |
| `game/content/questions/` | Authored question records | New questions do not require a new project or controller copy. |
| `game/content/worlds/` | Scene IDs, bounds, spawn, friends, mentor and question-bank assignment | Each world can select its content independently. |
| `game/content/characters/` | Appearance presets | Stable IDs can later be exposed through a customization menu. |
| `game/audio/` | Runtime sound effects and approved teacher clips | Raw authoring material stays outside the game. |
| `game/web/` | Browser launcher shell | Version substitution happens in an isolated build copy. |
| `game/tests/` | Native regression suites and device checklist | Tests check runtime behavior and content contracts. |
| `game/tools/` | Original optional asset authoring scripts | These tools write models to their owning feature folders and do not run during releases. |
| `game/teacher_studio/` | Existing local recording helper | `.gdignore` and export filters exclude this authoring UI. |
| `build/` at repository root | Generated imports, browser export and staged release files | Generated work never becomes another editable source tree. |

The six model files, reward WAV and daylight resource are preserved byte for byte.
GDScript UID files and original model/audio import UIDs and import options are
retained; importer resource/cache paths are updated for the new folder layout.
`source-origin.json` records the move map and hashes.

## Adding questions

Add a record to the appropriate bank in `game/content/questions/`, or add a bank
file and register its `res://content/questions/...json` path in `catalog.json`.
A bank has `schema: 1`, a unique `id`, and a nonempty `questions` array. Each
question needs these fields:

```json
{
  "id": "new_unique_question_id",
  "prompt": "Teacher-reviewed wording goes here.",
  "choices": ["first", "second", "third"],
  "correct": 0,
  "voice_key": "question_new_unique_question_id",
  "teacher_reviewed": false
}
```

The sample is a schema example, not an added lesson. IDs and voice keys use
lowercase letters, digits and underscores, with a maximum of 64 characters.
Question IDs are unique across all registered banks. The validator rejects empty
prompts, duplicate choices, a fractional/out-of-range answer index, unsafe voice
keys and duplicate IDs. It rejects the catalog as a whole rather than silently
skipping an invalid lesson.

Keep IDs unchanged when correcting wording or reordering a bank. Newly saved
progress records the next question ID as well as the old numeric cursor. All
12 recovered questions and their order/answer values remain unchanged and are
still marked `teacher_reviewed: false`. Audio content and instructional approval
remain separate work.

## Adding a world

A world needs an authored scene in `game/worlds/<id>/`, a definition in
`game/content/worlds/`, and an explicit entry in `catalog.json`. The definition
specifies:

- Unique `id`, display `title`, `schema: 1`, and `scene` resource path.
- An existing `question_bank` ID.
- A three-number `spawn`, finite bounds, and a recovery height.
- Direct-child friend node names and one `mentor` from that list.

The scene root is a `Node3D` whose script provides `setup(session)`. It owns its
landscape, NPC placement, lighting, signs and ambient details. The garden script
shows that contract using the existing authored assets. Each registered scene is
instantiated during validation to verify its root, setup method and declared
friend nodes. Missing banks, missing scenes, invalid bounds and out-of-bounds
spawns fail validation before gameplay.

The application reads the chosen world's definition for spawn, movement bounds,
friend interactions, mentor, quest counts and question bank. It restores a valid
saved world ID or uses `default_world`. This change supplies the registration and
load boundary; it does **not** add a travel menu or live scene-transition flow.
Those should be added as a separate gameplay change with tests for modal input,
old-scene cleanup, scene loading failures and per-world progress.

For now, `friends` keys retain the existing stable scene node names so schema-1
saves remain compatible. If future worlds need independent completion for the
same named character, introduce explicit actor/world progress IDs and a tested
save migration then; do not silently reinterpret old visited-friend records.

## Adding appearance options

The registry currently contains only `explorer_default`, using the unchanged
child scene and no overrides. A preset contains `schema: 1`, an `id`, `label`,
`scene`, and an explicit `material_overrides` array. A future color override has
this shape:

```json
{
  "node": "Model/Body/ExactMeshNode",
  "surface": 0,
  "color": "dda953"
}
```

That path is an example; inspect the actual authored model to choose the correct
mesh. Validation instantiates the preset and rejects missing nodes, invalid
surfaces, invalid colors or unsupported material types. Overrides duplicate
`StandardMaterial3D` resources before assigning color, preserving other
characters' appearance. A regression test constructs two instances and verifies
that recoloring one leaves the other unchanged.

Full-model variants can point to another compatible character scene. Animation
pivots such as `Body`, `Head`, `LeftLeg`, `RightLeg`, `LeftArm` and `RightArm` must
retain the contract expected by `shared/visuals/actor_life.gd`. Hair accessories,
slot visibility, unlock rules, selection UI and new art are not implemented by
this preparation. Introduce them through a focused character feature, using the
same stable preset IDs and regression tests.

## Save compatibility and version labels

The filename `user://willows_progress_v1.json`, schema `1`, existing counters,
settings and visited-friend keys are preserved. The original project
`config/name="Willow's Wonders - CURRENT"` is deliberately retained as the native
save-directory identity. It is **not** an instruction to create a `CURRENT`
folder. The visible window title is clean and includes the project version.

New optional `world_id`, `appearance_id` and `question_id` fields are written on
normal saves. Legacy saves without these fields remain readable. Missing world
or appearance IDs fall back to registered defaults while retaining rewards. A
valid next-question ID takes precedence over a stale positional cursor. Retired
question IDs fall back to the existing numeric cursor. Test-only saves use their
own filenames; the Linux suite also isolates XDG editor/data directories.

`application/config/version` in `game/project.godot` is the authoritative version.
Runtime UI reads it directly. The web shell uses `__WILLOW_VERSION__`, which the
release builder replaces in its isolated copy. The checked-in shell is a template,
not a prebuilt web page. This removes the recovered source's stale 0.4.3 character
viewer label and stale “progress not saved” HUD wording.

Godot documents that native `user://` paths depend on the project name and that
Web exports use IndexedDB. This pass retains the existing identity and does not
claim cross-device or cross-origin save portability:
https://docs.godotengine.org/en/4.6/tutorials/io/data_paths.html

## Verification and limits

The original gameplay, mobile and foundation suites are retained with resource
paths updated for the new structure. The content suite covers the new data/load
boundaries, material isolation, legacy saves, stable next-question IDs and safe
fallback for removed optional content. Release validation must also check that
the exported PCK contains the registered JSON files.

Use the engine pinned in `.deployment/toolchain.json` and matching templates.
The full release builder runs the suites in an isolated copy. For native source
checks, run `GODOT=/absolute/path/to/the/pinned/engine game/tests/run_checks.sh`.
See the repository's review/validation document for actual results from this
prepared change; the existence of a test file is not evidence it was run.

The proposed structure follows Godot's guidance to keep assets near their scenes
and use consistent lowercase names:
https://docs.godotengine.org/en/4.6/tutorials/best_practices/project_organization.html

Physical iPhone/iPad Safari checks remain a separate approval requirement before
replacing the working mobile playtest. The app controller still owns movement,
camera and much of the menu creation; further UI extraction can accompany the
travel/customization features when their behavior is specified.

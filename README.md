# Willow's Wonders

**Open `game/project.godot`.** This is the single editable Godot project for future work.
Keep this path when adding worlds, questions, menus and character options. Versions
belong in project metadata, Git history and release records.

## Review status

This branch prepares a reusable release system and imports the recovered **0.5.0
Foundation source** as a development candidate. The working **0.4.3 mobile build**,
its original ZIP, root redirect, robots file and active publisher are preserved
byte for byte. The proposed production workflow is an inactive example. Nothing
in this preparation switches Render, merges to `main`, or publishes the candidate.

Start with [the proposed changes](docs/RELEASE_REVIEW.md), then
[the release runbook](docs/RELEASE_RUNBOOK.md). See [validation evidence](docs/VALIDATION.md)
for what was actually checked and what remains for device testing.

## Where to work

| Need | Location |
| --- | --- |
| Open and edit the game | `game/project.godot` |
| Add a world and its scene/assets | `game/worlds/<world_id>/` and `game/content/worlds/` |
| Add or edit questions | `game/content/questions/` |
| Define character appearance choices | `game/content/characters/` |
| Register available content | `game/content/catalog.json` |
| Application flow, movement and saves | `game/app/` |
| Shared UI and touch controls | `game/ui/` |
| Build, validate and stage releases | `.deployment/` |
| Inspect preserved release metadata | `releases/0.4.3.json` |
| Generated candidates and logs | `build/` — ignored by Git |

[Source organization and content contracts](docs/SOURCE_LAYOUT.md) explain how these
parts connect. [Source provenance](docs/source-origin.json) records which saved
project was recovered and which assets were preserved.

## Build a candidate

Use **Godot 4.6.3** with the matching templates pinned in
`.deployment/toolchain.json`. The automated builder runs on Linux; the editor
project and native test runners also support the existing Windows workflow.

From a clean, committed checkout on Linux:

```bash
python3 .deployment/toolchain.py install --directory .toolchain/godot
python3 -m unittest discover -s tests -v
python3 .deployment/build_mobile.py --toolchain .toolchain/godot --output-dir build/candidate
```

The output contains the browser ZIP, its release manifest, a build report and test
logs. It does not publish anything. Use a new output directory for each build, or
explicitly remove an unwanted generated output before rebuilding.

The equivalent read-only GitHub workflow is **Check Willow mobile candidate**.
It calls the reusable builder and uploads a candidate artifact retained for 30 days.

## What the candidate contains

The existing garden, Miss Willow and animal friends, the original explorer, mobile
controls, Play/Continue, local saving, and the original twelve prototype questions.
The new catalog and scene organization provide places to add further worlds and
appearance choices. Travel and customization screens are future game features.

The version has one authority: `application/config/version` in `game/project.godot`.
The release builder derives labels, archive names and manifests from that value.
Keep the old project `config/name` storage identity unchanged until a deliberate
save migration is tested; the visible window title is handled separately.

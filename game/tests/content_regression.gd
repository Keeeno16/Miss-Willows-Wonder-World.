extends SceneTree
const Catalog = preload("res://content/catalog.gd")
const Appearance = preload("res://characters/appearance.gd")
const Store = preload("res://app/progress_store.gd")
var passed := 0
var failed := 0

func _initialize() -> void: call_deferred("run")

func check(value: bool, label: String) -> void:
	if value: passed += 1; print("PASS: " + label)
	else: failed += 1; push_error("FAIL: " + label)

func frames() -> void:
	for i in range(3): await process_frame

func run() -> void:
	var catalog := Catalog.new()
	check(catalog.load_catalog(), "All content definitions load in Godot")
	check(catalog.worlds.has("garden"), "Existing garden remains registered")
	check(catalog.question_banks.foundation.size() >= 12, "The foundation bank retains its questions")
	check(catalog.question_banks.foundation.all(func(q): return q.teacher_reviewed is bool), "All lesson review states are explicit")
	check(catalog.appearances.has("explorer_default"), "Original child appearance remains registered")
	check(catalog.world_or_default("retired_world").id == "garden", "Retired world selection falls back safely")
	check(catalog.appearance_or_default("retired_look").id == "explorer_default", "Retired appearance selection falls back safely")
	var question: Dictionary = catalog.question_banks.foundation[0].duplicate(true)
	var used_ids := {}; used_ids[question.id] = true
	check(not Catalog.question_error(question, used_ids).is_empty(), "Duplicate question IDs rejected")
	question.voice_key = "../private_recording"
	check(not Catalog.question_error(question, {}).is_empty(), "Narration traversal rejected")
	question = catalog.question_banks.foundation[0].duplicate(true); question.correct = 1.5
	check(not Catalog.question_error(question, {}).is_empty(), "Fractional answer index rejected")
	question = catalog.question_banks.foundation[0].duplicate(true); question.choices[1] = question.choices[0]
	check(not Catalog.question_error(question, {}).is_empty(), "Ambiguous duplicated choices rejected")
	var world_data: Dictionary = catalog.worlds.garden.duplicate(true)
	world_data.question_bank = "missing"
	check(not catalog.world_error(world_data).is_empty(), "World cannot refer to a missing question bank")
	world_data = catalog.worlds.garden.duplicate(true); world_data.spawn[0] = 999
	check(not catalog.world_error(world_data).is_empty(), "Spawn outside the world boundary rejected")
	world_data = catalog.worlds.garden.duplicate(true); world_data.scene = "res://worlds/../app/game.tscn"
	check(not catalog.world_error(world_data).is_empty(), "World path traversal rejected")
	world_data = catalog.worlds.garden.duplicate(true); world_data.friends.append("MissingFriend")
	check(not catalog.world_error(world_data).is_empty(), "Missing declared world character rejected before gameplay")
	for definition in catalog.worlds.values():
		var world_scene := load(str(definition.scene)).instantiate() as Node3D
		check(world_scene != null and world_scene.has_method("setup"), "Registered world implements the setup contract: " + str(definition.id))
		for friend in definition.friends:
			check(world_scene.get_node_or_null(NodePath(friend)) is Node3D, "Registered friend exists: " + friend)
		world_scene.free()
	for definition in catalog.appearances.values():
		var actor := Appearance.instantiate_preset(definition)
		check(actor != null, "Registered appearance can instantiate: " + str(definition.id))
		if actor != null: actor.free()
	var first := Appearance.instantiate_preset(catalog.appearances.explorer_default)
	check(first != null and first.find_child("LeftLeg", true, false) != null, "Default appearance keeps original articulated model")
	var meshes := first.find_children("*", "MeshInstance3D", true, false)
	var target := meshes[0] as MeshInstance3D
	var original := target.get_active_material(0) as StandardMaterial3D
	var original_color := original.albedo_color
	var changed: Dictionary = catalog.appearances.explorer_default.duplicate(true)
	changed.material_overrides = [{"node": str(first.get_path_to(target)), "surface": 0, "color": "ff0000"}]
	check(Catalog.appearance_error(changed).is_empty(), "Valid material override definition accepted")
	var second := Appearance.instantiate_preset(changed)
	var second_mesh := second.get_node(NodePath(changed.material_overrides[0].node)) as MeshInstance3D
	check(second_mesh.get_active_material(0).albedo_color == Color("ff0000"), "Preset changes only the selected material surface")
	check(target.get_active_material(0).albedo_color == original_color, "Customization does not mutate shared character material")
	changed.material_overrides[0].node = "MissingMesh"
	check(not Catalog.appearance_error(changed).is_empty(), "Catalog rejects an unusable cosmetic before gameplay")
	check(Appearance.instantiate_preset(changed) == null, "Missing customization target fails without a partial character")
	first.free(); second.free()
	check(str(ProjectSettings.get_setting("application/config/name")) == "Willow's Wonders - CURRENT", "Legacy native save-directory identity preserved")
	check(Store.save_path == "user://willows_progress_v1.json", "Player save filename preserved")
	Store.save_path = "user://test_content_structure.json"
	var legacy := {"schema": 1, "started": true, "stars": 4, "question": 5, "friends": {"Bunny": true}, "narration": true, "reduced_motion": false, "ambience": true}
	check(Store.write_save(legacy) and Store.read_save().stars == 4, "Schema-1 progress without new fields remains readable")
	root.size = Vector2i(1180, 820)
	var game = load("res://app/game.tscn").instantiate(); root.add_child(game); await frames()
	check(game.stars == 4 and game.active_question == 5 and game.friend_visited.has("Bunny"), "Legacy progress survives source reorganization")
	game._save_progress()
	check(Store.read_save().question_id == catalog.question_banks.foundation[5].id and Store.read_save().world_id == "garden", "Next question and world are saved with stable IDs")
	game.queue_free(); await frames()
	var saved := Store.read_save(); saved.question = 0; saved.world_id = "retired_world"; saved.appearance_id = "retired_look"
	Store.write_save(saved)
	game = load("res://app/game.tscn").instantiate(); root.add_child(game); await frames()
	check(game.active_question == 5, "Stable question ID wins over a stale positional cursor")
	check(game.stars == 4 and game.world_definition.id == "garden" and game.appearance_definition.id == "explorer_default", "Missing optional content preserves rewards and restores defaults")
	game.queue_free(); await frames()
	DirAccess.remove_absolute(Store.save_path)
	print("CONTENT RESULT: %d passed; %d failed" % [passed, failed])
	quit(1 if failed else 0)

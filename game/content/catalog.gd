extends RefCounted
## Explicit content registries work in the editor and in exported PCKs.
## Loading fails as a whole: malformed content cannot silently shrink a lesson.
var worlds: Dictionary = {}
var question_banks: Dictionary = {}
var appearances: Dictionary = {}
var errors: Array[String] = []
var default_world: String = ""
var default_appearance: String = ""

static func valid_id(value: Variant) -> bool:
	if not value is String or value.is_empty() or value.length() > 64: return false
	for character in value:
		if not character in "abcdefghijklmnopqrstuvwxyz0123456789_": return false
	return true

static func valid_resource_path(value: Variant, extension: String) -> bool:
	return value is String and value.begins_with("res://") and value.ends_with(extension) and not ".." in value and not "\\" in value and not "\n" in value

static func finite_number(value: Variant) -> bool:
	return (value is float or value is int) and is_finite(float(value))

static func valid_vector(value: Variant) -> bool:
	return value is Array and value.size() == 3 and value.all(finite_number)

static func question_error(entry: Variant, ids: Dictionary) -> String:
	if not entry is Dictionary: return "Question must be an object"
	if not valid_id(entry.get("id")) or ids.has(entry.id): return "Question ID is invalid or duplicated"
	if not entry.get("prompt") is String or entry.prompt.strip_edges().is_empty(): return "Question prompt is empty"
	if not valid_id(entry.get("voice_key")): return "Narration key is unsafe"
	if not entry.get("teacher_reviewed") is bool: return "Teacher-review status must be explicit"
	if not entry.get("choices") is Array or entry.choices.size() != 3: return "Question needs three choices"
	if not entry.choices.all(func(value): return value is String and not value.strip_edges().is_empty()): return "Choice is empty"
	if entry.choices[0] == entry.choices[1] or entry.choices[1] == entry.choices[2] or entry.choices[0] == entry.choices[2]: return "Choices must be distinct"
	if not finite_number(entry.get("correct")) or entry.correct < 0 or entry.correct > 2 or floor(entry.correct) != entry.correct: return "Answer index is invalid"
	return ""

func _read_json(path: Variant) -> Variant:
	if not valid_resource_path(path, ".json") or not FileAccess.file_exists(path):
		errors.append("Missing or unsafe JSON resource: " + str(path)); return null
	var file := FileAccess.open(path, FileAccess.READ)
	if file == null or file.get_length() > 1024 * 1024:
		errors.append("Unreadable or oversized content: " + str(path)); return null
	var parser := JSON.new()
	if parser.parse(file.get_as_text()) != OK:
		errors.append("Invalid JSON: " + str(path)); return null
	return parser.data

func _records(paths: Variant) -> Array:
	var result: Array = []
	if not paths is Array or paths.is_empty():
		errors.append("A content registry must be a nonempty array"); return result
	var seen := {}
	for path in paths:
		if not path is String or seen.has(path):
			errors.append("Repeated or invalid content path"); continue
		seen[path] = true
		var record = _read_json(path)
		if not record is Dictionary or record.get("schema") != 1 or not valid_id(record.get("id")):
			errors.append("Content definition needs schema 1 and a stable ID: " + str(path)); continue
		result.append(record)
	return result

func load_catalog(path: String = "res://content/catalog.json") -> bool:
	worlds.clear(); question_banks.clear(); appearances.clear(); errors.clear()
	var manifest = _read_json(path)
	if not manifest is Dictionary or manifest.get("schema") != 1:
		errors.append("Invalid catalog schema"); return false
	var question_ids := {}
	for bank in _records(manifest.get("question_banks")):
		if question_banks.has(bank.id) or not bank.get("questions") is Array or bank.questions.is_empty():
			errors.append("Empty or duplicate question bank: " + str(bank.id)); continue
		for question in bank.questions:
			var issue := question_error(question, question_ids)
			if not issue.is_empty(): errors.append(str(bank.id) + ": " + issue)
			elif question is Dictionary: question_ids[question.id] = true
		question_banks[bank.id] = bank.questions
	for world in _records(manifest.get("worlds")):
		var issue := world_error(world)
		if worlds.has(world.id): issue = "Duplicate world ID"
		if not issue.is_empty(): errors.append(str(world.id) + ": " + issue)
		else: worlds[world.id] = world
	for appearance in _records(manifest.get("appearances")):
		var issue := appearance_error(appearance)
		if appearances.has(appearance.id): issue = "Duplicate appearance ID"
		if not issue.is_empty(): errors.append(str(appearance.id) + ": " + issue)
		else: appearances[appearance.id] = appearance
	default_world = str(manifest.get("default_world", ""))
	default_appearance = str(manifest.get("default_appearance", ""))
	if not worlds.has(default_world): errors.append("Default world does not exist")
	if not appearances.has(default_appearance): errors.append("Default appearance does not exist")
	return errors.is_empty()

func world_error(world: Dictionary) -> String:
	if not world.get("title") is String or world.title.is_empty(): return "World title is empty"
	if not valid_resource_path(world.get("scene"), ".tscn") or not ResourceLoader.exists(world.scene, "PackedScene"): return "World scene is missing"
	if not question_banks.has(world.get("question_bank")): return "Question bank does not exist"
	if not valid_vector(world.get("spawn")): return "Spawn must contain three finite numbers"
	var bounds = world.get("bounds")
	if not bounds is Dictionary: return "World bounds are missing"
	for key in ["x_limit", "min_z", "max_z", "respawn_y"]:
		if not finite_number(bounds.get(key)): return "World bounds must be finite"
	if bounds.x_limit <= 0 or bounds.min_z >= bounds.max_z: return "World bounds are inverted"
	if abs(world.spawn[0]) > bounds.x_limit or world.spawn[2] < bounds.min_z or world.spawn[2] > bounds.max_z or world.spawn[1] < bounds.respawn_y: return "Spawn lies outside the safe world bounds"
	if not world.get("friends") is Array or world.friends.is_empty(): return "World friends are missing"
	if not world.get("mentor") is String or not world.mentor in world.friends: return "World mentor must be one of its friends"
	var names := {}
	for friend in world.friends:
		if not friend is String or friend.is_empty() or "/" in friend or ":" in friend or friend in [".", ".."] or names.has(friend): return "Friend node name is unsafe or duplicated"
		names[friend] = true
	var instance = load(str(world.scene)).instantiate()
	if not instance is Node3D or not instance.has_method("setup"):
		instance.free(); return "World must be a Node3D with setup(session)"
	for friend in world.friends:
		if not instance.get_node_or_null(NodePath(friend)) is Node3D:
			instance.free(); return "Declared friend does not exist in the world scene"
	instance.free()
	return ""

static func appearance_error(appearance: Dictionary) -> String:
	if not appearance.get("label") is String or appearance.label.is_empty(): return "Appearance label is empty"
	if not valid_resource_path(appearance.get("scene"), ".tscn") or not ResourceLoader.exists(appearance.scene, "PackedScene"): return "Appearance scene is missing"
	if not appearance.get("material_overrides") is Array: return "Material overrides must be explicit"
	var slots := {}
	for override in appearance.material_overrides:
		if not override is Dictionary: return "Material override must be an object"
		if not override.get("node") is String or override.node.is_empty() or override.node.begins_with("/") or ".." in override.node or ":" in override.node: return "Material node path is unsafe"
		if not finite_number(override.get("surface")) or override.surface < 0 or floor(override.surface) != override.surface: return "Material surface is invalid"
		if not override.get("color") is String or not Color.html_is_valid(override.color): return "Material color is invalid"
		var slot: String = override.node + ":" + str(int(override.surface))
		if slots.has(slot): return "Material slot is duplicated"
		slots[slot] = true
	var actor = preload("res://characters/appearance.gd").instantiate_preset(appearance)
	if actor == null: return "Appearance model or material target cannot be instantiated"
	actor.free()
	return ""

func world_or_default(id: Variant) -> Dictionary:
	return worlds.get(id, worlds[default_world])

func appearance_or_default(id: Variant) -> Dictionary:
	return appearances.get(id, appearances[default_appearance])

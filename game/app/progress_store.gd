extends RefCounted
# Local device-only save. No accounts, names, network calls or student data.
static var save_path := "user://willows_progress_v1.json"
static func read_save() -> Dictionary:
	if not FileAccess.file_exists(save_path): return {}
	if FileAccess.get_file_as_string(save_path).length() > 8192: return {}
	var parser := JSON.new()
	if parser.parse(FileAccess.get_file_as_string(save_path)) != OK: return {}
	var value = parser.data
	if not value is Dictionary or value.get("schema") != 1: return {}
	for key in ["stars", "question"]:
		if not (value.get(key) is float or value.get(key) is int): return {}
		if not is_finite(float(value[key])) or value[key] < 0 or value[key] > 1000000 or floor(value[key]) != value[key]: return {}
	for key in ["started", "narration", "reduced_motion", "ambience"]:
		if not value.get(key) is bool: return {}
	if not value.get("friends") is Dictionary or value.friends.size() > 128: return {}
	for friend in value.friends:
		if not friend is String or friend.is_empty() or friend.length() > 64 or not value.friends[friend] is bool: return {}
	for key in ["world_id", "appearance_id", "question_id"]:
		if value.has(key) and not preload("res://content/catalog.gd").valid_id(value[key]): return {}
	return value
static func write_save(value: Dictionary) -> bool:
	var file := FileAccess.open(save_path + ".tmp", FileAccess.WRITE)
	if file == null: return false
	file.store_string(JSON.stringify(value))
	file.flush()
	var ok := file.get_error() == OK
	file.close()
	if not ok: return false
	return DirAccess.rename_absolute(save_path + ".tmp", save_path) == OK

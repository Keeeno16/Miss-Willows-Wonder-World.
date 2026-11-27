extends SceneTree
var passed := 0
var failed := 0
const Store = preload("res://app/progress_store.gd")
func _initialize() -> void: call_deferred("run")
func check(value: bool, label: String) -> void:
	if value: passed += 1; print("PASS: " + label)
	else: failed += 1; push_error("FAIL: " + label)
func frames() -> void:
	for i in range(5): await process_frame
func make_world():
	var world = load("res://app/game.tscn").instantiate()
	root.add_child(world)
	return world
func run() -> void:
	Store.save_path = "user://test_foundation_050.json"
	DirAccess.remove_absolute(Store.save_path)
	root.size = Vector2i(844, 390)
	var w = make_world()
	await frames()
	check(w.opening_panel.visible and w._modal_is_open(), "Opening menu blocks gameplay")
	check(w.continue_button.disabled, "No Continue without progress")
	check(w.mobile_controls.enabled == false, "Joystick disabled on opening screen")
	check(root.get_visible_rect().encloses(w.opening_panel.get_global_rect()), "Opening menu fits phone landscape")
	check(w.questions.size() >= 12, "The foundation bank retains its questions")
	check(w.questions.all(func(q): return q.teacher_reviewed is bool), "Every lesson has explicit teacher-review status")
	check(w.star_label.text == "0", "Reward count has no unsupported star glyph")
	check(w._voice_path("../../anything").is_empty(), "Unrecognized narration key rejected")
	w._show_help()
	await frames()
	check(w.help_panel.visible and not w.opening_panel.visible, "Settings opens without stacked menu")
	w._toggle_narration()
	w._toggle_stillness()
	w._close_help()
	await frames()
	check(w.opening_panel.visible and w._modal_is_open(), "Settings back returns to opening")
	check(not w.has_saved_progress, "Settings-only save does not enable Continue")
	w.queue_free(); await frames()
	w = make_world(); await frames()
	check(not w.narration_enabled and w.reduced_motion, "Pre-play settings survive reload")
	check(w.continue_button.disabled, "Settings-only reload still disables Continue")
	w._begin_play()
	check(not w._modal_is_open() and w.mobile_controls.enabled, "Play enables exploration")
	w.current_near = w.interactables[0]
	w._show_question()
	var serial: int = w.question_serial
	w._answer(false, serial)
	check(w.stars == 0 and w.question_panel.visible, "Wrong answer keeps question and no reward")
	w._answer(true, serial); w._answer(true, serial)
	check(w.stars == 1 and w.active_question == 1, "Repeated correct event rewards once")
	check(Store.read_save().stars == 1, "Correct answer persisted immediately")
	w._show_opening_menu(); await frames()
	check(not w.continue_button.disabled, "Continue enabled after play")
	w._begin_play(); w._begin_play()
	check(w.stars == 1 and w.active_question == 1, "Repeated Play preserves progress")
	w.queue_free(); await frames()
	w = make_world(); await frames()
	check(w.stars == 1 and w.active_question == 1, "Fresh world restores stars and question cursor")
	check(w.friend_visited.size() == 1, "Friend visits restored")
	check(w.opening_panel.visible, "Reload returns to menu, not automatic movement")
	w._begin_play()
	for i in range(w.questions.size()):
		w.active_question = i
		w.current_near = w.interactables[0]
		w._show_question()
		check(w.question_panel.visible and w.answer_box.get_child_count() == 3, "Question %d builds three choices" % (i+1))
		w._close_question()
	w.active_question = w.questions.size(); w._show_question()
	check(w.answer_box.get_child(0).text == w.questions[0].choices[0], "Question bank cycles safely")
	w._close_question(); w._show_opening_menu()
	root.size = Vector2i(390,844); await frames(); w._layout_panels()
	w._begin_play()
	check(w.opening_panel.visible and w._modal_is_open(), "Portrait Play cannot start movement")
	root.size = Vector2i(1180,820); await frames(); w._layout_panels(); await frames()
	check(root.get_visible_rect().encloses(w.opening_panel.get_global_rect()), "Opening menu fits iPad")
	w.queue_free(); await frames()
	var f := FileAccess.open(Store.save_path, FileAccess.WRITE); f.store_string("not json"); f.close()
	check(Store.read_save().is_empty(), "Corrupt save rejected")
	w = make_world(); await frames()
	check(w.stars == 0 and w.continue_button.disabled, "Corrupt save starts safe without crash")
	w.queue_free(); await frames()
	var valid := {"schema":1,"started":true,"stars":0,"question":0,"friends":{},"narration":true,"reduced_motion":false,"ambience":true}
	check(Store.write_save(valid), "Atomic local save succeeds")
	check(not Store.read_save().is_empty(), "Valid save roundtrip")
	for bad in [-1, 1.5, "3", 1000001]:
		var data = valid.duplicate(true); data.stars = bad
		Store.write_save(data)
		check(Store.read_save().is_empty(), "Malformed counter rejected: " + str(bad))
	valid.schema = 99; Store.write_save(valid)
	check(Store.read_save().is_empty(), "Unknown save schema rejected")
	print("FOUNDATION RESULT: %d passed; %d failed" % [passed, failed])
	quit(1 if failed else 0)

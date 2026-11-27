extends SceneTree

var passed := 0
var failed := 0

func _initialize() -> void:
	call_deferred("_run")

func _check(condition: bool, description: String) -> void:
	if condition:
		passed += 1
		print("PASS: " + description)
	else:
		failed += 1
		push_error("FAIL: " + description)

func _key(key: Key, pressed: bool) -> void:
	var event := InputEventKey.new()
	event.keycode = key
	event.pressed = pressed
	Input.parse_input_event(event)
	Input.flush_buffered_events()

func _find_button(node: Node, text: String) -> Button:
	if node is Button and node.text == text:
		return node
	for child in node.get_children():
		var match_button := _find_button(child, text)
		if match_button != null:
			return match_button
	return null

func _choice_texts(world) -> Array[String]:
	var texts: Array[String] = []
	for button in world.answer_box.get_children():
		texts.append(button.text)
	return texts

func _run() -> void:
	var store = preload("res://app/progress_store.gd")
	store.save_path = "user://test_regression_050.json"
	DirAccess.remove_absolute(store.save_path)
	root.size = Vector2i(1280, 720)
	var world = load("res://app/game.tscn").instantiate()
	root.add_child(world)
	world._begin_play()
	# Drive targeted physics steps explicitly; UI layout still receives frames.
	world.set_physics_process(false)
	await process_frame
	await physics_frame
	_check(not str(ProjectSettings.get_setting("application/config/version")).is_empty(), "Release version is available from project settings")

	# Actual engine checks for the in-world character inspection overlay.
	var teacher: Node3D = world.current_world.get_node("Miss Willow")
	_check(teacher.find_child("Glasses", true, false) != null, "Miss Willow has gold cat-eye glasses geometry")
	_check(teacher.find_child("Twists", true, false) != null, "Miss Willow has shoulder-length twist geometry")
	_check(teacher.find_child("Satchel", true, false) != null, "Miss Willow has the reference-inspired satchel")
	var saved_position: Vector3 = world.player.position
	var saved_stars: int = world.stars
	var saved_question: int = world.active_question
	world._open_character_viewer()
	_check(world.character_viewer.visible and world._modal_is_open(), "F2 inspection opens as a movement-blocking modal")
	var viewer = world.character_viewer
	_check(viewer.preview_viewport.own_world_3d, "Inspection has an isolated 3D world")
	_check(viewer.preview_viewport.render_target_update_mode == SubViewport.UPDATE_ALWAYS, "Open inspection renders its model")
	_key(KEY_W, true)
	_key(KEY_SHIFT, true)
	world._physics_process(1.0 / 60.0)
	_check(is_equal_approx(world.player.position.x, saved_position.x) and is_equal_approx(world.player.position.z, saved_position.z), "Inspection blocks W plus Shift")
	viewer._turn(PI / 6.0)
	_check(is_equal_approx(viewer.actor.rotation.y, PI / 6.0), "Turntable rotates actual actor")
	viewer._toggle_zoom()
	_check(viewer.close_up and viewer.view_camera.position.z < 3.0, "Close-up camera moves toward the face")
	viewer._toggle_pose()
	_check(not viewer.actor.is_processing(), "Pause pose stops actor animation")
	viewer.close_view()
	_key(KEY_W, false)
	_key(KEY_SHIFT, false)
	world._movement_speed(false, false)
	_check(not world.character_viewer.visible and not world._modal_is_open(), "Closing inspection returns to exploration")
	_check(viewer.preview_viewport.render_target_update_mode == SubViewport.UPDATE_DISABLED, "Hidden inspection stops its render updates")
	_check(world.stars == saved_stars and world.active_question == saved_question, "Inspection preserves lesson progress and stars")
	world._open_character_viewer()
	_check(is_equal_approx(viewer.actor.rotation.y, 0.0) and not viewer.close_up, "Reopening inspection resets its framing")
	viewer.close_view()

	# Source-level configuration and Shift behavior. These require the real engine.
	_check(InputMap.has_action("run"), "Run action is registered")
	var shift_binding := InputEventKey.new()
	shift_binding.keycode = KEY_SHIFT
	_check(InputMap.action_has_event("run", shift_binding), "Run action includes Shift")
	_check(is_equal_approx(world._movement_speed(true, false), world.WALK_SPEED), "No Shift chooses walking")
	_key(KEY_SHIFT, true)
	_check(world._run_is_pressed(), "Shift key event activates the run action")
	_check(is_equal_approx(world._movement_speed(true, false), world.RUN_SPEED) and world.run_active,
		"Holding Shift while moving chooses 7.0-unit running")
	_check(is_equal_approx(world._movement_speed(false, false), world.WALK_SPEED) and not world.run_active,
		"Shift alone does not activate running")
	_check(is_equal_approx(world._movement_speed(true, true), world.WALK_SPEED) and not world.run_active,
		"Movement lock blocks running")
	world._reset_movement()
	_check(not world.run_active and world.sprint_blocked_until_release, "Reset clears running and gates a held Shift")
	_check(is_equal_approx(world._movement_speed(true, false), world.WALK_SPEED),
		"Holding Shift through a reset cannot automatically restart sprinting")
	_key(KEY_SHIFT, false)
	world._movement_speed(false, false)
	_check(not world.sprint_blocked_until_release, "Releasing Shift clears the sprint gate")
	_key(KEY_SHIFT, true)
	_check(is_equal_approx(world._movement_speed(true, false), world.RUN_SPEED), "Pressing Shift again restores sprinting")
	world.notification(Node.NOTIFICATION_WM_WINDOW_FOCUS_OUT)
	_check(not world.run_active, "Losing focus clears running immediately")
	_key(KEY_SHIFT, false)
	world.notification(Node.NOTIFICATION_WM_WINDOW_FOCUS_IN)
	world._movement_speed(false, false)
	world._show_help()
	_key(KEY_SHIFT, true)
	_key(KEY_W, true)
	var locked_for_help: Vector3 = world.player.position
	world._physics_process(1.0 / 60.0)
	_check(not world.run_active and is_equal_approx(world.player.position.x, locked_for_help.x)
		and is_equal_approx(world.player.position.z, locked_for_help.z), "Help blocks Shift plus movement")
	_key(KEY_SHIFT, false)
	_key(KEY_W, false)
	world._close_help()
	var daylight = world.current_world.get_node("GardenDaylight").environment
	_check(daylight.ambient_light_source == Environment.AMBIENT_SOURCE_COLOR,
		"Ambient illumination uses the explicit fill color")
	_check(is_equal_approx(daylight.ambient_light_energy, 0.30), "Ambient energy is 0.30")
	_check(daylight.reflected_light_source == Environment.REFLECTION_SOURCE_DISABLED,
		"Sky reflections cannot wash out the matte garden")
	_check(daylight.tonemap_mode == Environment.TONE_MAPPER_LINEAR and is_equal_approx(daylight.tonemap_exposure, 1.0),
		"Conservative SDR lighting uses explicit linear mapping and unit exposure")
	_check(is_equal_approx(world.current_world.get_node("WarmAfternoon").light_energy, 0.78), "Sun energy is 0.78")
	_check(not daylight.glow_enabled and not daylight.fog_enabled, "No bright glow or fog veil")
	_check(world.current_world.has_node("Garden/Landscape"), "Authored garden is included in the main scene")
	_check(world.interactables.size() == 4, "Miss Willow and three animal friends are available")
	var willow = world.current_world.get_node("Miss Willow")
	_check(willow.find_child("Head", true, false) != null, "Teacher has a modeled head pivot")
	_check(willow.find_child("RightArm", true, false) != null, "Teacher has an articulated waving arm")
	_check(world.visual.find_child("LeftLeg", true, false) != null, "Child has articulated walking legs")
	_check(world._voice_path("invalid_key").is_empty(), "Unknown narration keys are rejected")
	world._play_narration("question_m")
	_check(is_instance_valid(world.narration_player), "Missing optional narration does not remove the audio player")
	world._toggle_stillness()
	_check(world.reduced_motion and willow.reduced_motion, "Motion preference propagates to actors")
	world._toggle_stillness()
	world._show_help()
	_check(world.help_panel.visible and world.modal_scrim.visible, "Help opens with a modal backdrop")
	world._set_touch_motion(Vector2.RIGHT)
	_check(world.touch_motion == Vector2.ZERO, "Help blocks touch movement")
	world._close_help()
	_check(not world.help_panel.visible and not world.modal_scrim.visible, "Help closes cleanly")
	world.player.position = Vector3(-3, 0.1, -2)
	world.player.velocity = Vector3(4, 0, -3)
	world.touch_motion = Vector2.RIGHT
	world._interact()
	_check(world.question_panel.visible, "Nearby interaction opens a question")
	_check(world.player.velocity.x == 0.0 and world.player.velocity.z == 0.0,
		"Opening a question stops horizontal drift immediately")
	_check(world.touch_motion == Vector2.ZERO, "Opening a question clears held touch input")

	var original_prompt: String = world.question_text.text
	var original_choices := _choice_texts(world)
	world.answer_box.get_child(1).pressed.emit()
	_check(world.question_panel.visible and world.question_text.text == original_prompt,
		"A wrong answer keeps the question visible and unchanged")
	_check(_choice_texts(world) == original_choices and world.stars == 0 and world.active_question == 0,
		"A wrong answer keeps choices, score, and lesson position")
	_check(world.question_feedback.visible and not world.question_feedback.text.is_empty(),
		"A wrong answer adds separate feedback")
	# Allow container layout to settle with the additional feedback line visible.
	await process_frame
	await process_frame
	var panel_rect: Rect2 = world.question_panel.get_global_rect()
	var panel_contents_fit := panel_rect.encloses(world.question_text.get_global_rect()) \
		and panel_rect.encloses(world.question_feedback.get_global_rect()) \
		and panel_rect.encloses(world.answer_box.get_global_rect()) \
		and panel_rect.encloses(_find_button(world, "Return to exploring").get_global_rect())
	_check(panel_contents_fit, "Question, feedback, choices, and return button fit inside the panel")
	_check(world.get_viewport().get_visible_rect().encloses(panel_rect),
		"Question panel stays inside the configured 1280x720 viewport")
	print("LAYOUT: viewport=%s panel=%s" % [world.get_viewport().get_visible_rect(), panel_rect])

	var right_button := _find_button(world, "▶")
	right_button.button_down.emit()
	_check(world.touch_motion == Vector2.ZERO, "Touch movement remains blocked during a question")
	_key(KEY_W, true)
	var locked_position: Vector3 = world.player.position
	world._physics_process(1.0 / 60.0)
	_key(KEY_W, false)
	_check(is_equal_approx(world.player.position.x, locked_position.x) \
		and is_equal_approx(world.player.position.z, locked_position.z),
		"Keyboard movement cannot move the player while the question is open")

	var first_correct_button: Button = world.answer_box.get_child(0)
	first_correct_button.pressed.emit()
	first_correct_button.pressed.emit()
	_check(world.stars == 1 and world.active_question == 1 and not world.question_panel.visible,
		"Repeated correct-answer signals award exactly one star and advance once")
	world._interact()
	first_correct_button.pressed.emit()
	_check(world.stars == 1 and world.active_question == 1 and world.question_panel.visible,
		"A stale button from the previous question cannot answer the new question")
	world.answer_box.get_child(1).pressed.emit()
	_check(world.stars == 2 and world.active_question == 2,
		"The next question still accepts its own correct answer")

	right_button.button_down.emit()
	_check(world.touch_motion == Vector2.RIGHT, "Touch movement resumes during exploration")
	world.notification(Node.NOTIFICATION_WM_WINDOW_FOCUS_OUT)
	_check(world.touch_motion == Vector2.ZERO and not world.has_window_focus,
		"Losing focus clears touch input and locks movement")
	right_button.button_down.emit()
	_check(world.touch_motion == Vector2.ZERO, "Unfocused touch events cannot leave a held direction")
	world.notification(Node.NOTIFICATION_WM_WINDOW_FOCUS_IN)
	_check(world.has_window_focus and world.touch_motion == Vector2.ZERO,
		"Regaining focus starts with neutral touch input")
	world._interact()
	world.touch_motion = Vector2.LEFT
	_find_button(world, "Return to exploring").pressed.emit()
	_check(not world.question_panel.visible and world.touch_motion == Vector2.ZERO,
		"Returning to exploration clears touch input")

	world.player.position = Vector3(world.world_limit - 0.02, 0.1, 7)
	world.player.velocity = Vector3(4.3, 0, 0)
	_key(KEY_D, true)
	for step in range(8):
		world._physics_process(1.0 / 60.0)
		await physics_frame
	_key(KEY_D, false)
	_check(world.player.position.x <= world.world_limit and world.player.velocity.x == 0.0,
		"Walking at the world edge stays on the floor boundary")
	world.player.position = Vector3(-100, 1, 100)
	world._keep_player_in_world()
	_check(world.player.position.x == -world.world_limit and world.player.position.z == world.max_z,
		"Both world axes recover an out-of-bounds position")
	world.player.position = Vector3(3, world.respawn_y - 1, 3)
	world.player.velocity = Vector3(3, -20, 2)
	world.touch_motion = Vector2.DOWN
	world._keep_player_in_world()
	_check(world.player.position == world.spawn_position and world.player.velocity == Vector3.ZERO \
		and world.touch_motion == Vector2.ZERO, "A fall respawns the player with neutral movement")

	# Physical run/walk test in an open part of the central path.
	world.player.position = Vector3(0, 0.05, 7)
	world._reset_movement()
	_key(KEY_W, true)
	for step in range(45):
		world._physics_process(1.0 / 60.0)
		await physics_frame
	var walk_measured: float = Vector2(world.player.velocity.x, world.player.velocity.z).length()
	_check(absf(walk_measured - world.WALK_SPEED) < 0.15, "Walking accelerates to 4.3 units per second")
	_key(KEY_SHIFT, true)
	for step in range(22):
		world._physics_process(1.0 / 60.0)
		await physics_frame
	var run_measured: float = Vector2(world.player.velocity.x, world.player.velocity.z).length()
	_check(run_measured > walk_measured + 1.5 and run_measured <= world.RUN_SPEED + 0.01,
		"Shift actually changes physics speed, not only a variable")
	_check(world.visual.motion_speed > 1.0 and world.visual.motion_amount <= 1.0,
		"Running speeds the animation without oversized limb swings")
	_key(KEY_SHIFT, false)
	for step in range(15):
		world._physics_process(1.0 / 60.0)
		await physics_frame
	_check(Vector2(world.player.velocity.x, world.player.velocity.z).length() <= world.WALK_SPEED + 0.15,
		"Releasing Shift returns to walking speed")
	_key(KEY_W, false)
	world._reset_movement()
	world._respawn_player()

	var far := Node3D.new()
	far.name = "Farther Friend"
	world.add_child(far)
	far.position = world.player.position + Vector3(2.5, 0, 0)
	var near := Node3D.new()
	near.name = "Nearest Friend"
	world.add_child(near)
	near.position = world.player.position + Vector3(0.5, 0, 0)
	world.interactables.assign([far, near])
	world.current_near = far
	world._interact()
	_check(world.current_near == near and world.question_text.text.begins_with("Nearest Friend"),
		"Interaction selects the closest friend even when the hint or list order points elsewhere")
	world._close_question()
	near.free()
	_check(world._find_nearest_interactable() == far, "Removed interactables are skipped safely")
	far.position = world.player.position + Vector3(10, 0, 0)
	world._interact()
	_check(not world.question_panel.visible, "An out-of-range interaction cannot open a question")

	world.sfx_player.stop()
	world.sfx_player.stream = null
	await create_timer(0.1).timeout
	world.queue_free()
	await process_frame
	print("REGRESSION RESULT: %d passed; %d failed" % [passed, failed])
	quit.call_deferred(1 if failed else 0)

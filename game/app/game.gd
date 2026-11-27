extends Node3D

# Application session: movement, questions, menus and saved progress.
# World content and appearance are selected by stable IDs from content/catalog.json.
const WALK_SPEED := 4.3
const RUN_SPEED := 7.0
const RUN_ACCEL := 14.0
const BRAKE_ACCEL := 20.0
const ACCEL := 9.0
const TURN_SPEED := 9.0
var spawn_position := Vector3.ZERO
# Stay inside the fenced garden; recover falls without losing this session's stars.
var world_limit: float
var min_z: float
var max_z: float
var respawn_y: float
const INTERACTION_DISTANCE := 3.4
var player: CharacterBody3D
var visual: Node3D
var camera: Camera3D
var camera_target := Vector3.ZERO
var run_active := false
var sprint_blocked_until_release := false
var motion := Vector2.ZERO
var touch_motion := Vector2.ZERO
var touch_run := false
var mobile_mode := false
var mobile_controls: Control
var mobile_portrait := false
var rotate_panel: PanelContainer
var compact_header: PanelContainer
var quest_card: PanelContainer
var footer_card: PanelContainer
var mobile_menu: Button
var help_scroll: ScrollContainer
var browser_callback: JavaScriptObject
var frame_label: Label
var perf_timer: float = 0.0
var browser_timer: float = 0.0

var stars := 0
var active_question := 0
var interaction_label: Label
var question_panel: PanelContainer
var question_text: Label
var question_feedback: Label
var answer_box: HBoxContainer
var star_label: Label
var interactables: Array[Node3D] = []
var current_near: Node3D
var joystick_start := Vector2.ZERO
var joystick_id := -1
var touch_area: Control
var last_hint := ""
var has_window_focus := true
var question_accepting_answers := false
var question_serial := 0
var narration_player: AudioStreamPlayer
var narration_enabled := true
var narration_status: Label
const VOICE_DIR := "res://audio/teacher/"
var life_time: float = 0.0
var reduced_motion: bool = false
var ambience_enabled: bool = true
var toast_until: float = 0.0
var ui_root: Control
var modal_scrim: ColorRect
var help_panel: PanelContainer
var voice_toggle: Button
var replay_button: Button
var action_button: Button
var question_title: Label
var quest_label: Label
var ui_pad: Control
var friend_visited: Dictionary = {}
var sfx_player: AudioStreamPlayer
var question_tween: Tween
var character_viewer: CanvasLayer
const CAMERA_OFFSET := Vector3(7.2, 6.8, 11.2)
var opening_panel: PanelContainer
var continue_button: Button
var save_status: Label
var session_started := false
var has_saved_progress := false
var settings_from_opening := false
var questions: Array = []
const ContentCatalog = preload("res://content/catalog.gd")
const Appearance = preload("res://characters/appearance.gd")
var catalog = ContentCatalog.new()
var current_world: Node3D
var world_definition: Dictionary
var appearance_definition: Dictionary
var initial_save: Dictionary
const ProgressStore = preload("res://app/progress_store.gd")
const NARRATION_KEYS := ["welcome", "question_m", "question_s", "question_mat", "correct", "retry"]

func _ready() -> void:
	get_window().title = "Willow's Wonders · " + str(ProjectSettings.get_setting("application/config/version"))
	if not _setup_content():
		set_physics_process(false)
		set_process(false)
		return
	mobile_mode = OS.has_feature("web") or DisplayServer.is_touchscreen_available() or "--mobile-preview" in OS.get_cmdline_user_args()
	if mobile_mode:
		get_window().content_scale_size = Vector2i(960, 540)
		get_viewport().scaling_3d_scale = 0.80
	_setup_input()
	current_world.setup(self)
	_make_world()
	if not _make_player():
		set_physics_process(false)
		set_process(false)
		return
	_make_camera()
	_make_ui()
	_setup_narration()
	sfx_player = AudioStreamPlayer.new()
	sfx_player.volume_db = -16.0
	add_child(sfx_player)
	_setup_browser_focus()
	_load_question_bank()
	_restore_progress()
	_update_quest()
	_make_opening_menu()
	_show_opening_menu()

func _setup_content() -> bool:
	if not catalog.load_catalog():
		push_error("Content catalog rejected: " + "; ".join(catalog.errors))
		return false
	initial_save = ProgressStore.read_save()
	world_definition = catalog.world_or_default(initial_save.get("world_id", catalog.default_world))
	appearance_definition = catalog.appearance_or_default(initial_save.get("appearance_id", catalog.default_appearance))
	current_world = load(str(world_definition.scene)).instantiate() as Node3D
	if current_world == null or not current_world.has_method("setup"):
		push_error("World scene needs a Node3D root and setup(session) method")
		if current_world != null: current_world.free()
		return false
	add_child(current_world)
	var spawn: Array = world_definition.spawn
	spawn_position = Vector3(spawn[0], spawn[1], spawn[2])
	world_limit = world_definition.bounds.x_limit
	min_z = world_definition.bounds.min_z
	max_z = world_definition.bounds.max_z
	respawn_y = world_definition.bounds.respawn_y
	return true

func _setup_input() -> void:
	# A logical Shift binding supports either Shift key without a layout-specific scan code.
	if not InputMap.has_action("run"):
		InputMap.add_action("run")
	var shift := InputEventKey.new()
	shift.keycode = KEY_SHIFT
	if not InputMap.action_has_event("run", shift):
		InputMap.action_add_event("run", shift)

func _run_is_pressed() -> bool:
	return touch_run or (InputMap.has_action("run") and Input.is_action_pressed("run"))

func _movement_speed(has_direction: bool, movement_locked: bool) -> float:
	var held := _run_is_pressed()
	if not held:
		sprint_blocked_until_release = false
	run_active = held and has_direction and not movement_locked and not sprint_blocked_until_release
	return RUN_SPEED if run_active else WALK_SPEED

func _setup_narration() -> void:
	narration_player = AudioStreamPlayer.new()
	add_child(narration_player)
	# Narration starts only after Play/Continue and restoring saved settings.

func _voice_path(key: String) -> String:
	if not NARRATION_KEYS.has(key) and not questions.any(func(q): return q.voice_key == key):
		return ""
	for extension in ["wav", "ogg", "mp3"]:
		var candidate: String = VOICE_DIR + key + "." + extension
		if ResourceLoader.exists(candidate):
			return candidate
	return ""

func _play_narration(key: String) -> void:
	# Stop the previous instruction even when the next clip has not been supplied.
	if is_instance_valid(narration_player): narration_player.stop()
	if not narration_enabled:
		return
	var path: String = _voice_path(key)
	if path.is_empty():
		if is_instance_valid(narration_status): narration_status.text = "Teacher voice: add recordings in the included Voice Studio"
		return
	var clip = load(path) as AudioStream
	if clip != null:
		narration_player.stream = clip
		narration_player.play()
		narration_status.text = "Teacher voice: recorded narration"

func _toggle_narration() -> void:
	narration_enabled = not narration_enabled
	if is_instance_valid(narration_player): narration_player.stop()
	voice_toggle.text = "Voice: on" if narration_enabled else "Voice: off"
	narration_status.text = "Teacher voice: ready" if narration_enabled else "Teacher voice: muted"
	_save_progress(true)
	if narration_enabled:
		_replay_instruction()

func _replay_instruction() -> void:
	if question_panel.visible:
		_play_narration(str(questions[active_question % questions.size()].voice_key))
	else:
		_play_narration("welcome")

func _toggle_stillness() -> void:
	reduced_motion = not reduced_motion
	for actor in interactables:
		if is_instance_valid(actor): actor.set("reduced_motion", reduced_motion)
	if is_instance_valid(visual): visual.set("reduced_motion", reduced_motion)
	_save_progress(true)
	_toast("Gentle motion is off" if reduced_motion else "Gentle motion is on", 2.2)

func _modal_is_open() -> bool:
	return (is_instance_valid(opening_panel) and opening_panel.visible) or (is_instance_valid(question_panel) and question_panel.visible) or (is_instance_valid(help_panel) and help_panel.visible) or (is_instance_valid(character_viewer) and character_viewer.visible) or mobile_portrait

func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_WINDOW_FOCUS_OUT or what == NOTIFICATION_APPLICATION_FOCUS_OUT:
		has_window_focus = false
		_reset_movement()
	elif what == NOTIFICATION_WM_WINDOW_FOCUS_IN or what == NOTIFICATION_APPLICATION_FOCUS_IN:
		has_window_focus = true
		_reset_movement()

func _clear_touch_motion() -> void:
	touch_motion = Vector2.ZERO
	joystick_id = -1
	if is_instance_valid(mobile_controls): mobile_controls.call("reset", false)
	touch_run = false

func _set_touch_motion(direction: Vector2) -> void:
	if not has_window_focus or _modal_is_open():
		_clear_touch_motion()
		return
	touch_motion = direction

func _reset_movement() -> void:
	run_active = false
	# A held key must be released after a lesson, focus change or respawn.
	sprint_blocked_until_release = _run_is_pressed()
	_clear_touch_motion()
	motion = Vector2.ZERO
	if is_instance_valid(player):
		player.velocity.x = 0.0
		player.velocity.z = 0.0
	if is_instance_valid(visual):
		visual.position.y = 0.0
		visual.set("motion_amount", 0.0)
		visual.set("motion_speed", 1.0)

func _make_world() -> void:
	for title in world_definition.friends:
		var npc = current_world.get_node_or_null(NodePath(title)) as Node3D
		if npc == null:
			push_error("Missing character: " + title)
			continue
		interactables.append(npc)
		var marker := Label3D.new()
		marker.text = title
		marker.font_size = 40
		marker.pixel_size = 0.009
		marker.outline_size = 8
		marker.modulate = Color("fff4d9")
		marker.outline_modulate = Color("35574e")
		marker.position.y = 2.92 if title == "Miss Willow" else 1.75
		marker.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		npc.add_child(marker)

func _make_player() -> bool:
	visual = Appearance.instantiate_preset(appearance_definition)
	if visual == null:
		push_error("Player appearance failed to instantiate: " + str(appearance_definition.id))
		return false
	player = CharacterBody3D.new()
	player.name = "Explorer"
	player.position = spawn_position
	add_child(player)
	var collision := CollisionShape3D.new()
	var capsule := CapsuleShape3D.new()
	capsule.radius = 0.28
	capsule.height = 1.65
	collision.shape = capsule
	collision.position.y = 0.825
	player.add_child(collision)
	player.add_child(visual)
	visual.rotation.y = PI
	return true

func _make_camera() -> void:
	camera = Camera3D.new()
	camera.current = true
	camera.fov = 48.0
	camera.near = 0.15
	camera.far = 120.0
	add_child(camera)
	camera.position = player.position + CAMERA_OFFSET
	camera.look_at(player.position + Vector3(0, 1.1, -2.0))

func _style(bg: Color, border: Color, radius: int = 16) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = bg
	style.border_color = border
	style.set_border_width_all(2)
	style.set_corner_radius_all(radius)
	style.content_margin_left = 18.0
	style.content_margin_right = 18.0
	style.content_margin_top = 12.0
	style.content_margin_bottom = 12.0
	style.shadow_color = Color(0.10, 0.18, 0.14, 0.17)
	style.shadow_size = 5
	style.shadow_offset = Vector2(0, 4)
	return style

func _text(value: String, font_size: int = 20, color: Color = Color("35574e")) -> Label:
	var label := Label.new()
	label.text = value
	label.add_theme_font_size_override("font_size", font_size)
	label.add_theme_color_override("font_color", color)
	return label

func _button(value: String, callback: Callable, minimum: Vector2 = Vector2(110, 48)) -> Button:
	var button := Button.new()
	button.text = value
	button.custom_minimum_size = minimum
	button.add_theme_font_size_override("font_size", 18)
	button.pressed.connect(callback)
	return button

func _make_ui() -> void:
	var layer := CanvasLayer.new()
	layer.name = "StorybookUI"
	add_child(layer)
	ui_root = Control.new()
	layer.add_child(ui_root)
	ui_root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	ui_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var theme := Theme.new()
	theme.default_font_size = 20
	for state in ["normal", "hover", "pressed", "disabled", "focus"]:
		var fill := Color("f7edd6")
		var edge := Color("d8ccb1")
		if state == "hover": fill = Color("e2edcf")
		if state == "pressed": fill = Color("c9ddbf")
		if state == "focus": edge = Color("b3843d")
		if state == "disabled": fill = Color("dfdfd0")
		theme.set_stylebox(state, "Button", _style(fill, edge))
	for prop in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color"]:
		theme.set_color(prop, "Button", Color("2d5148"))
	theme.set_color("font_disabled_color", "Button", Color("687367"))
	theme.set_color("font_color", "Label", Color("35574e"))
	theme.set_stylebox("panel", "PanelContainer", _style(Color("fff6e3"), Color("e3d3b7"), 20))
	ui_root.theme = theme
	var header := PanelContainer.new()
	ui_root.add_child(header)
	header.set_anchors_and_offsets_preset(Control.PRESET_TOP_WIDE)
	header.offset_left = 20
	header.offset_top = 16
	header.offset_right = -20
	header.offset_bottom = 118
	compact_header = header
	var header_row := HBoxContainer.new()
	header_row.add_theme_constant_override("separation", 12)
	header.add_child(header_row)
	var brand := VBoxContainer.new()
	brand.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	header_row.add_child(brand)
	brand.add_child(_text("Willow's Wonders", 23 if mobile_mode else 28))
	brand.add_child(_text("MOBILE PLAYTEST " + str(ProjectSettings.get_setting("application/config/version")), 13, Color("687c6c")))
	narration_status = _text("Teacher voice: recordings not added yet", 13, Color("687c6c"))
	brand.add_child(narration_status)
	var reward_icon = preload("res://ui/reward_icon.gd").new()
	header_row.add_child(reward_icon)
	star_label = _text("0", 27, Color("997435"))
	star_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	star_label.custom_minimum_size.x = 90
	header_row.add_child(star_label)
	voice_toggle = _button("Voice: on", _toggle_narration)
	header_row.add_child(voice_toggle)
	if not mobile_mode:
		header_row.add_child(_button("Motion", _toggle_stillness, Vector2(90, 48)))
	mobile_menu = _button("Menu" if mobile_mode else "Help", _show_help, Vector2(90, 52))
	header_row.add_child(mobile_menu)
	frame_label = _text("", 13)
	brand.add_child(frame_label)

	var quest := PanelContainer.new()
	quest_card = quest
	ui_root.add_child(quest)
	quest.position = Vector2(20, 137)
	quest.custom_minimum_size = Vector2(265, 93)
	var quest_column := VBoxContainer.new()
	quest.add_child(quest_column)
	quest_column.add_child(_text("A LITTLE ADVENTURE", 13, Color("887249")))
	quest_label = _text("Meet Miss Willow\nFind 3 animal friends", 19)
	quest_column.add_child(quest_label)
	quest_column.add_child(_text("Hold SHIFT to run", 15, Color("687c6c")))
	quest_column.add_child(_button("Meet Miss Willow [F2]", _open_character_viewer, Vector2(235, 42)))
	var footer := PanelContainer.new()
	footer_card = footer
	ui_root.add_child(footer)
	footer.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
	footer.offset_left = 20
	footer.offset_right = -20
	footer.offset_top = -87
	footer.offset_bottom = -18
	var footer_row := HBoxContainer.new()
	footer_row.add_theme_constant_override("separation", 16)
	footer.add_child(footer_row)
	interaction_label = _text("Walk up to Miss Willow to begin.", 18)
	interaction_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	interaction_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	interaction_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	footer_row.add_child(interaction_label)
	action_button = _button("Talk / Play  [E]", _interact, Vector2(190, 45))
	footer_row.add_child(action_button)
	# Available on desktop and touchscreen; releasing anywhere clears held movement.
	ui_pad = HBoxContainer.new()
	ui_root.add_child(ui_pad)
	ui_pad.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_LEFT)
	ui_pad.position = Vector2(20, -162)
	for spec in [["◀", Vector2(-1, 0)], ["▲", Vector2(0, -1)], ["▼", Vector2(0, 1)], ["▶", Vector2(1, 0)]]:
		var button := Button.new()
		button.text = spec[0]
		button.custom_minimum_size = Vector2(56, 56)
		button.button_down.connect(_set_touch_motion.bind(spec[1]))
		button.button_up.connect(_clear_touch_motion)
		button.mouse_exited.connect(_clear_touch_motion)
		ui_pad.add_child(button)
	if mobile_mode:
		ui_pad.hide()
		quest_card.hide()
		action_button.hide()
		narration_status.hide()
		mobile_controls = preload("res://ui/mobile_controls.gd").new()
		ui_root.add_child(mobile_controls)
		mobile_controls.connect("direction_changed", _set_touch_motion)
		mobile_controls.connect("run_toggled", _set_touch_run)
		mobile_controls.connect("interact_requested", _interact)
	modal_scrim = ColorRect.new()
	ui_root.add_child(modal_scrim)
	modal_scrim.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	modal_scrim.color = Color(0.09, 0.18, 0.15, 0.42)
	modal_scrim.hide()
	question_panel = PanelContainer.new()
	ui_root.add_child(question_panel)
	question_panel.hide()
	var content := VBoxContainer.new()
	content.add_theme_constant_override("separation", 10 if mobile_mode else 16)
	question_panel.add_child(content)
	question_title = _text("LEARN WITH MISS WILLOW", 14, Color("887249"))
	content.add_child(question_title)
	question_text = _text("", 23 if mobile_mode else 27)
	question_text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	content.add_child(question_text)
	question_feedback = _text("", 19, Color("886a36"))
	question_feedback.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	question_feedback.hide()
	content.add_child(question_feedback)
	answer_box = HBoxContainer.new()
	answer_box.add_theme_constant_override("separation", 12)
	content.add_child(answer_box)
	replay_button = _button("Hear the question again", _replay_instruction)
	content.add_child(replay_button)
	content.add_child(_button("Return to exploring", _close_question))
	help_panel = PanelContainer.new()
	ui_root.add_child(help_panel)
	help_panel.hide()
	var help_content := VBoxContainer.new()
	help_content.add_theme_constant_override("separation", 14)
	help_scroll = ScrollContainer.new()
	help_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	help_panel.add_child(help_scroll)
	help_content.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	help_scroll.add_child(help_content)
	help_content.add_child(_text("Welcome to " + str(world_definition.title), 25))
	var help_text := _text("Walk: W A S D, arrow keys, or the four screen buttons.\nRun: hold either Shift key while moving. No stamina cost.\nTalk: approach a friend and press E or Talk / Play.\nEscape: close a question or this help card.\nHome: return safely to the beginning.\nF2: view Miss Willow up close; Escape returns here.\nMotion: toggle ambient motion and celebrations.\n\nTeacher recordings are optional in this preview.\nOpen teacher_studio/Voice_Studio.html outside the game\nto record and save named WAV files, then copy them to\naudio/teacher and restart. No recordings are uploaded.\n\nThe phonics prompts are prototypes for teacher review.", 17)
	help_text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	if mobile_mode:
		help_text.text = "Move with the round thumbstick on the left.\nTap RUN to toggle a faster pace, then keep steering.\nWalk up to a friend and tap TALK / PLAY.\n\nUse landscape orientation on iPhone and iPad.\nProgress is saved only on this device/browser. Clearing site data removes it.\nTeacher narration has not been added yet.\nPhonics prompts need teacher review."
		help_content.add_child(_button("Meet Miss Willow", _open_character_viewer))
		help_content.add_child(_button("Toggle gentle motion", _toggle_stillness))
		help_content.add_child(_button("Back near Miss Willow", _mobile_home))
	help_content.add_child(_button("Toggle narration", _toggle_narration))
	if not mobile_mode: help_content.add_child(_button("Toggle gentle motion", _toggle_stillness))
	help_content.add_child(_button("Opening menu", _show_opening_menu))
	help_content.add_child(help_text)
	help_content.add_child(_button("Let's explore", _close_help))
	character_viewer = preload("res://ui/character_viewer.gd").new()
	add_child(character_viewer)
	var viewer_root := character_viewer.get("root_control") as Control
	viewer_root.theme = theme
	character_viewer.connect("closed", _on_character_viewer_closed)
	rotate_panel = PanelContainer.new()
	ui_root.add_child(rotate_panel)
	rotate_panel.hide()
	var rotate_text := _text("Turn your device sideways\nto explore the garden.\n\nMovement is paused.", 26)
	rotate_text.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	rotate_text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	rotate_panel.add_child(rotate_text)
	get_viewport().size_changed.connect(_layout_panels)
	_layout_panels()

func _open_character_viewer() -> void:
	if not has_window_focus or question_panel.visible or (is_instance_valid(opening_panel) and opening_panel.visible):
		return
	if help_panel.visible:
		_close_help()
	_reset_movement()
	if is_instance_valid(narration_player): narration_player.stop()
	character_viewer.call("open_view", reduced_motion)

func _on_character_viewer_closed() -> void:
	_reset_movement()
	last_hint = ""
	# Keep the existing question index, stars, visits and player position unchanged.
	(mobile_menu if mobile_mode else action_button).grab_focus()

func _layout_panels() -> void:
	if not is_instance_valid(ui_root): return
	var screen: Vector2 = get_viewport().get_visible_rect().size
	var width: float = minf(580.0, screen.x - 44.0)
	question_text.custom_minimum_size.x = width - 36.0
	question_feedback.custom_minimum_size.x = width - 36.0
	for panel in [question_panel, help_panel]:
		panel.custom_minimum_size = Vector2(width, 0)
		panel.size.x = width
		panel.reset_size()
		if panel == help_panel:
			panel.size.y = minf(490.0, screen.y - 36.0)
		panel.position = (screen - panel.size) * 0.5
	if is_instance_valid(opening_panel):
		opening_panel.custom_minimum_size = Vector2(minf(500, screen.x - 32), 0)
		opening_panel.size.x = opening_panel.custom_minimum_size.x
		opening_panel.reset_size()
		opening_panel.position = (screen - opening_panel.size) * 0.5
	if mobile_mode:
		compact_header.offset_left = 14
		compact_header.offset_right = -14
		compact_header.offset_top = 10
		compact_header.offset_bottom = 96
		footer_card.offset_left = 211
		footer_card.offset_right = -186
		footer_card.offset_top = -87
		footer_card.offset_bottom = -18
		interaction_label.add_theme_font_size_override("font_size", 18)
		var was_portrait: bool = mobile_portrait
		mobile_portrait = screen.y > screen.x
		if was_portrait != mobile_portrait: _reset_movement()
		rotate_panel.visible = mobile_portrait
		rotate_panel.custom_minimum_size = Vector2(minf(480, screen.x - 36), 260)
		rotate_panel.size = rotate_panel.custom_minimum_size
		rotate_panel.position = (screen - rotate_panel.size) * 0.5
		if mobile_portrait:
			modal_scrim.show()
		elif not question_panel.visible and not help_panel.visible and not (is_instance_valid(opening_panel) and opening_panel.visible):
			modal_scrim.hide()
		_update_mobile_controls()

func _show_help() -> void:
	settings_from_opening = is_instance_valid(opening_panel) and opening_panel.visible
	if settings_from_opening: opening_panel.hide()
	_close_question()
	_reset_movement()
	help_panel.show()
	modal_scrim.show()
	call_deferred("_layout_panels")

func _close_help() -> void:
	help_panel.hide()
	if settings_from_opening:
		settings_from_opening = false
		_show_opening_menu()
		return
	modal_scrim.hide()
	_reset_movement()

func _input(event: InputEvent) -> void:
	# Mobile controls track each pointer separately; a second finger's release
	# must never stop the movement thumb. Legacy desktop pad keeps its old reset.
	if not mobile_mode and event is InputEventMouseButton and not event.pressed:
		_clear_touch_motion()

func _unhandled_key_input(event: InputEvent) -> void:
	if not (event is InputEventKey) or not event.pressed or event.echo:
		return
	if event.keycode == KEY_F2:
		_open_character_viewer()
	elif event.keycode == KEY_E:
		_interact()
	elif event.keycode == KEY_ESCAPE:
		if help_panel.visible: _close_help()
		else: _close_question()
	elif event.keycode == KEY_HOME and not _modal_is_open():
		_respawn_player()
		_toast("Back near " + str(world_definition.mentor) + ".", 2.0)

func _physics_process(delta: float) -> void:
	_keep_player_in_world()
	var dir := Vector2.ZERO
	if Input.is_key_pressed(KEY_A) or Input.is_key_pressed(KEY_LEFT): dir.x -= 1
	if Input.is_key_pressed(KEY_D) or Input.is_key_pressed(KEY_RIGHT): dir.x += 1
	if Input.is_key_pressed(KEY_W) or Input.is_key_pressed(KEY_UP): dir.y -= 1
	if Input.is_key_pressed(KEY_S) or Input.is_key_pressed(KEY_DOWN): dir.y += 1
	var movement_locked := _modal_is_open() or not has_window_focus
	if movement_locked:
		dir = Vector2.ZERO
	else:
		dir += touch_motion
	dir = dir.limit_length()
	# Move along the camera's projected horizontal axes (W goes away from camera).
	var forward := -camera.global_transform.basis.z
	forward.y = 0.0
	forward = forward.normalized()
	var right := camera.global_transform.basis.x
	right.y = 0.0
	right = right.normalized()
	var desired_direction: Vector3 = (right * dir.x - forward * dir.y).limit_length()
	var selected_speed := _movement_speed(dir.length_squared() > 0.0001, movement_locked)
	var target := desired_direction * selected_speed
	var acceleration := RUN_ACCEL if run_active else ACCEL
	if dir.is_zero_approx() or Vector2(player.velocity.x, player.velocity.z).length() > selected_speed:
		acceleration = BRAKE_ACCEL
	if movement_locked:
		player.velocity.x = 0.0
		player.velocity.z = 0.0
	else:
		# Vector acceleration avoids an extra burst of speed when turning diagonally.
		var horizontal := Vector2(player.velocity.x, player.velocity.z)
		var next_horizontal := horizontal.move_toward(Vector2(target.x, target.z), acceleration * delta)
		player.velocity.x = next_horizontal.x
		player.velocity.z = next_horizontal.y
	if not player.is_on_floor():
		player.velocity.y -= 16.0 * delta
	else:
		player.velocity.y = 0.0
	player.move_and_slide()
	_keep_player_in_world()
	if dir.length() > 0.1:
		var desired_angle := atan2(desired_direction.x, desired_direction.z)
		visual.rotation.y = lerp_angle(visual.rotation.y, desired_angle, min(1.0, TURN_SPEED * delta))
		visual.position.y = 0.0
	else:
		visual.position.y = lerpf(visual.position.y, 0.0, min(1.0, delta * 9))
	var horizontal_speed := Vector2(player.velocity.x, player.velocity.z).length()
	visual.set("motion_amount", clampf(horizontal_speed / WALK_SPEED, 0.0, 1.0))
	var run_blend := clampf((horizontal_speed - WALK_SPEED) / (RUN_SPEED - WALK_SPEED), 0.0, 1.0)
	visual.set("motion_speed", lerpf(1.0, 1.45, run_blend))
	var focus := player.position + Vector3(0, 1.1, -2.0)
	var desired_cam := player.position + CAMERA_OFFSET
	var query := PhysicsRayQueryParameters3D.create(focus, desired_cam)
	query.exclude = [player.get_rid()]
	var hit := get_world_3d().direct_space_state.intersect_ray(query)
	if not hit.is_empty():
		desired_cam = hit.position + hit.normal * 0.35
	var blend := 1.0 - exp(-5.0 * delta)
	camera.position = camera.position.lerp(desired_cam, blend)
	camera.look_at(focus)
	for npc in interactables:
		if not is_instance_valid(npc): continue
		var to_player: Vector3 = player.global_position - npc.global_position
		if to_player.length_squared() < 36.0 and to_player.length_squared() > 0.1:
			npc.rotation.y = lerp_angle(npc.rotation.y, atan2(to_player.x, to_player.z), 1.0 - exp(-2.2 * delta))
	current_near = _find_nearest_interactable()
	var hint: String = "Say hello to " + str(current_near.name) + ".  Press E to play." if current_near else "WASD / arrows to explore. Hold SHIFT to run."
	if mobile_mode:
		hint = "Say hello to " + str(current_near.name) + ". Tap TALK / PLAY." if current_near else "Explore " + str(world_definition.title) + ". Find your friends."
	if hint != last_hint and not _modal_is_open() and life_time > toast_until:
		interaction_label.text = hint
		last_hint = hint

func _find_nearest_interactable() -> Node3D:
	var nearest: Node3D = null
	var nearest_distance_squared := INTERACTION_DISTANCE * INTERACTION_DISTANCE
	for npc in interactables:
		if not is_instance_valid(npc):
			continue
		var distance_squared := npc.global_position.distance_squared_to(player.global_position)
		if distance_squared < nearest_distance_squared:
			nearest = npc
			nearest_distance_squared = distance_squared
	return nearest

func _keep_player_in_world() -> void:
	if not player.position.is_finite() or player.position.y < respawn_y:
		_respawn_player()
		return
	var bounded_x := clampf(player.position.x, -world_limit, world_limit)
	var bounded_z := clampf(player.position.z, min_z, max_z)
	if bounded_x != player.position.x:
		player.position.x = bounded_x
		player.velocity.x = 0.0
	if bounded_z != player.position.z:
		player.position.z = bounded_z
		player.velocity.z = 0.0

func _respawn_player() -> void:
	player.position = spawn_position
	player.velocity = Vector3.ZERO
	_close_question()
	current_near = null
	last_hint = ""
	if is_instance_valid(camera):
		camera.position = player.position + CAMERA_OFFSET
		camera.look_at(player.position + Vector3(0, 1.2, -2))

func _interact() -> void:
	if _modal_is_open() or not has_window_focus:
		return
	# Resolve again on the action, so a cached hint cannot select a stale target.
	current_near = _find_nearest_interactable()
	if current_near == null:
		interaction_label.text = "Move closer to a friend to play"
		return
	_show_question()

func _show_question() -> void:
	if _modal_is_open() or not is_instance_valid(current_near) or not has_window_focus:
		return
	if questions.is_empty(): return
	var entry: Dictionary = questions[active_question % questions.size()]
	question_serial += 1
	var serial := question_serial
	question_accepting_answers = true
	question_text.text = str(current_near.name) + " needs your help!\n" + str(entry.prompt)
	question_title.text = "TEACHER REVIEW PREVIEW  /  %d" % (active_question + 1)
	question_feedback.text = ""
	question_feedback.hide()
	for child in answer_box.get_children():
		answer_box.remove_child(child)
		child.queue_free()
	for i in range(3):
		var choice := Button.new()
		choice.text = str(entry.choices[i])
		choice.custom_minimum_size = Vector2(0, 70 if mobile_mode else 92)
		choice.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		choice.add_theme_font_size_override("font_size", 38)
		choice.pressed.connect(_answer.bind(i == int(entry.correct), serial))
		answer_box.add_child(choice)
	_reset_movement()
	modal_scrim.show()
	question_panel.show()
	var voice_key: String = str(entry.voice_key)
	replay_button.disabled = _voice_path(voice_key).is_empty()
	replay_button.text = "Hear the question again" if not replay_button.disabled else "Teacher recording not added yet"
	call_deferred("_layout_panels")
	if not reduced_motion:
		if question_tween != null and question_tween.is_valid(): question_tween.kill()
		question_panel.modulate.a = 0.0
		question_tween = create_tween()
		question_tween.tween_property(question_panel, "modulate:a", 1.0, 0.18)
	_play_narration(voice_key)

func _close_question() -> void:
	question_accepting_answers = false
	if is_instance_valid(question_panel):
		question_panel.hide()
		question_panel.modulate.a = 1.0
	if is_instance_valid(modal_scrim) and not help_panel.visible: modal_scrim.hide()
	if is_instance_valid(narration_player): narration_player.stop()
	_reset_movement()
	last_hint = ""

func _answer(correct: bool, serial: int) -> void:
	# A button may emit twice, or an old button may still be awaiting deletion.
	if not question_panel.visible or not question_accepting_answers or serial != question_serial:
		return
	if correct:
		question_accepting_answers = false
		stars += 1
		active_question += 1
		star_label.text = str(stars)
		if is_instance_valid(current_near):
			friend_visited[str(current_near.name)] = true
			if current_near.has_method("celebrate"): current_near.call("celebrate")
		_close_question()
		_update_quest()
		_save_progress()
		_reward_star()
		_toast("You did it! A new star for your garden.", 3.0)
		_play_narration("correct")
	else:
		question_feedback.text = "Not quite. Look at the letters, then try again."
		question_feedback.show()
		call_deferred("_layout_panels")
		_play_narration("retry")

func _toast(message: String, duration: float) -> void:
	interaction_label.text = message
	toast_until = life_time + duration
	last_hint = ""

func _update_quest() -> void:
	var friends: int = 0
	var total: int = world_definition.friends.size() - 1
	for title in world_definition.friends:
		if title != world_definition.mentor and friend_visited.has(title): friends += 1
	var teacher_done: bool = friend_visited.has(world_definition.mentor)
	quest_label.text = (str(world_definition.mentor) + ": hello!" if teacher_done else "Meet " + str(world_definition.mentor)) + "\nAnimal friends: %d / %d" % [friends, total]
	if teacher_done and friends == total:
		quest_label.text = "You met everyone!\nKeep exploring and learning."

func _reward_star() -> void:
	if is_instance_valid(visual) and visual.has_method("celebrate"): visual.call("celebrate")
	if ambience_enabled and ResourceLoader.exists("res://audio/sfx/star.wav"):
		sfx_player.stream = load("res://audio/sfx/star.wav") as AudioStream
		sfx_player.play()
	if reduced_motion: return
	var reward := Label3D.new()
	reward.text = "★"
	reward.font_size = 110
	reward.pixel_size = 0.009
	reward.modulate = Color("f6cf72")
	reward.outline_modulate = Color("936a35")
	reward.outline_size = 8
	reward.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	reward.position = player.position + Vector3(0, 2.2, 0)
	add_child(reward)
	var tween := create_tween().set_parallel(true)
	tween.tween_property(reward, "position:y", reward.position.y + 1.3, 1.2).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_OUT)
	tween.tween_property(reward, "modulate:a", 0.0, 0.55).set_delay(0.7)
	tween.chain().tween_callback(reward.queue_free)

func _process(delta: float) -> void:
	_update_mobile_controls()
	perf_timer += delta
	if is_instance_valid(frame_label) and perf_timer >= 0.5:
		frame_label.text = "%d FPS  |  device save" % Engine.get_frames_per_second() if mobile_mode else ""
		perf_timer = 0.0
	life_time += delta

func _set_touch_run(value: bool) -> void:
	touch_run = value and has_window_focus and not _modal_is_open()

func _update_mobile_controls() -> void:
	if is_instance_valid(mobile_controls):
		mobile_controls.call("set_enabled", has_window_focus and not _modal_is_open())

func _mobile_home() -> void:
	_close_help()
	_respawn_player()
	_toast("Back near " + str(world_definition.mentor) + ".", 2.0)

func _setup_browser_focus() -> void:
	if not OS.has_feature("web"): return
	browser_callback = JavaScriptBridge.create_callback(_browser_focus_event)
	var window = JavaScriptBridge.get_interface("window")
	window.addEventListener("blur", browser_callback)
	window.addEventListener("focus", browser_callback)
	window.addEventListener("pagehide", browser_callback)
	window.addEventListener("pageshow", browser_callback)
	var document = JavaScriptBridge.get_interface("document")
	document.addEventListener("visibilitychange", browser_callback)

func _browser_focus_event(arguments: Array) -> void:
	var hidden: bool = bool(JavaScriptBridge.eval("document.hidden", true))
	var event_type: String = str(arguments[0].type) if arguments.size() > 0 else ""
	has_window_focus = not hidden and event_type != "blur" and event_type != "pagehide"
	_reset_movement()
	_update_mobile_controls()

func _exit_tree() -> void:
	_save_progress()
	for audio in [narration_player, sfx_player]:
		if is_instance_valid(audio):
			audio.stop()
			audio.stream = null
	if OS.has_feature("web") and browser_callback != null:
		var window = JavaScriptBridge.get_interface("window")
		for event_name in ["blur", "focus", "pagehide", "pageshow"]:
			window.removeEventListener(event_name, browser_callback)
		JavaScriptBridge.get_interface("document").removeEventListener("visibilitychange", browser_callback)
		browser_callback = null

func _load_question_bank() -> void:
	questions = catalog.question_banks[world_definition.question_bank].duplicate(true)

func _restore_progress() -> void:
	var saved := initial_save
	if saved.is_empty(): return
	has_saved_progress = saved.get("started", true)
	stars = int(saved.stars)
	active_question = int(saved.question)
	# IDs survive question reordering; the legacy cursor remains for old saves.
	if saved.has("question_id"):
		for index in range(questions.size()):
			if questions[index].id == saved.question_id:
				active_question += index - (active_question % questions.size())
				break
	friend_visited = saved.friends.duplicate()
	narration_enabled = saved.narration
	reduced_motion = saved.reduced_motion
	ambience_enabled = saved.ambience
	star_label.text = str(stars)
	voice_toggle.text = "Voice: on" if narration_enabled else "Voice: off"
	for actor in interactables:
		if is_instance_valid(actor): actor.set("reduced_motion", reduced_motion)
	visual.set("reduced_motion", reduced_motion)
	_update_quest()

func _save_progress(force: bool = false) -> void:
	if not force and not session_started and not has_saved_progress: return
	var ok := ProgressStore.write_save({"schema": 1, "started": session_started or has_saved_progress, "stars": stars, "question": active_question,
		"friends": friend_visited, "narration": narration_enabled,
		"reduced_motion": reduced_motion, "ambience": ambience_enabled,
		"world_id": world_definition.id, "appearance_id": appearance_definition.id,
		"question_id": questions[active_question % questions.size()].id})
	if ok and session_started: has_saved_progress = true
	if is_instance_valid(save_status):
		save_status.text = "Saved on this device only. Clearing site data removes progress." if ok else "Could not save. Progress may be lost when you close the game."
	if not ok:
		push_warning("Local progress save failed")
		if is_instance_valid(interaction_label): _toast("Unable to save on this device. Progress may be lost.", 8.0)

func _make_opening_menu() -> void:
	opening_panel = PanelContainer.new()
	ui_root.add_child(opening_panel)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 8)
	opening_panel.add_child(column)
	column.add_child(_text("Willow's Wonders", 28))
	column.add_child(_text(str(ProjectSettings.get_setting("application/config/version")) + " · Foundation preview", 15))
	continue_button = _button("Continue", _begin_play, Vector2(220, 52))
	column.add_child(continue_button)
	column.add_child(_button("Play", _begin_play, Vector2(220, 52)))
	column.add_child(_button("Settings / Help", _show_help, Vector2(220, 52)))
	save_status = _text("Local save only. No accounts or cloud sync.", 14)
	save_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	save_status.custom_minimum_size.x = 240
	column.add_child(save_status)
	column.add_child(_text("Lesson content and recordings need teacher review.", 13))

func _show_opening_menu() -> void:
	if not is_instance_valid(opening_panel): return
	settings_from_opening = false
	help_panel.hide()
	_close_question()
	_reset_movement()
	_save_progress()
	continue_button.disabled = not has_saved_progress
	opening_panel.show()
	modal_scrim.show()
	if is_instance_valid(narration_player): narration_player.stop()
	call_deferred("_layout_panels")
	_update_mobile_controls()

func _begin_play() -> void:
	if mobile_portrait: return
	# Play and Continue both preserve existing progress; no accidental destructive reset.
	opening_panel.hide()
	help_panel.hide()
	settings_from_opening = false
	modal_scrim.hide()
	session_started = true
	_reset_movement()
	_save_progress()
	_update_mobile_controls()
	_play_narration("welcome")

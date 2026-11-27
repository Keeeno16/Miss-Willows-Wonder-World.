extends CanvasLayer
## A local 3D turntable for reviewing the actual Miss Willow model.
## Does not change scenes, collect rewards, or reset the garden's session.
signal closed

var preview_viewport: SubViewport
var actor: Node3D
var view_camera: Camera3D
var turn_angle: float = 0.0
var close_up: bool = false
var still_pose: bool = false
var zoom_button: Button
var pose_button: Button
var back_button: Button
var root_control: Control

func _ready() -> void:
	layer = 20
	_build_view()
	hide()
	preview_viewport.render_target_update_mode = SubViewport.UPDATE_DISABLED
	actor.process_mode = Node.PROCESS_MODE_DISABLED
	set_process_input(false)

func _label(value: String, font_size: int) -> Label:
	var label := Label.new()
	label.text = value
	label.add_theme_font_size_override("font_size", font_size)
	label.add_theme_color_override("font_color", Color("35574e"))
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	return label

func _button(value: String, callback: Callable) -> Button:
	var button := Button.new()
	button.text = value
	button.custom_minimum_size = Vector2(125, 46)
	button.add_theme_font_size_override("font_size", 18)
	button.pressed.connect(callback)
	return button

func _build_view() -> void:
	root_control = Control.new()
	add_child(root_control)
	root_control.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	root_control.mouse_filter = Control.MOUSE_FILTER_STOP
	var background := ColorRect.new()
	root_control.add_child(background)
	background.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	background.color = Color("e6e8df")
	background.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var margin := MarginContainer.new()
	root_control.add_child(margin)
	margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	for edge in ["margin_left", "margin_top", "margin_right", "margin_bottom"]:
		margin.add_theme_constant_override(edge, 22)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 10)
	margin.add_child(column)
	column.add_child(_label("Meet Miss Willow", 28))
	column.add_child(_label("MOBILE PLAYTEST " + str(ProjectSettings.get_setting("application/config/version")) + "  |  Actual game model - still a work in progress", 15))
	var viewport_box := SubViewportContainer.new()
	viewport_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	viewport_box.size_flags_vertical = Control.SIZE_EXPAND_FILL
	viewport_box.stretch = true
	viewport_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	column.add_child(viewport_box)
	preview_viewport = SubViewport.new()
	preview_viewport.own_world_3d = true
	preview_viewport.gui_disable_input = true
	# Set a non-zero size before the stretching container takes ownership.
	preview_viewport.size = Vector2i(900, 500)
	viewport_box.add_child(preview_viewport)
	var stage := Node3D.new()
	preview_viewport.add_child(stage)
	var environment := WorldEnvironment.new()
	environment.environment = preload("res://worlds/garden/daylight.tres").duplicate() as Environment
	environment.environment.background_mode = Environment.BG_COLOR
	environment.environment.background_color = Color("e6e8df")
	stage.add_child(environment)
	var light := DirectionalLight3D.new()
	light.rotation_degrees = Vector3(-35, -25, 0)
	light.light_color = Color("fff6e8")
	light.light_energy = 0.78
	light.light_specular = 0.25
	light.shadow_enabled = true
	stage.add_child(light)
	actor = preload("res://characters/miss_willow/miss_willow.tscn").instantiate() as Node3D
	actor.name = "MissWillowTurntable"
	stage.add_child(actor)
	var pedestal := MeshInstance3D.new()
	var disc := CylinderMesh.new()
	disc.top_radius = 0.90
	disc.bottom_radius = 0.90
	disc.height = 0.08
	disc.radial_segments = 48
	pedestal.mesh = disc
	pedestal.position.y = -0.035
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color("b7c5a9")
	mat.roughness = 0.95
	pedestal.material_override = mat
	stage.add_child(pedestal)
	view_camera = Camera3D.new()
	view_camera.current = true
	view_camera.fov = 42.0
	view_camera.near = 0.08
	stage.add_child(view_camera)
	_update_camera()
	# Wrapping controls remain usable in a resized game window.
	var controls := HFlowContainer.new()
	controls.add_theme_constant_override("h_separation", 10)
	controls.add_theme_constant_override("v_separation", 8)
	column.add_child(controls)
	controls.add_child(_button("Turn left", _turn.bind(-PI / 6.0)))
	controls.add_child(_button("Turn right", _turn.bind(PI / 6.0)))
	zoom_button = _button("Face close-up", _toggle_zoom)
	controls.add_child(zoom_button)
	controls.add_child(_button("Wave", _wave))
	pose_button = _button("Pause pose", _toggle_pose)
	controls.add_child(pose_button)
	back_button = _button("Back to garden", close_view)
	controls.add_child(back_button)
	column.add_child(_label("Left / Right: turn   C: face / full body   Space: wave   Escape or F2: return", 15))

func open_view(reduce_motion: bool = false) -> void:
	turn_angle = 0.0
	close_up = false
	still_pose = reduce_motion
	actor.rotation.y = 0.0
	actor.set("reduced_motion", reduce_motion)
	actor.process_mode = Node.PROCESS_MODE_INHERIT
	# Reset a possible prior wave before opening in still mode.
	actor.set("celebration", 0.0)
	actor.set("time_alive", 4.0)
	actor.call("_process", 0.0)
	actor.set_process(not still_pose)
	zoom_button.text = "Face close-up"
	pose_button.text = "Animate pose" if still_pose else "Pause pose"
	_update_camera()
	show()
	preview_viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	set_process_input(true)
	back_button.grab_focus()

func close_view() -> void:
	if not visible:
		return
	hide()
	set_process_input(false)
	preview_viewport.render_target_update_mode = SubViewport.UPDATE_DISABLED
	actor.process_mode = Node.PROCESS_MODE_DISABLED
	closed.emit()

func _update_camera() -> void:
	var target := Vector3(0, 2.02, 0.10) if close_up else Vector3(0, 1.34, 0)
	view_camera.position = target + (Vector3(0, 0.03, 2.30) if close_up else Vector3(0, 0.15, 4.45))
	view_camera.look_at(target)

func _turn(amount: float) -> void:
	turn_angle = wrapf(turn_angle + amount, -PI, PI)
	actor.rotation.y = turn_angle

func _toggle_zoom() -> void:
	close_up = not close_up
	zoom_button.text = "Full body" if close_up else "Face close-up"
	_update_camera()

func _toggle_pose() -> void:
	still_pose = not still_pose
	actor.set_process(not still_pose)
	actor.set("reduced_motion", still_pose)
	if still_pose:
		actor.set("celebration", 0.0)
		actor.set("time_alive", 4.0)
		actor.call("_process", 0.0)
	pose_button.text = "Animate pose" if still_pose else "Pause pose"

func _wave() -> void:
	still_pose = false
	actor.set("reduced_motion", false)
	actor.set_process(true)
	actor.set("time_alive", 0.0)
	pose_button.text = "Pause pose"

func _input(event: InputEvent) -> void:
	if not visible or not (event is InputEventKey):
		return
	if not event.pressed or event.echo:
		return
	match event.keycode:
		KEY_ESCAPE, KEY_F2:
			close_view()
		KEY_LEFT:
			_turn(-PI / 6.0)
		KEY_RIGHT:
			_turn(PI / 6.0)
		KEY_C:
			_toggle_zoom()
		KEY_SPACE:
			_wave()
		_:
			return
	get_viewport().set_input_as_handled()

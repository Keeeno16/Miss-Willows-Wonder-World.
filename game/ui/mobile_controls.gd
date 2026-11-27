extends Control
## Independent touch IDs; buttons must not release the thumbstick.
signal direction_changed(direction: Vector2)
signal run_toggled(enabled: bool)
signal interact_requested
var enabled: bool = true
var run_selected: bool = false
var pointer_id: int = -1
var direction: Vector2 = Vector2.ZERO
var stick_center: Vector2 = Vector2.ZERO
var stick_radius: float = 66.0
var run_rect: Rect2
var talk_rect: Rect2
var dead_zone: float = 0.16

func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	resized.connect(_layout)
	_layout()

func _layout() -> void:
	stick_center = Vector2(106, size.y - 109)
	run_rect = Rect2(Vector2(size.x - 134, size.y - 206), Vector2(114, 68))
	talk_rect = Rect2(Vector2(size.x - 159, size.y - 113), Vector2(139, 86))
	queue_redraw()

func reset(emit_changes: bool = true) -> void:
	pointer_id = -1
	direction = Vector2.ZERO
	run_selected = false
	if emit_changes:
		direction_changed.emit(direction)
		run_toggled.emit(false)
	queue_redraw()

func set_enabled(value: bool) -> void:
	if enabled == value: return
	enabled = value
	if not enabled: reset()
	visible = value

func _point(point: Vector2) -> Vector2:
	return get_global_transform_with_canvas().affine_inverse() * point

func _stick(point: Vector2) -> void:
	var v: Vector2 = (point - stick_center) / stick_radius
	var amount: float = clampf((v.length() - dead_zone) / (1.0 - dead_zone), 0.0, 1.0)
	direction = v.normalized() * amount if amount > 0.0 else Vector2.ZERO
	direction_changed.emit(direction)
	queue_redraw()

func _press(index: int, point: Vector2) -> bool:
	if not enabled or not is_visible_in_tree(): return false
	if run_rect.has_point(point):
		run_selected = not run_selected
		run_toggled.emit(run_selected)
		queue_redraw()
		return true
	if talk_rect.has_point(point):
		interact_requested.emit()
		return true
	if pointer_id == -1 and point.distance_to(stick_center) <= stick_radius + 22.0:
		pointer_id = index
		_stick(point)
		return true
	return false

func _release(index: int) -> bool:
	if index != pointer_id or pointer_id == -1: return false
	pointer_id = -1
	direction = Vector2.ZERO
	direction_changed.emit(direction)
	queue_redraw()
	return true

func _input(event: InputEvent) -> void:
	if not enabled or not is_visible_in_tree(): return
	var handled: bool = false
	if event is InputEventScreenTouch:
		if event.pressed: handled = _press(event.index, _point(event.position))
		else: handled = _release(event.index)
	elif event is InputEventScreenDrag:
		if event.index == pointer_id:
			_stick(_point(event.position))
			handled = true
	elif event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT and event.device != -1:
		if event.pressed: handled = _press(-2, _point(event.position))
		else: handled = _release(-2)
	elif event is InputEventMouseMotion and pointer_id == -2 and event.device != -1:
		_stick(_point(event.position))
		handled = true
	if handled: get_viewport().set_input_as_handled()

func _round_rect(rect: Rect2, fill: Color, border: Color) -> void:
	var box := StyleBoxFlat.new()
	box.bg_color = fill
	box.border_color = border
	box.set_border_width_all(2)
	box.set_corner_radius_all(20)
	draw_style_box(box, rect)

func _center_text(rect: Rect2, text: String, font_size: int, ink: Color) -> void:
	var font: Font = ThemeDB.fallback_font
	var width: float = font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, font_size).x
	draw_string(font, Vector2(rect.get_center().x - width * 0.5, rect.get_center().y + font.get_ascent(font_size) * 0.32), text, HORIZONTAL_ALIGNMENT_LEFT, -1, font_size, ink)

func _draw() -> void:
	var ink := Color("2d5148")
	draw_circle(stick_center, stick_radius + 8, Color(0.10, 0.20, 0.16, 0.22))
	draw_circle(stick_center, stick_radius, Color(0.98, 0.95, 0.88, 0.90))
	draw_arc(stick_center, stick_radius, 0, TAU, 64, Color("bfcca9"), 3, true)
	for axis in [Vector2.UP, Vector2.DOWN, Vector2.LEFT, Vector2.RIGHT]:
		draw_line(stick_center + axis * 49, stick_center + axis * 57, ink, 3, true)
	draw_circle(stick_center + direction * 38, 28, Color("426e59"))
	draw_circle(stick_center + direction * 38, 20, Color("6c9572"))
	_center_text(Rect2(stick_center + Vector2(-70, 75), Vector2(140, 22)), "MOVE", 15, ink)
	_round_rect(run_rect, Color("cce4b5") if run_selected else Color("fff3db"), Color("9ab980"))
	_center_text(run_rect, "RUN ON" if run_selected else "RUN OFF", 18, ink)
	_round_rect(talk_rect, Color("f5d786"), Color("c49a45"))
	_center_text(talk_rect, "TALK / PLAY", 20, ink)

extends Control
# Drawn geometry avoids dependence on font coverage for a star glyph.
func _ready() -> void:
	custom_minimum_size = Vector2(30, 30)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
func _draw() -> void:
	var points := PackedVector2Array()
	var center := size * 0.5
	for i in range(10):
		var angle := -PI / 2.0 + i * PI / 5.0
		points.append(center + Vector2(cos(angle), sin(angle)) * (14.0 if i % 2 == 0 else 6.5))
	draw_colored_polygon(points, Color("d7a62d"))

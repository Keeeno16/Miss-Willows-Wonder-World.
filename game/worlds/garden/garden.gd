extends Node3D
## Garden-specific decoration and lighting. Other worlds own their own setup.
var session: Node
var life_time: float = 0.0
var material_cache: Dictionary = {}
var clouds: Array[Node3D] = []
var butterflies: Array[Node3D] = []

func setup(game_session: Node) -> void:
	session = game_session
	_setup_environment()
	_make_living_details()
	var sign := Label3D.new()
	sign.text = "WILLOW'S LEARNING COTTAGE"
	sign.font_size = 26
	sign.pixel_size = 0.0036
	sign.modulate = Color("fff4d9")
	sign.outline_size = 0
	sign.position = Vector3(-6.8, 2.995, -4.67)
	add_child(sign)

func _setup_environment() -> void:
	# Colors are calibrated for the Compatibility renderer. Keep lighting explicit;
	# don't compensate for broken GLB colors by overexposing the whole scene.
	var env := WorldEnvironment.new()
	env.name = "GardenDaylight"
	env.environment = preload("res://worlds/garden/daylight.tres")
	add_child(env)
	var sunlight := DirectionalLight3D.new()
	sunlight.name = "WarmAfternoon"
	sunlight.rotation_degrees = Vector3(-48, -32, 0)
	sunlight.light_color = Color("fff6e8")
	sunlight.light_energy = 0.78
	sunlight.light_specular = 0.25
	sunlight.shadow_enabled = true
	sunlight.directional_shadow_max_distance = 42.0
	add_child(sunlight)

func _material(color: Color) -> StandardMaterial3D:
	var key := color.to_html()
	if material_cache.has(key):
		return material_cache[key]
	var m := StandardMaterial3D.new()
	m.albedo_color = color
	m.roughness = 0.86
	material_cache[key] = m
	return m

func _sphere(parent: Node3D, radius: float, color: Color, pos: Vector3) -> MeshInstance3D:
	var mesh := MeshInstance3D.new()
	var shape := SphereMesh.new()
	shape.radius = radius
	shape.height = radius * 2.0
	mesh.mesh = shape
	mesh.material_override = _material(color)
	mesh.position = pos
	parent.add_child(mesh)
	return mesh

func _make_living_details() -> void:
	for i in range(5):
		var cloud := Node3D.new()
		cloud.position = Vector3(-22 + i * 10, 13 + (i % 2) * 2, -28 - (i % 3) * 6)
		add_child(cloud)
		for j in range(4):
			var puff := _sphere(cloud, 1.25 + float(j % 2) * 0.3, Color("f4eee0"), Vector3(j * 1.35, sin(j) * 0.35, 0))
			puff.scale = Vector3(1.25, 0.55, 0.80)
		clouds.append(cloud)
	for i in range(5):
		var butterfly := Node3D.new()
		butterfly.position = Vector3(-4 + i * 1.8, 1.7, -0.5 - i * 1.1)
		butterfly.set_meta("origin", butterfly.position)
		add_child(butterfly)
		for side in [-1, 1]:
			var wing := _sphere(butterfly, 0.15, Color("e6bc6c") if i % 2 == 0 else Color("bd9abc"), Vector3(side * 0.10, 0, 0))
			wing.scale = Vector3(1.0, 0.08, 0.67)
		butterflies.append(butterfly)

func _process(delta: float) -> void:
	if session == null: return
	life_time += delta
	if session.reduced_motion: return
	for i in range(clouds.size()):
		var cloud: Node3D = clouds[i]
		cloud.position.x += delta * 0.12
		if cloud.position.x > 35.0: cloud.position.x = -35.0
	for i in range(butterflies.size()):
		var butterfly: Node3D = butterflies[i]
		var origin: Vector3 = butterfly.get_meta("origin")
		var phase: float = life_time * 0.75 + i * 1.7
		butterfly.position = origin + Vector3(sin(phase) * 0.5, sin(phase * 2.0) * 0.16, cos(phase) * 0.35)
		butterfly.rotation.y = phase
		for j in range(butterfly.get_child_count()):
			var wing = butterfly.get_child(j) as Node3D
			wing.rotation.z = sin(life_time * 12.0 + i) * 0.8 * (-1.0 if j == 0 else 1.0)

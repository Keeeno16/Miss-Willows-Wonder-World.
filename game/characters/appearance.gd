extends RefCounted
## Appearance presets refer to existing models. A color change duplicates the
## material on this character, so NPCs and other explorers keep their own colors.
static func instantiate_preset(definition: Dictionary) -> Node3D:
	var scene := load(str(definition.scene)) as PackedScene
	if scene == null: return null
	var instance := scene.instantiate()
	if not instance is Node3D:
		instance.free(); return null
	var actor := instance as Node3D
	for override in definition.material_overrides:
		var mesh := actor.get_node_or_null(NodePath(override.node)) as MeshInstance3D
		var surface := int(override.surface)
		if mesh == null or mesh.mesh == null or surface >= mesh.mesh.get_surface_count():
			actor.free(); return null
		var original := mesh.get_active_material(surface) as StandardMaterial3D
		if original == null:
			actor.free(); return null
		var material := original.duplicate() as StandardMaterial3D
		material.albedo_color = Color(override.color)
		mesh.set_surface_override_material(surface, material)
	return actor

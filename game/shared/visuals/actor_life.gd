extends Node3D
## Original articulated mesh animation. No cloud services or animation add-ons.
@export_enum("teacher", "child", "bunny", "bird", "fox") var kind: String = "teacher"
var motion_amount: float = 0.0
var motion_speed: float = 1.0
var stride_phase: float = 0.0
var reduced_motion: bool = false
var time_alive: float = 0.0
var celebration: float = 0.0
var body: Node3D
var head: Node3D
var left_arm: Node3D
var right_arm: Node3D
var left_leg: Node3D
var right_leg: Node3D
var tail: Node3D
var left_eye: Node3D
var right_eye: Node3D

func _ready() -> void:
	body = find_child("Body", true, false) as Node3D
	head = find_child("Head", true, false) as Node3D
	left_arm = find_child("LeftArm", true, false) as Node3D
	right_arm = find_child("RightArm", true, false) as Node3D
	left_leg = find_child("LeftLeg", true, false) as Node3D
	right_leg = find_child("RightLeg", true, false) as Node3D
	tail = find_child("Tail", true, false) as Node3D
	left_eye = find_child("LeftEye", true, false) as Node3D
	right_eye = find_child("RightEye", true, false) as Node3D
	# Dephase friends without depending on real-world time.
	time_alive = float(kind.length()) * 0.41

func celebrate() -> void:
	celebration = 1.4

func _process(delta: float) -> void:
	time_alive += delta
	celebration = maxf(0.0, celebration - delta)
	if not is_instance_valid(body):
		return
	var wave: float = sin(time_alive * 2.0)
	# Integrate the phase so changing speed does not jump to another animation frame.
	stride_phase = fmod(stride_phase + delta * 9.0 * clampf(motion_speed, 0.5, 2.0), TAU)
	var step: float = sin(stride_phase) * clampf(motion_amount, 0.0, 1.0)
	body.position.y = 0.0 if reduced_motion else sin(time_alive * 2.0) * 0.012
	body.rotation.z = 0.0 if reduced_motion else wave * 0.012
	if is_instance_valid(head):
		head.rotation.y = 0.0 if reduced_motion else sin(time_alive * 0.65) * 0.07
		head.rotation.z = 0.0 if reduced_motion else wave * 0.018
	if kind == "child":
		body.position.y += absf(step) * (0.012 if reduced_motion else 0.035)
		if is_instance_valid(left_leg): left_leg.rotation.x = step * 0.58
		if is_instance_valid(right_leg): right_leg.rotation.x = -step * 0.58
		if is_instance_valid(left_arm): left_arm.rotation.x = -step * 0.42
		if is_instance_valid(right_arm): right_arm.rotation.x = step * 0.42
	elif kind == "teacher":
		if is_instance_valid(left_arm): left_arm.rotation.z = -0.10
		if is_instance_valid(right_arm):
			var phase: float = fmod(time_alive, 8.0)
			var greeting: float = 0.0
			if phase < 2.8 and not reduced_motion:
				greeting = sin(PI * phase / 2.8)
			right_arm.rotation.z = 0.12 + greeting * (2.30 + sin(time_alive * 9.0) * 0.15)
	elif kind == "bunny" and not reduced_motion:
		var hop_phase: float = fmod(time_alive, 6.0)
		if hop_phase < 1.0: body.position.y += sin(hop_phase * PI) * 0.18
		var ear = find_child("Ear-1", true, false) as Node3D
		if is_instance_valid(ear): ear.rotation.z = 0.12 + sin(time_alive * 1.7) * 0.045
	elif kind == "bird" and not reduced_motion:
		for side in [-1, 1]:
			var wing = find_child("Wing" + str(side), true, false) as Node3D
			if is_instance_valid(wing): wing.rotation.z = float(side) * (0.10 + sin(time_alive * 4.0) * 0.06)
	if is_instance_valid(tail):
		tail.rotation.y = 0.0 if reduced_motion else sin(time_alive * 2.1) * 0.22
	if is_instance_valid(left_eye) and is_instance_valid(right_eye):
		var blink: float = fmod(time_alive, 4.7)
		var openness: float = 1.0
		if blink < 0.16: openness = maxf(0.08, absf(blink - 0.08) / 0.08)
		left_eye.scale.y = openness
		right_eye.scale.y = openness
	if celebration > 0.0 and not reduced_motion:
		body.position.y += absf(sin(celebration * 6.0)) * 0.10
		if is_instance_valid(right_arm): right_arm.rotation.z = 2.2

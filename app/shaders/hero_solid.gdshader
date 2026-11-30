// Character shader, one-sided: heads, bodies, limbs, boots and tools (closed shapes wound outward
// by gen/hero_kit.py orient()), so no inner faces show and nothing flickers through.
// The model data winds triangles counter-clockwise seen from outside, and Godot treats clockwise
// as the front, so the outside is culled as "front" here: cull_front keeps the outer faces.
shader_type spatial;
render_mode diffuse_lambert, specular_disabled, cull_front;
#include "res://shaders/hero_core.gdshaderinc"

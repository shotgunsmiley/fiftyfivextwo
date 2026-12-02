// The ink edge round a flattened wardrobe piece: the piece again, a little fatter, in dark ink,
// drawn behind it (its back faces only), so every hat and cape gets the paper cut-out outline.
shader_type spatial;
render_mode unshaded, cull_front, specular_disabled;

uniform float grow = 0.011;

void vertex() {
	VERTEX += normalize(NORMAL) * grow;
}

void fragment() {
	ALBEDO = vec3(0.027, 0.012, 0.007);
}

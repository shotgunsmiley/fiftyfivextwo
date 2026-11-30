// fiftyfiveXtwo graphics polish (1.5): plain coloured blocks built in code (town projects,
// plaques, carts) get the same chunky pixel texture and matte finish as the generated models,
// projected in world space so boxes of any size line up. `ground_y` is where contact shade starts.
shader_type spatial;
render_mode diffuse_lambert, specular_disabled;

uniform sampler2D atlas : filter_nearest, repeat_disable;
uniform vec3 color : source_color = vec3(0.5);
uniform int tile = 2;
uniform float tex_scale = 1.6;
uniform float ground_y = 0.0;
uniform float ao = 1.0;

varying vec3 w_pos;
varying vec3 w_nrm;

void vertex() {
	w_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	w_nrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

vec3 tile_sample(vec2 uv) {
	vec2 cell = vec2(float(tile % 4), float(tile / 4));
	return texture(atlas, (cell + clamp(fract(uv), 0.002, 0.998)) * 0.25).rgb;
}

void fragment() {
	vec3 n = abs(w_nrm);
	n = pow(n, vec3(4.0));
	n /= (n.x + n.y + n.z + 0.0001);
	vec3 p = w_pos * tex_scale;
	vec3 t = tile_sample(p.zy) * n.x + tile_sample(p.xz) * n.y + tile_sample(p.xy) * n.z;
	vec3 base = color * t * 2.0;
	float contact = mix(0.62, 1.0, smoothstep(0.0, 0.9, w_pos.y - ground_y));
	base *= mix(1.0, contact, (1.0 - 0.7 * max(w_nrm.y, 0.0)) * ao);
	base *= mix(1.0, 0.72, smoothstep(-0.15, -0.65, w_nrm.y) * ao);
	ALBEDO = base;
}

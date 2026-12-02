// Paper people (paper style phase 3): every person is cut from one shared atlas of paper pieces.
// Skin, hair, shirt, trousers, accent and tool metal are painted white-based; the mask says which,
// and each person's own colours multiply them. Like the first paper miner, most of the colour is
// shown as painted (tinted by the time of day) and a smaller share is lit by the scene.
shader_type spatial;
render_mode cull_disabled, depth_draw_opaque, specular_disabled;

uniform sampler2D atlas : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D mask : filter_nearest, repeat_disable;
uniform vec3 tint : source_color = vec3(1.0);   // time of day (set with the sky)
uniform float painted = 0.72;
uniform float gain = 1.0;
uniform vec3 c_skin : source_color = vec3(0.88, 0.69, 0.54);
uniform vec3 c_hair : source_color = vec3(0.29, 0.2, 0.14);
uniform vec3 c_shirt : source_color = vec3(0.9, 0.85, 0.73);
uniform vec3 c_pants : source_color = vec3(0.31, 0.29, 0.26);
uniform vec3 c_accent : source_color = vec3(0.55, 0.29, 0.17);
uniform vec3 c_metal : source_color = vec3(0.55, 0.56, 0.58);

void fragment() {
	vec4 t = texture(atlas, UV);
	if (t.a < 0.5) {
		discard;
	}
	int slot = int(floor(texture(mask, UV).r * 255.0 / 32.0 + 0.5));
	vec3 k = vec3(1.0);
	if (slot == 1) { k = c_skin; }
	else if (slot == 2) { k = c_hair; }
	else if (slot == 3) { k = c_shirt; }
	else if (slot == 4) { k = c_pants; }
	else if (slot == 5) { k = c_accent; }
	else if (slot == 6) { k = c_metal; }
	vec3 c = t.rgb * k;
	ALBEDO = c * (1.0 - painted);
	EMISSION = c * tint * painted * gain;
	NORMAL = normalize(vec3(0.0, 0.35, 1.0));
	ROUGHNESS = 1.0;
}

void light() {
	float ndl = dot(NORMAL, LIGHT);
	float w = clamp((ndl + 0.6) / 1.6, 0.0, 1.0);
	DIFFUSE_LIGHT += LIGHT_COLOR * ATTENUATION * mix(0.5, 1.0, w) / PI;
}

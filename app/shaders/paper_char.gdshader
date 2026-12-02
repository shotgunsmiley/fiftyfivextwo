// Paper-cutout characters: the illustrated atlas, cut out with a hard alpha edge (opaque, so it
// sorts and hides behind buildings like any solid card). The painted shading lives in the art, so
// most of the colour is shown as painted (tinted by the time of day); a smaller share is lit by the
// scene so lamps and lanterns at night glow warm on the paper.
shader_type spatial;
render_mode cull_disabled, depth_draw_opaque, specular_disabled;

uniform sampler2D atlas : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec3 tint : source_color = vec3(1.0);   // time of day (set with the sky)
uniform float painted = 0.72;                   // share shown as painted; the rest is scene lit
uniform float gain = 1.0;

void fragment() {
	vec4 t = texture(atlas, UV);
	if (t.a < 0.5) {
		discard;
	}
	vec3 c = t.rgb;
	ALBEDO = c * (1.0 - painted);
	EMISSION = c * tint * painted * gain;
	// the card faces us, tipped up a little so the sky light reads from above
	NORMAL = normalize(vec3(0.0, 0.35, 1.0));
	ROUGHNESS = 1.0;
}

void light() {
	float ndl = dot(NORMAL, LIGHT);
	float w = clamp((ndl + 0.6) / 1.6, 0.0, 1.0);
	DIFFUSE_LIGHT += LIGHT_COLOR * ATTENUATION * mix(0.5, 1.0, w) / PI;
}

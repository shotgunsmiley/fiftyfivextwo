// fiftyfiveXtwo graphics polish (1.5): the glowing parts of models (crystals, lamps, fire, gems)
// and window glass. Unshaded, so they read as light sources. `boost` lifts them a little above
// white so the soft bloom picks them up; windows (vertex alpha < 1) are dark glass by day and a
// warm lamp-lit amber at night.
shader_type spatial;
render_mode unshaded, cull_disabled;

uniform float boost = 1.0;
uniform float night = 0.0;

void vertex() {
	COLOR.rgb = mix(pow((COLOR.rgb + vec3(0.055)) * (1.0 / (1.0 + 0.055)), vec3(2.4)), COLOR.rgb * (1.0 / 12.92), lessThan(COLOR.rgb, vec3(0.04045)));
}

void fragment() {
	if (COLOR.a < 0.9) {
		vec3 glass = vec3(0.035, 0.03, 0.028) + vec3(0.03, 0.035, 0.045) * (1.0 - night);
		ALBEDO = mix(glass, COLOR.rgb * 1.15, night);
	} else {
		ALBEDO = COLOR.rgb * boost;
	}
}

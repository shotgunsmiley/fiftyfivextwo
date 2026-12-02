// 1.6 skinned characters (char_kit.gd): two hand-painted 1024 atlases, per-look tints and baked AO.
// CUSTOM0 per vertex: r = tint slot (x32), g = baked ambient occlusion, b = atlas page, a = material (x32).
// Atlas alpha says how a texel is coloured: 1 = the vertex's tint slot (painted around mid grey, x2),
// 0.5 = the hair colour (brows), 0 = painted colour as is (leather, steel, eyes).
// Tints arrive already linear (char_kit.gd converts them; the Compatibility renderer does not convert
// colour uniforms). Smooth shading lit by the scene (sun, ambient, lamps), a gentle wrap so faces never go flat black,
// a little sheen on leather and steel, and the same time-of-day rim/fill hooks the old shaders had.
shader_type spatial;
render_mode diffuse_lambert, specular_schlick_ggx, cull_back;

uniform float form = 1.0;                                  // strength of the painted key light

uniform sampler2D atlas_skin : source_color, filter_linear_mipmap, repeat_disable;
uniform sampler2D atlas_gear : source_color, filter_linear_mipmap, repeat_disable;
uniform vec3 tint_skin = vec3(0.8, 0.6, 0.45);
uniform vec3 tint_hair = vec3(0.3, 0.2, 0.1);
uniform vec3 tint_shirt = vec3(0.7, 0.7, 0.65);
uniform vec3 tint_pants = vec3(0.3, 0.3, 0.4);
uniform vec3 tint_accent = vec3(0.6, 0.2, 0.15);
uniform vec3 tint_metal = vec3(0.6, 0.6, 0.62);
uniform float ao_strength = 0.85;
uniform float rim = 0.4;
uniform vec3 rim_color : source_color = vec3(1.0, 0.95, 0.85);
uniform float fill = 0.0;
uniform float spec_light = 1.0;
uniform int debug = 0;
// the town's sun + ambient add up to well over 1 at noon; scaling the albedo keeps skin and cloth
// from clipping to orange (world.gd sets it from the current light levels)
uniform float light_scale = 1.0;
uniform float day_fill = 0.0;                             // flat share of the daylight, so shadow sides stay soft

varying vec4 cu;

void vertex() {
	cu = CUSTOM0;
}

void fragment() {
	vec4 ts = texture(atlas_skin, UV);
	vec4 tg = texture(atlas_gear, UV);
	vec4 t = cu.b > 0.5 ? tg : ts;
	int slot = int(cu.r * 255.0 / 32.0 + 0.5);
	int mat = int(cu.a * 255.0 / 32.0 + 0.5);
	vec3 tint = vec3(0.5);
	if (slot == 1) { tint = tint_skin; }
	else if (slot == 2) { tint = tint_hair; }
	else if (slot == 3) { tint = tint_shirt; }
	else if (slot == 4) { tint = tint_pants; }
	else if (slot == 5) { tint = tint_accent; }
	else if (slot == 6) { tint = tint_metal; }
	float a = t.a;
	float w_raw = clamp(1.0 - 2.0 * a, 0.0, 1.0);
	float w_slot = clamp(2.0 * a - 1.0, 0.0, 1.0);
	float w_hair = 1.0 - w_raw - w_slot;
	// the Compatibility renderer converts neither textures nor colour uniforms: painted mid grey (0.5)
	// times 2 gives the tint back exactly
	vec3 col = t.rgb * w_raw + t.rgb * (2.0 * w_slot) * tint + t.rgb * (2.0 * w_hair) * tint_hair;
	float ao = mix(1.0, cu.g, ao_strength);
	col *= ao;
	// the classic character key light (as the 1.5 shaders): from the camera's upper left plus a soft
	// top light, so faces and fronts always read; the scene's sun and lamps then light that
	float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
	col = mix(vec3(lum), col, 0.92);
	float up = (INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).y;
	float ndl = dot(NORMAL, normalize(vec3(-0.45, 0.55, 0.7)));
	float k = smoothstep(-0.6, 0.2, ndl) * 0.5 + smoothstep(0.1, 0.8, ndl) * 0.5;
	float shade = mix(0.6, 1.0, k) * mix(0.86, 1.03, smoothstep(-0.6, 0.7, up));
	col *= mix(1.0, shade, form);
	if (mat == 3) {
		col *= 0.95 * mix(vec3(1.03, 0.9, 0.85), vec3(1.0), k);    // shaded skin warms, never greys
	}
	ALBEDO = col * light_scale;
	if (debug == 1) { ALBEDO = t.rgb; }
	if (debug == 5) { ALBEDO = tint * light_scale; }
	if (debug == 4) { ALBEDO = vec3(0.42) * mix(1.0, shade, form) * light_scale; }
	if (debug == 2) { ALBEDO = vec3(t.a); }
	if (debug == 3) { ALBEDO = cu.rgb; }
	// materials: 0 cloth, 1 leather, 2 metal, 3 skin, 4 hair
	float rough = 0.95;
	float spec = 0.06;
	if (mat == 1) { rough = 0.6; spec = 0.22; }
	else if (mat == 2) { rough = 0.5; spec = 0.3; }      // dark forged iron: the painted edge carries the shine
	else if (mat == 3) { rough = 0.75; spec = 0.1; }
	else if (mat == 4) { rough = 0.85; spec = 0.06; }   // hair: matte, so the crown never shows a hot spot
	ROUGHNESS = rough;
	SPECULAR = spec * spec_light * ao;
	RIM = rim * 0.35 * ao;
	RIM_TINT = 0.6;
	EMISSION = col * (fill * 0.9 + day_fill);
	if (debug == 4) { EMISSION = ALBEDO * day_fill / max(light_scale, 0.01); }   // grey clay keeps the same fill
	if (debug >= 6) { ALBEDO = vec3(0.0); SPECULAR = 0.0; RIM = 0.0; }
	if (debug == 6) { EMISSION = vec3(0.5); }
	if (debug == 7) { EMISSION = vec3(0.214); }
	if (debug == 8) { EMISSION = t.rgb; }
	if (debug == 9) { EMISSION = tint_skin; }
}

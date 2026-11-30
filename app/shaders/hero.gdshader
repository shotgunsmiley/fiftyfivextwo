// v1.2 character shader: flat vertex colours with soft (Gouraud-style) interpolated shading,
// matte, no textures. The kit meshes are drawn two-sided; normals turn toward the camera.
// 1.5 polish (same models, same palette):
//  * colours are calmed a touch so skin reads warm rather than orange under the town's colour
//    boost, and near-black cloth is lifted so folds, seams and trouser legs stay readable
//  * a soft key light from above the camera's left plus a top-light, so faces, noses, chests and
//    sleeves keep their planes under the town's flat ambient light (heads and shoulders catch the
//    light; chins, undersides and the far side fall into gentle shade)
//  * a thin rim of light around the silhouette, so people stand out from busy ground on a phone
// 1.5 character overhaul: each palette colour carries a material id in the vertex alpha (see MATS
// in model_data.gd), and the surface responds to it:
//  * skin: shadows warm toward red instead of going grey, so faces stay alive in shade
//  * cloth: a slow mottle and a fine weave, so shirts and trousers are not flat paint
//  * leather and hair: a soft, broad sheen; wood a faint one; metal a tight highlight and a sky tint
//  * eyes and the mouth line stay readable (less shading)
//  * at night a gentle fill keeps faces readable under the moon
shader_type spatial;
render_mode diffuse_lambert, specular_disabled, cull_disabled;

uniform float rim = 0.4;                                  // 0 turns the outline light off
uniform vec3 rim_color : source_color = vec3(1.0, 0.95, 0.85);
uniform float form = 1.0;                                  // strength of the top-light shaping
uniform float spec_light = 1.0;                            // highlight strength (lower at night)
uniform float fill = 0.0;                                  // night fill so faces stay readable

varying vec3 obj_pos;

float hash3(vec3 p) {
	p = fract(p * 0.3183099 + 0.1);
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

float vnoise(vec3 x) {
	vec3 i = floor(x);
	vec3 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash3(i), hash3(i + vec3(1, 0, 0)), f.x), mix(hash3(i + vec3(0, 1, 0)), hash3(i + vec3(1, 1, 0)), f.x), f.y),
		mix(mix(hash3(i + vec3(0, 0, 1)), hash3(i + vec3(1, 0, 1)), f.x), mix(hash3(i + vec3(0, 1, 1)), hash3(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}

void vertex() {
	obj_pos = VERTEX;
	COLOR.rgb = mix(pow((COLOR.rgb + vec3(0.055)) * (1.0 / (1.0 + 0.055)), vec3(2.4)), COLOR.rgb * (1.0 / 12.92), lessThan(COLOR.rgb, vec3(0.04045)));
}

void fragment() {
	vec3 nv = NORMAL;
	if (dot(nv, VIEW) < 0.0) {
		nv = -nv;
	}
	NORMAL = nv;
	vec3 col = COLOR.rgb;
	float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
	col = mix(vec3(lum), col, 0.85);
	col = col * 0.92 + vec3(0.02);
	int mat = int(COLOR.a * 16.0);
	float up = (INV_VIEW_MATRIX * vec4(nv, 0.0)).y;
	vec3 kl = normalize(vec3(-0.45, 0.55, 0.7));
	float ndl = dot(nv, kl);
	float key = ndl * 0.5 + 0.5;
	float shape = mix(0.66, 1.1, key) * mix(0.86, 1.04, smoothstep(-0.65, 0.75, up));
	if (mat == 14) {
		shape = mix(1.0, shape, 0.35);          // eyes and mouth line: keep them readable
	}
	col *= mix(1.0, shape, form);
	if (mat == 0) {
		// skin: the shadow side warms toward red (light scattering under the skin)
		col *= mix(vec3(1.04, 0.86, 0.8), vec3(1.0), smoothstep(-0.35, 0.45, ndl));
	} else if (mat == 1) {
		// cloth: a slow mottle plus a fine weave
		float n = vnoise(obj_pos * 26.0) * 0.7 + vnoise(obj_pos * 90.0) * 0.3;
		col *= 0.92 + 0.14 * n;
	} else if (mat == 10) {
		col *= 0.95 + 0.1 * vnoise(obj_pos * 60.0);
	}
	col += col * fill * (mat == 0 ? 1.3 : 1.0);
	ALBEDO = col;
	ROUGHNESS = 1.0;
	float edge = pow(1.0 - clamp(dot(nv, VIEW), 0.0, 1.0), 2.5);
	// fake highlights from the key light (the kit is matte under the real lights)
	float nh = max(dot(nv, normalize(kl + VIEW)), 0.0);
	vec3 spec = vec3(0.0);
	if (mat == 8) {
		spec = (pow(nh, 28.0) * 0.6 + 0.06 * smoothstep(0.2, 0.9, up)) * mix(vec3(1.0), COLOR.rgb * 1.6, 0.35);
	} else if (mat == 10) {
		spec = vec3(pow(nh, 10.0) * 0.1);
	} else if (mat == 11) {
		spec = vec3(pow(nh, 14.0) * 0.08) * (0.6 + col);
	} else if (mat == 2) {
		spec = vec3(pow(nh, 8.0) * 0.035);
	} else if (mat == 0) {
		spec = vec3(pow(nh, 16.0) * 0.035);
	}
	EMISSION = rim_color * (edge * rim * (0.12 + lum * 0.6) + spec * spec_light);
}

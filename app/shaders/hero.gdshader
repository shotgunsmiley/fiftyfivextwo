// v1.2 character shader: flat vertex colours with soft (Gouraud-style) interpolated shading,
// matte, no textures. The kit meshes are drawn two-sided; normals turn toward the camera.
// 1.5 polish (same models, same palette):
//  * colours are calmed a touch so skin reads warm rather than orange under the town's colour
//    boost, and near-black cloth is lifted so folds, seams and trouser legs stay readable
//  * a soft key light from above the camera's left plus a top-light, so faces, noses, chests and
//    sleeves keep their planes under the town's flat ambient light (heads and shoulders catch the
//    light; chins, undersides and the far side fall into gentle shade)
//  * a thin rim of light around the silhouette, so people stand out from busy ground on a phone
shader_type spatial;
render_mode diffuse_lambert, specular_disabled, cull_disabled;

uniform float rim = 0.4;                                  // 0 turns the outline light off
uniform vec3 rim_color : source_color = vec3(1.0, 0.95, 0.85);
uniform float form = 1.0;                                  // strength of the top-light shaping

void vertex() {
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
	float up = (INV_VIEW_MATRIX * vec4(nv, 0.0)).y;
	float key = dot(nv, normalize(vec3(-0.45, 0.55, 0.7))) * 0.5 + 0.5;
	float shape = mix(0.66, 1.1, key) * mix(0.86, 1.04, smoothstep(-0.65, 0.75, up));
	col *= mix(1.0, shape, form);
	ALBEDO = col;
	ROUGHNESS = 1.0;
	float edge = pow(1.0 - clamp(dot(nv, VIEW), 0.0, 1.0), 2.5);
	EMISSION = rim_color * edge * rim * (0.12 + lum * 0.6);
}

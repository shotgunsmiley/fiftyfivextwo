// Shared body of the character shaders (hero.gdshader two-sided, hero_solid.gdshader one-sided).
// Classic-era look: every face is flat (one normal per triangle), lit by a key light from the
// camera's upper left and a soft top light, in clean steps rather than soft gradients. Vertex
// colours only, no textures or UVs. The material id rides in the vertex alpha (MATS in model_data.gd).
uniform float rim = 0.4;                                   // kept for the sky hook; unused
uniform vec3 rim_color : source_color = vec3(1.0, 0.95, 0.85);
uniform float form = 1.0;                                  // strength of the facet shading
uniform float spec_light = 1.0;                            // kept for the sky hook; unused
uniform float fill = 0.0;                                  // night floor so faces stay readable

void vertex() {
	COLOR.rgb = mix(pow((COLOR.rgb + vec3(0.055)) * (1.0 / (1.0 + 0.055)), vec3(2.4)), COLOR.rgb * (1.0 / 12.92), lessThan(COLOR.rgb, vec3(0.04045)));
}

void fragment() {
	vec3 nv = NORMAL;
	if (dot(nv, VIEW) < 0.0) {
		nv = -nv;
	}
	NORMAL = nv;
	int mat = int(COLOR.a * 16.0);
	vec3 col = COLOR.rgb;
	float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
	col = mix(vec3(lum), col, 0.9);
	float up = (INV_VIEW_MATRIX * vec4(nv, 0.0)).y;
	float ndl = dot(nv, normalize(vec3(-0.45, 0.55, 0.7)));
	// three soft steps: lit, half, shade -> crisp facets without a cartoon outline
	float k = smoothstep(-0.35, 0.05, ndl) * 0.45 + smoothstep(0.25, 0.6, ndl) * 0.55;
	float shade = mix(0.6, 1.1, k) * mix(0.88, 1.03, smoothstep(-0.5, 0.6, up));
	if (mat == 14) {
		shade = mix(1.0, shade, 0.3);           // eyes and the mouth line stay readable
	}
	col *= mix(1.0, shade, form);
	if (mat == 0) {
		col *= mix(vec3(1.03, 0.88, 0.82), vec3(1.0), k);   // skin shade warms toward red, never grey
	}
	col += col * fill * (mat == 0 ? 1.2 : 1.0);
	ALBEDO = col;
	ROUGHNESS = 1.0;
}

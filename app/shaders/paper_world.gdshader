// Paper style world shader (prototype): the same models, colours and material ids as world.gdshader,
// painted like a storybook diorama. Each material id gets a hand-inked paper pattern (flagstones,
// planks, cut stone, shingles, thatch, grass tufts) from paper_tiles, projected from three sides.
// Light falls in two soft painted steps with warm shade, colours are lifted toward matte card, and
// the town ground's zones (grass, path, cobble, sand) meet in crisp cut-paper edges with an ink line.
// Everything else (wind sway, snow, ground zones, corner shade, monster flash) works as before.
shader_type spatial;
render_mode specular_disabled, cull_disabled;

uniform sampler2DArray tiles : filter_linear_mipmap_anisotropic, repeat_enable;
uniform float snow = 0.0;
uniform float wind = 1.0;
uniform bool is_hero = false;
uniform float flash = 0.0;
uniform vec3 tint = vec3(1.0);
uniform sampler2D noise : filter_linear_mipmap, repeat_enable;
uniform bool is_ground = false;
uniform float ao = 1.0;
uniform float detail = 1.0;
uniform float lift = 1.0;           // 0 = classic colours, 1 = lighter matte paper colours

varying vec3 obj_pos;
varying vec3 obj_nrm;
varying flat int mat_id;
varying vec3 w_pos;
varying float h_obj;

// metres per tile, by material id: plain cloth wood stone cobble foliage dirt roof
//                                    metal plaster leather hair thatch ore sand blocks
const float SIZE[16] = float[](3.0, 1.0, 2.2, 2.4, 2.8, 1.6, 3.2, 2.0, 2.0, 3.0, 1.5, 2.6, 2.0, 2.0, 3.0, 2.0);

void vertex() {
	obj_pos = VERTEX;
	obj_nrm = NORMAL;
	mat_id = int(COLOR.a * 16.0);
	w_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	h_obj = w_pos.y - NODE_POSITION_WORLD.y;
	if (mat_id == 5 && !is_hero && VERTEX.y > 1.0) {
		vec3 w = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
		float k = (VERTEX.y - 1.0) * 0.035 * wind;
		VERTEX.x += sin(TIME * 1.3 + w.x * 0.4 + w.z * 0.3) * k;
		VERTEX.z += cos(TIME * 1.1 + w.z * 0.5) * k * 0.6;
	}
	COLOR.rgb = mix(pow((COLOR.rgb + vec3(0.055)) * (1.0 / (1.0 + 0.055)), vec3(2.4)), COLOR.rgb * (1.0 / 12.92), lessThan(COLOR.rgb, vec3(0.04045)));
}

float tile(vec2 p, int id) {
	return texture(tiles, vec3(p / SIZE[id], float(id))).r;
}

// grey 0.5 = the paint colour as is; the tile values are stored as sRGB greys
float mulv(float g) {
	return g * 2.0;
}

void fragment() {
	vec3 nv = NORMAL;
	if (dot(nv, VIEW) < 0.0) {
		nv = -nv;
	}
	NORMAL = nv;
	vec3 base = COLOR.rgb;
	float up = (INV_VIEW_MATRIX * vec4(nv, 0.0)).y;
	float ink = 0.0;
	if (is_ground) {
		vec3 srgb = sqrt(max(base, vec3(0.0)));
		float lum = dot(srgb, vec3(0.3, 0.59, 0.11));
		float mx = max(srgb.r, max(srgb.g, srgb.b));
		float sat = (mx - min(srgb.r, min(srgb.g, srgb.b))) / max(mx, 0.001);
		vec3 nz = texture(noise, w_pos.xz * 0.045).rgb;
		float fine = texture(noise, w_pos.xz * 0.23).g;
		float jit = (fine - 0.5) * 0.04 + (nz.r - 0.5) * 0.05;
		// soft zone weights as before, then cut crisp like paper with an inked edge
		float g = smoothstep(-0.01, 0.025, srgb.g - max(srgb.r, srgb.b) + jit);
		float s = (1.0 - g) * smoothstep(0.6, 0.68, lum + jit);
		float c = (1.0 - g - s) * (1.0 - smoothstep(0.1, 0.2, sat + jit));
		float eg = abs(g - 0.5) / max(fwidth(g), 0.0005);
		ink = 1.0 - smoothstep(0.8, 2.0, eg);
		float wg = step(0.5, g);
		float ws = (1.0 - wg) * step(0.5, s);
		float wc = (1.0 - wg - ws) * step(0.5, c);
		float wd = max(0.0, 1.0 - wg - ws - wc);
		vec2 p = w_pos.xz;
		int id = wg > 0.5 ? 11 : (ws > 0.5 ? 14 : (wc > 0.5 ? 4 : 6));   // 11: the paper set's grass
		float t = mulv(tile(p, id));
		// the grass is a separate sheet: a pale cut rim just inside its edge
		float rim = wg * (1.0 - smoothstep(2.0, 5.0, eg));
		base *= t;
		base *= mix(1.0, mix(0.9, 1.08, nz.r), wg + wd * 0.5);
		base = mix(base, base * vec3(1.1, 1.05, 0.75), wg * smoothstep(0.6, 0.85, nz.b) * 0.45);
		base = mix(base, base * 1.35 + vec3(0.02), rim * 0.6);
	} else if (mat_id >= 0) {
		vec3 n = abs(normalize(obj_nrm));
		n = pow(n, vec3(6.0));
		n /= (n.x + n.y + n.z + 0.0001);
		vec3 p = obj_pos;
		float t = tile(p.zy, mat_id) * n.x + tile(p.xz, mat_id) * n.y + tile(p.xy, mat_id) * n.z;
		base *= mulv(t);
		if (mat_id == 5) {
			base *= vec3(1.25, 1.32, 0.95);     // leaves: sunnier, like cut green card
		}
	}
	if (!is_hero && snow > 0.0) {
		float s = clamp((up - 0.55) * 3.0, 0.0, 1.0) * snow;
		base = mix(base, vec3(0.86, 0.9, 0.95), s);
	}
	if (!is_ground && !is_hero && ao > 0.0) {
		float contact = mix(0.62, 1.0, smoothstep(0.0, 0.9, h_obj));
		base *= mix(1.0, contact, (1.0 - 0.7 * max(up, 0.0)) * ao);
		base *= mix(1.0, 0.72, smoothstep(-0.15, -0.65, up) * ao);
	}
	// matte card colours: a touch lighter and softer than the classic palette
	float l = dot(base, vec3(0.2126, 0.7152, 0.0722));
	vec3 card = mix(base, vec3(l), 0.16) * 1.3 + vec3(0.012, 0.01, 0.006);
	base = mix(base, card, lift);
	base = mix(base, vec3(0.045, 0.03, 0.02), ink * 0.85);
	ALBEDO = mix(base * tint, vec3(1.0), flash);
	EMISSION = vec3(flash * 0.6);
	ROUGHNESS = 1.0;
}

// two soft painted steps; the shade side keeps a warm share of the light so it never goes grey
void light() {
	float ndl = dot(NORMAL, LIGHT);
	float k = smoothstep(-0.05, 0.2, ndl) * 0.75 + smoothstep(0.45, 0.7, ndl) * 0.25;
	vec3 lc = LIGHT_COLOR * ATTENUATION;
	DIFFUSE_LIGHT += mix(lc * vec3(0.32, 0.26, 0.22), lc, k) / PI;
}

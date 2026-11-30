// fiftyfiveXtwo v5 world shader: 2007-era chunky pixel textures without UV maps.
// Each vertex colour's alpha holds a material id (see gen/models.py MAT_OF); the shader
// projects that tile of the texture atlas onto the model from three sides (triplanar)
// and multiplies it with the colour. Leaves sway in the wind and winter adds snow on top.
shader_type spatial;
render_mode diffuse_lambert, specular_disabled, cull_disabled;

uniform sampler2D atlas : filter_nearest, repeat_disable;
uniform float tex_scale = 1.6;      // tiles per metre
uniform float snow = 0.0;           // 0..1, winter coverage on upward faces
uniform float wind = 1.0;
uniform bool is_hero = false;
uniform float flash = 0.0;          // v5.5: monsters flash white when hit
uniform vec3 tint = vec3(1.0);      // v5.5: stone skin, rage, etc.
// graphics polish (1.5): broad ground variation, textures picked per ground zone, fake corner AO
uniform sampler2D noise : filter_linear_mipmap, repeat_enable;
uniform bool is_ground = false;     // the town's terrain mesh: grass / dirt / cobble / sand by colour
uniform float ao = 1.0;             // 0 turns the corner darkening off
uniform float detail = 1.0;         // 0 on LOW graphics: one texture sample on the ground

varying vec3 obj_pos;
varying vec3 obj_nrm;
varying flat int mat_id;
varying vec3 w_pos;
varying float h_obj;                // height above the object's own origin (its foot on the ground)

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

vec3 tile_sample(vec2 uv, int id) {
	vec2 cell = vec2(float(id % 4), float(id / 4));
	vec2 f = fract(uv);
	return texture(atlas, (cell + clamp(f, 0.002, 0.998)) * 0.25).rgb;
}

void fragment() {
	// The generated models do not all share one triangle winding, so orient every
	// normal toward the camera: a surface you can see always faces you.
	vec3 nv = NORMAL;
	if (dot(nv, VIEW) < 0.0) {
		nv = -nv;
	}
	NORMAL = nv;
	vec3 base = COLOR.rgb;
	float up = (INV_VIEW_MATRIX * vec4(nv, 0.0)).y;
	if (is_ground) {
		// Pick the texture by what the ground is (green grass, warm dirt, grey cobble, pale sand),
		// with noise nudging the borders so zones blend in an uneven line instead of a hard cut.
		vec3 srgb = sqrt(max(base, vec3(0.0)));
		float lum = dot(srgb, vec3(0.3, 0.59, 0.11));
		float mx = max(srgb.r, max(srgb.g, srgb.b));
		float sat = (mx - min(srgb.r, min(srgb.g, srgb.b))) / max(mx, 0.001);
		vec3 nz = texture(noise, w_pos.xz * 0.045).rgb;
		float fine = texture(noise, w_pos.xz * 0.23).g;
		float jit = (fine - 0.5) * 0.05 + (nz.r - 0.5) * 0.035;
		float wg = smoothstep(-0.01, 0.025, srgb.g - max(srgb.r, srgb.b) + jit);
		float ws = (1.0 - wg) * smoothstep(0.6, 0.68, lum + jit);
		float wc = (1.0 - wg - ws) * (1.0 - smoothstep(0.1, 0.2, sat + jit));
		float wd = max(0.0, 1.0 - wg - ws - wc);
		vec2 p = w_pos.xz * tex_scale;
		vec3 t;
		if (detail > 0.5) {
			t = tile_sample(p, 5) * wg + tile_sample(p, 14) * ws + tile_sample(p, 4) * wc + tile_sample(p, 6) * wd;
		} else {
			t = tile_sample(p, wg > 0.5 ? 5 : (ws > 0.5 ? 14 : (wc > 0.5 ? 4 : 6)));
		}
		base *= t * 2.0;
		// broad light and dark patches in the grass, a few sun-dried ones, worn dirt
		base *= mix(1.0, mix(0.84, 1.12, nz.r), wg + wd * 0.5);
		base = mix(base, base * vec3(1.14, 1.06, 0.66), wg * smoothstep(0.6, 0.85, nz.b) * 0.55);
		base *= mix(1.0, mix(0.92, 1.06, fine), wd + wc);
	} else if (mat_id > 0) {
		vec3 n = abs(normalize(obj_nrm));
		n = pow(n, vec3(4.0));
		n /= (n.x + n.y + n.z + 0.0001);
		vec3 p = obj_pos * tex_scale;
		vec3 t = tile_sample(p.zy, mat_id) * n.x + tile_sample(p.xz, mat_id) * n.y + tile_sample(p.xy, mat_id) * n.z;
		base *= t * 2.0;
	}
	if (!is_hero && snow > 0.0) {
		float up = (INV_VIEW_MATRIX * vec4(nv, 0.0)).y;
		float s = clamp((up - 0.55) * 3.0, 0.0, 1.0) * snow;
		base = mix(base, vec3(0.86, 0.9, 0.95), s);
	}
	if (!is_ground && !is_hero && ao > 0.0) {
		// fake ambient occlusion: walls darken where they meet the ground, and the
		// undersides of roofs, eaves and benches stay in shade
		float contact = mix(0.6, 1.0, smoothstep(0.0, 0.9, h_obj));
		base *= mix(1.0, contact, (1.0 - 0.7 * max(up, 0.0)) * ao);
		base *= mix(1.0, 0.7, smoothstep(-0.15, -0.65, up) * ao);
	}
	ALBEDO = mix(base * tint, vec3(1.0), flash);
	EMISSION = vec3(flash * 0.6);
}

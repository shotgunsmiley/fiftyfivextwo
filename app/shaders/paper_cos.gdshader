// Wardrobe pieces on paper people: the generated 3D hats, capes, vests and picks are pressed flat
// onto the paper card (paper_hero.gd squashes their depth) and painted like the cut-outs: flat
// colour in two soft steps from a fixed painted light, shown mostly as painted like the paper.
shader_type spatial;
render_mode cull_disabled, specular_disabled;

uniform vec3 tint : source_color = vec3(1.0);
uniform float painted = 0.72;
uniform float gain = 1.8;           // the painted pieces read as bright as the classic lit ones

varying vec3 n_obj;

void vertex() {
	n_obj = normalize(NORMAL);
}

void fragment() {
	vec3 c = pow(COLOR.rgb, vec3(2.2));
	vec3 L = normalize(vec3(-0.45, 0.55, 0.7));
	float ndl = dot(normalize(n_obj), L);
	float k = 0.74 + 0.2 * smoothstep(-0.2, 0.25, ndl) + 0.08 * smoothstep(0.55, 0.85, ndl);
	c *= k;
	ALBEDO = c * (1.0 - painted);
	EMISSION = c * tint * painted * gain;
	NORMAL = normalize(vec3(0.0, 0.35, 1.0));
	ROUGHNESS = 1.0;
}

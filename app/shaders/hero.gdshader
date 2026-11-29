// v1.2 character shader: flat vertex colours with soft (Gouraud-style) interpolated shading,
// matte, no textures. The kit meshes are drawn two-sided; normals turn toward the camera.
shader_type spatial;
render_mode diffuse_lambert, specular_disabled, cull_disabled;

void vertex() {
	COLOR.rgb = mix(pow((COLOR.rgb + vec3(0.055)) * (1.0 / (1.0 + 0.055)), vec3(2.4)), COLOR.rgb * (1.0 / 12.92), lessThan(COLOR.rgb, vec3(0.04045)));
}

void fragment() {
	vec3 nv = NORMAL;
	if (dot(nv, VIEW) < 0.0) {
		nv = -nv;
	}
	NORMAL = nv;
	ALBEDO = COLOR.rgb;
	ROUGHNESS = 1.0;
}

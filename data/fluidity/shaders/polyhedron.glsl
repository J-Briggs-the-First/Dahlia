// A star in a cube: the two tetrahedra that fit inside a cube (Kepler's
// stella octangula), drawn as wireframes and turning in 3D. The cube's edges
// are dashed. Perspective makes the near edges larger. It turns whole turns
// per loop: seamless.
//
// Physics: P_SPIN, P_TILT, P_PERSPECTIVE
// Colours: u_c0 background, u_c1 the cube, u_c2 the star's far edges, u_c3 near edges

vec2 project(vec3 v, float ang, float persp) {
    float c = cos(ang);
    float s = sin(ang);
    v = vec3(c * v.x + s * v.z, v.y, -s * v.x + c * v.z);
    float t = P_TILT * 0.6 + 0.15 * sin(ang);
    v = vec3(v.x, cos(t) * v.y - sin(t) * v.z, sin(t) * v.y + cos(t) * v.z);
    return v.xy / (1.0 + v.z * 0.25 * persp);
}

float edge(vec2 p, vec3 a, vec3 b, float ang, float persp) {
    return fl_seg(p, project(a, ang, persp), project(b, ang, persp));
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU * floor(P_SPIN + 0.5);
    vec2 p = fl_space(uv) / u_scale * 4.0;
    p.y = -p.y;
    float persp = P_PERSPECTIVE;
    float px = 4.0 / u_res.y * u_scale;
    // the star: two tetrahedra on alternate corners of the cube
    float star = 1e9;
    for (int t = 0; t < 2; t++) {
        float sg = t == 0 ? 1.0 : -1.0;
        vec3 a = vec3(1.0, 1.0, 1.0) * sg;
        vec3 b = vec3(1.0, -1.0, -1.0) * sg;
        vec3 c = vec3(-1.0, 1.0, -1.0) * sg;
        vec3 d = vec3(-1.0, -1.0, 1.0) * sg;
        star = min(star, edge(p, a, b, ang, persp));
        star = min(star, edge(p, a, c, ang, persp));
        star = min(star, edge(p, a, d, ang, persp));
        star = min(star, edge(p, b, c, ang, persp));
        star = min(star, edge(p, b, d, ang, persp));
        star = min(star, edge(p, c, d, ang, persp));
    }
    // the cube: its twelve edges, dashed
    float cube = 1e9;
    for (int e = 0; e < 12; e++) {
        float fe = float(e);
        float axis = floor(fe / 4.0);
        float k = mod(fe, 4.0);
        vec2 o = vec2(mod(k, 2.0) * 2.0 - 1.0, floor(k / 2.0) * 2.0 - 1.0);
        vec3 a;
        vec3 b;
        if (axis < 0.5) { a = vec3(-1.0, o); b = vec3(1.0, o); }
        else if (axis < 1.5) { a = vec3(o.x, -1.0, o.y); b = vec3(o.x, 1.0, o.y); }
        else { a = vec3(o, -1.0); b = vec3(o, 1.0); }
        vec2 a2 = project(a, ang, persp);
        vec2 b2 = project(b, ang, persp);
        float d = fl_seg(p, a2, b2);
        float along = dot(p - a2, b2 - a2) / max(dot(b2 - a2, b2 - a2), 1e-6);
        float dash = step(0.5, fract(along * 9.0));
        cube = min(cube, d + (1.0 - dash) * 1e3);
    }
    vec3 col = u_c0;
    col = mix(col, u_c1, smoothstep(px * 1.6, px * 0.4, cube) * 0.7);
    col = mix(col, mix(u_c2, u_c3, 0.6), smoothstep(px * 2.4, px * 0.6, star) * u_intensity);
    return vec4(col, 1.0);
}

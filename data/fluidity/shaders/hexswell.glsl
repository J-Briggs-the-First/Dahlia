// Hex swell: a hexagonal lattice stretching to the horizon, with a swell
// passing under it. The bump is a travelling wave: it lifts the lattice
// where it passes and the cells there catch the light. It circles round
// whole times per loop: seamless.
//
// Physics: P_SWELL, P_CELLSIZE, P_PATH
// Colours: u_c0 sky, u_c1 far lattice, u_c2 near lattice, u_c3 the crest

// distance to the edges of a hexagonal tiling (hex size 1)
float hex_edges(vec2 p) {
    vec2 s = vec2(1.0, 1.7320508);
    vec2 a = mod(p, s) - s * 0.5;
    vec2 b = mod(p + s * 0.5, s) - s * 0.5;
    vec2 g = dot(a, a) < dot(b, b) ? a : b;
    g = abs(g);
    return 0.5 - max(dot(g, normalize(s)), g.x);
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    float horizon = 0.22;
    float y = uv.y - horizon;
    if (y <= 0.0)
        return vec4(mix(u_c0, u_c1 * 0.4, smoothstep(-0.2, 0.0, y)), 1.0);
    float aspect = u_res.x / u_res.y;
    vec2 q;
    float h = 0.0;
    vec2 c = vec2(sin(ang) * 1.6, 3.0 + cos(ang) * 1.4) * P_PATH;   // where the swell is
    // where the lifted surface meets this pixel: two refinements of the lift
    for (int i = 0; i < 2; i++) {
        float yy = max(y + h * 0.12, 0.003);
        float dist = 1.0 / yy;
        q = vec2((uv.x - 0.5) * aspect * dist, dist) * 0.4 * u_scale;
        vec2 d = q - c * u_scale * 0.4;
        h = P_SWELL * exp(-dot(d, d) * 0.35);
    }
    float e = hex_edges(q / P_CELLSIZE);
    float far = smoothstep(0.0, 0.6, y);
    float px = 0.02 + 0.12 * (1.0 - far);
    float line = smoothstep(px, 0.0, e);
    vec3 lattice = mix(u_c1, u_c2, far);
    lattice = mix(lattice, u_c3, smoothstep(0.1, 0.9, h / max(P_SWELL, 0.01)));
    vec3 col = u_c0 * 0.3 + lattice * line * (0.4 + 0.6 * far) * u_intensity;
    col += u_c3 * h * 0.08;
    return vec4(col, 1.0);
}

// Metaballs: blobs that merge and split like drops of mercury. Each ball
// adds r²/d² to a field (the potential of a point charge in 2D, a classic of
// early computer graphics); where the sum passes 1 is the surface. The balls
// circle on paths with whole-number frequencies, so the dance loops exactly.
//
// Physics: P_BALLS, P_SIZE, P_GLOW
// Colours: u_c0 background, u_c1 glow, u_c2 → u_c3 the blobs, dark to bright

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv) / u_scale * 2.4;
    float field = 0.0;
    float nb = floor(P_BALLS + 0.5);
    for (int i = 0; i < 8; i++) {
        float fi = float(i);
        if (fi >= nb) break;
        vec2 h = fl_hash2(vec2(fi, 3.0));
        float a = 1.0 + floor(h.x * 3.0);
        float b = 1.0 + floor(h.y * 3.0);
        vec2 c = vec2(1.1 * sin(a * ang + fi * 2.1), 0.7 * cos(b * ang + fi * 1.3));
        float r = 0.32 * P_SIZE * (0.7 + 0.6 * fl_hash(vec2(fi, 9.0)));
        vec2 d = p - c;
        field += r * r / max(dot(d, d), 1e-4);
    }
    float inside = smoothstep(0.95, 1.05, field);
    float rim = smoothstep(1.4, 1.0, field) * inside;
    vec3 col = u_c0 + u_c1 * smoothstep(0.2, 1.0, field) * 0.5 * P_GLOW;
    vec3 blob = mix(u_c2, u_c3, smoothstep(1.0, 3.5, field));
    col = mix(col, blob + u_c3 * rim * 0.3, inside * u_intensity);
    return vec4(col, 1.0);
}

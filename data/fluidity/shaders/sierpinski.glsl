// Sierpiński zoom: the triangle made of three half-size copies of itself,
// for ever. Zooming into a corner by a factor of two shows exactly the same
// picture again, so one loop zooms in by exactly two (and turns whole
// turns), and the end of the loop is its beginning. The colour tells how many
// levels down each hole was found.
//
// Physics: P_SPIN, P_DEPTH, P_GLOW
// Colours: u_c0 background, u_c1 → u_c3 the triangles by level

vec4 fl_main(vec2 uv) {
    vec2 p = fl_space(uv) / u_scale * 2.2;
    p.y = -p.y;                                               // y up
    float aspect = u_res.x / u_res.y;
    // the corner we zoom into sits near the bottom left of the screen
    p += vec2(0.95 * aspect, 0.95);
    float spin = floor(P_SPIN + 0.5);
    // (scaled so the whole screen lies inside the triangle: its far edge must
    // never show, or zooming by two would move it)
    p = fl_rot(p, -u_phase * TAU * spin) * exp2(-u_phase) * 0.14;   // in by two per loop
    // into the triangle's own coordinates: u along the base, v up the left side
    vec2 t = vec2(p.x - p.y * 0.57735, p.y * 1.1547);
    float level = 0.0;
    float inside = 1.0;
    if (t.x < 0.0 || t.y < 0.0 || t.x + t.y > 1.0) inside = 0.0;
    vec2 w = t;
    float levels = floor(P_DEPTH + 0.5);
    for (int i = 0; i < 12; i++) {
        if (float(i) >= levels + 1.0 || inside < 0.5) break;
        w *= 2.0;
        if (w.x >= 1.0) w.x -= 1.0;
        else if (w.y >= 1.0) w.y -= 1.0;
        else if (w.x + w.y > 1.0) { inside = 0.0; level = float(i); }
    }
    // a hole found L levels down at the end of the loop is the one found L-1
    // down at its start (the zoom has doubled it): colour by L minus the zoom
    float e = level - u_phase;
    vec3 tri = fl_ramp(0.33 + 0.67 * (0.5 + 0.5 * cos(e * 1.3)));
    float shown = smoothstep(levels, levels - 1.0, e);   // the deepest level fades in
    vec3 solid = mix(u_c0, u_c3, 0.9);
    vec3 col = mix(u_c0, solid, inside);
    float hole = (1.0 - inside) * step(0.0, t.x) * step(0.0, t.y) * step(t.x + t.y, 1.0);
    col = mix(col, mix(solid, tri * (0.55 + 0.45 * P_GLOW), shown), hole);
    return vec4(col * u_intensity, 1.0);
}

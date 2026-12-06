// Leaves rustling in the wind, with sunlight (u_c3) coming through the gaps.
// Three layers of leaves (dark u_c0 → u_c1 → light u_c2), each leaf an
// ellipse in its own cell that sways and flutters on its own whole-number
// rhythm, so the canopy never moves in step and still loops exactly.

vec3 leaf_layer(vec2 p, float ang, float depth, vec3 col, out float cover) {
    vec2 cell = floor(p);
    cover = 0.0;
    vec3 outc = col;
    float best = 1e3;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 c = cell + vec2(float(i), float(j));
            vec2 h = fl_hash2(c + depth * 17.0);
            // a damped spring: stiff leaves sway faster and less far
            float k = 1.0 + floor(h.x * 2.0 + P_STIFFNESS * 2.0);    // sways a loop (natural frequency)
            float gust = 1.0 + P_GUSTS * sin(ang + c.x * 0.35 + c.y * 0.2);
            float sway = (sin(ang * k + h.y * TAU) * 0.18 + 0.06) * P_WIND * gust
                       * (1.2 - 0.7 * P_STIFFNESS) * u_intensity;
            vec2 centre = c + 0.5 + (h - 0.5) * 0.6 + vec2(sway, sway * 0.4);
            float rot = h.x * PI + sway * 2.0;
            vec2 d = p - centre;
            d = vec2(cos(rot) * d.x - sin(rot) * d.y, sin(rot) * d.x + cos(rot) * d.y);
            float e = length(d / vec2(0.62, 0.3));
            if (e < 1.0 && e < best) {
                best = e;
                float flutter = 0.5 + 0.5 * sin(ang * (k + 1.0) + h.x * TAU);
                // a midrib down the leaf, and darker towards the edge
                float rib = smoothstep(0.035, 0.0, abs(d.y)) * step(abs(d.x), 0.55) * 0.18;
                outc = col * (0.7 + 0.5 * flutter) * (1.05 - 0.45 * e * e) + rib * col;
                cover = 1.0;
            }
        }
    }
    return outc;
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    vec3 col = u_c3 * (0.6 + 0.4 * fl_noise(p * 1.5, vec2(1000.0), ang));   // the sky behind
    float cover;
    vec3 far = leaf_layer(p * 1.6 + vec2(3.0, 1.0), ang, 1.0, u_c0, cover);
    col = mix(col, far, cover);
    vec3 mid = leaf_layer(p * 1.1 + vec2(7.0, 2.0), ang, 2.0, u_c1, cover);
    col = mix(col, mid, cover);
    vec3 near = leaf_layer(p * 0.75 + vec2(1.0, 9.0), ang, 3.0, u_c2, cover);
    col = mix(col, near, cover * 0.95);
    return vec4(col * fl_vignette(uv, 0.6), 1.0);
}

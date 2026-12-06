// Pendulum wave. A row of pendulums whose lengths are chosen so that, in
// one loop, the first swings K times, the next K+1, and so on. A simple
// pendulum's period is 2π√(L/g), so each is a little shorter than the last.
// They start together, drift out of step into travelling waves, snakes and
// apparent chaos, and come back into line exactly as the loop ends.
// Seen from the side: the bobs rise and fall as they swing towards you.
//
// Physics: P_COUNT, P_SWING, P_TRAILS, P_CYCLES
// Colours: u_c0 background, u_c1 strings, u_c2 → u_c3 bobs and trails

vec4 fl_main(vec2 uv) {
    float aspect = u_res.x / u_res.y;
    vec2 p = vec2((uv.x - 0.5) * aspect, uv.y - 0.5) / (u_scale * 0.5);
    float n = floor(P_COUNT + 0.5);
    float span = 1.4;
    float gap = span / max(n - 1.0, 1.0);
    vec3 col = u_c0;
    float top = -0.42;
    col += u_c1 * 0.5 * smoothstep(0.006, 0.0, abs(p.y - top)) * step(abs(p.x), span * 0.5 + 0.03);
    float i0 = floor((p.x + span * 0.5) / gap + 0.5);
    for (int di = -1; di <= 1; di++) {
        float i = i0 + float(di);
        if (i < 0.0 || i > n - 1.0) continue;
        float x = -span * 0.5 + i * gap;
        float k = floor(P_CYCLES + 0.5) + i;                 // swings per loop
        float rest = 0.1 + 0.18 * (1.0 - i / max(n - 1.0, 1.0));   // longer ones hang lower
        float swing = P_SWING * 0.28;
        float y = rest + swing * cos(TAU * k * u_phase);
        vec3 bob = mix(u_c2, u_c3, i / max(n - 1.0, 1.0));
        // the string, foreshortened as the bob swings towards and away from you
        col += u_c1 * 0.35 * smoothstep(0.004, 0.0, fl_seg(p, vec2(x, top), vec2(x, y)));
        // fading trail: where the bob was a moment ago
        for (int j = 1; j <= 6; j++) {
            float t = u_phase - float(j) * 0.004 * P_TRAILS;
            vec2 q = vec2(x, rest + swing * cos(TAU * k * t));
            col += bob * fl_glow(length(p - q), 0.018) * 0.22 * (1.0 - float(j) / 7.0) * P_TRAILS;
        }
        col += bob * fl_glow(length(p - vec2(x, y)), 0.022) * u_intensity;
    }
    return vec4(col, 1.0);
}

// The Tusi couple (Nasir al-Din al-Tusi, 1247): dots that each move only
// back and forth along a straight line, yet together they form a circle
// rolling around inside a bigger one. Dot i slides along a line at angle
// iπ/N with simple harmonic motion, its phase iπ/N behind the first. Each dot
// makes K whole trips per loop: seamless.
//
// Physics: P_LINES, P_TRAILS, P_SIZE, P_CYCLES
// Colours: u_c0 background, u_c1 lines and the big circle, u_c2 → u_c3 dots

vec4 fl_main(vec2 uv) {
    vec2 p = fl_space(uv) / u_scale * 2.6;
    float n = floor(P_LINES + 0.5);
    float k = floor(P_CYCLES + 0.5);
    float R = 1.0;
    vec3 col = u_c0;
    col += u_c1 * 0.35 * smoothstep(0.012, 0.0, abs(length(p) - R));
    for (int i = 0; i < 16; i++) {
        float fi = float(i);
        if (fi >= n) break;
        float a = fi * PI / n;
        vec2 dir = vec2(cos(a), sin(a));
        col += u_c1 * 0.18 * smoothstep(0.006, 0.0, fl_seg(p, -dir * R, dir * R));
        vec3 tint = mix(u_c2, u_c3, fi / max(n - 1.0, 1.0));
        for (int j = 0; j <= 5; j++) {
            float lag = float(j) * 0.006 * P_TRAILS;
            float s = R * cos(TAU * k * (u_phase - lag) - a);
            float w = j == 0 ? 1.0 : 0.25 * (1.0 - float(j) / 6.0) * P_TRAILS;
            col += tint * fl_glow(length(p - dir * s), 0.05 * P_SIZE) * w * u_intensity;
        }
    }
    return vec4(col, 1.0);
}

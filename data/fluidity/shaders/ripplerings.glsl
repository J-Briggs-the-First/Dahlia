// Ripple rings: concentric rings on a surface of water, seen from above at
// an angle, with circular waves running outwards through them and ripples
// around each ring. Each ring rises and falls with the wave, its height
// h = A sin(k r - ωt), and the waves move out a whole number of wavelengths
// per loop: seamless.
//
// Physics: P_HEIGHT, P_TILT, P_RIPPLES, P_RINGS
// Colours: u_c0 background, u_c1 → u_c3 rings from the centre out

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv) / u_scale * 3.2;
    float tilt = 0.35 + 0.5 * P_TILT;                      // how far we look down
    vec3 col = u_c0;
    float n = floor(P_RINGS + 0.5);
    float m = floor(P_RIPPLES + 0.5);
    float px = 3.2 * u_scale / u_res.y;
    for (int i = 1; i <= 20; i++) {
        float fi = float(i);
        if (fi > n) break;
        float R = fi / n * 1.45;
        if (abs(p.x) > R) continue;
        float s = clamp(p.x / R, -1.0, 1.0);
        float a1 = acos(s);
        float lit = 0.0;
        for (int side = 0; side < 2; side++) {
            float a = side == 0 ? a1 : -a1;
            float h = P_HEIGHT * 0.22 * sin(R * 7.0 - ang * 2.0)
                    * (1.0 + 0.4 * sin(m * a + ang * 3.0 * (side == 0 ? 1.0 : -1.0)));
            float y = R * sin(a) * tilt - h * (1.0 - tilt * 0.5);
            // vertical distance, corrected for the ring's slope at this point
            float slope = abs(R * cos(a) * tilt) / max(abs(R * sin(a)), 0.05);
            float d = abs(p.y + y) / sqrt(1.0 + slope * slope * 0.25);
            float front = side == 0 ? 1.0 : 0.55;
            lit = max(lit, smoothstep(px * 1.8, px * 0.4, d) * front);
        }
        col = mix(col, fl_ramp(0.25 + 0.75 * fi / n), lit * u_intensity);
    }
    return vec4(col, 1.0);
}

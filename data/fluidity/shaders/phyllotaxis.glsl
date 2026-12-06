// Sunflower: phyllotaxis, the way seeds pack in a sunflower head. Vogel's
// model puts seed n at angle n·α and radius c√n, with α the golden angle
// (137.5°): the most irrational turn, so no two seeds line up and they pack
// without gaps, showing 34 and 55 spirals (Fibonacci numbers). Over the loop
// the angle breathes a fraction of a degree around the golden angle, and the
// spiral arms gather and dissolve, while the head turns once: seamless.
// The nearest seed is found by hopping between Fibonacci neighbours.
//
// Physics: P_MORPH, P_ANGLE (degrees off the golden angle), P_SEEDS (size)
// Colours: u_c0 background → u_c3 the outermost seeds

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_rot(fl_space(uv), ang);
    float c = 0.085;
    float alpha = 2.39996323 + P_ANGLE * 0.0087 + P_MORPH * 0.006 * sin(ang);
    float shift = 0.0;
    float r = length(p);
    float theta = atan(p.y, p.x);
    float best = 1e9;
    float bn = max(0.0, floor((r / c) * (r / c) - shift + 0.5));
    for (int it = 0; it < 3; it++) {
        float base = bn;
        float f1 = 1.0;
        float f2 = 1.0;
        for (int k = 0; k < 13; k++) {
            for (int sgn = -1; sgn <= 1; sgn += 2) {
                float m = base + float(sgn) * f1;
                if (k == 0 && sgn == -1) m = base;
                float n = m + shift;
                if (n < 0.0) continue;
                float rr = c * sqrt(n);
                vec2 q = rr * vec2(cos(n * alpha), sin(n * alpha));
                float d = length(p - q);
                if (d < best) {
                    best = d;
                    bn = m;
                }
            }
            float f3 = f1 + f2;
            f2 = f1;
            f1 = f3;
        }
    }
    float n = bn + shift;
    float rr = c * sqrt(n);
    float size = c * (0.18 + 0.45 * P_SEEDS) * (0.35 + 0.65 * smoothstep(0.0, 1.6, rr));
    float lit = fl_glow(best, size) * smoothstep(0.0, 2.0, n);
    vec3 seed = fl_ramp(0.35 + 0.65 * smoothstep(0.0, 2.2, rr));
    vec3 col = mix(u_c0, seed, clamp(lit * u_intensity, 0.0, 1.0)) * fl_vignette(uv, 0.7);
    return vec4(col, 1.0);
}

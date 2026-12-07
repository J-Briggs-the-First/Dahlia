// Coloured smoke: up to three plumes of coloured smoke (u_c1, u_c2, u_c3)
// rising from below into darkness (u_c0), billowing and mixing where they
// meet.
//
// Buoyancy: warm smoke rises, smoothly at first, then turning turbulent and
// curling into eddies that grow as it climbs and spreads. A side wind bends
// the plumes. Each plume's smoke is carried up that velocity field with the
// two-phase flow-map method (seamless), and lit from above: the tops of the
// billows catch the light, their undersides fall into shadow.
//
// Physics: P_BUOYANCY, P_TURBULENCE, P_SPREAD, P_WIND, P_PLUMES, P_DRAMA

float plume_density(vec2 p, float ang, float seed) {
    vec2 per = vec2(1000.0);
    vec2 w = vec2(fl_fbm3(p * 0.8 + seed, per, ang), fl_fbm3(p * 0.8 + seed + 5.2, per, -ang));
    return fl_fbm5(p * vec2(1.4, 0.9) + 0.9 * w + seed * 3.1, per, ang);
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    float aspect = u_res.x / u_res.y;
    float height = clamp(1.05 - uv.y, 0.0, 1.0);          // 0 at the bottom
    float turbulent = smoothstep(0.05, 0.6, height) * P_TURBULENCE;
    vec2 v = vec2(P_WIND * 0.35 * height, -0.5 * P_BUOYANCY)
           + fl_curl(p * 0.55 + vec2(2.0, 5.0), vec2(1000.0), ang) * 0.25 * turbulent;
    float ph1 = fract(u_phase * 2.0);
    float ph2 = fract(u_phase * 2.0 + 0.5);
    float w1 = abs(ph1 * 2.0 - 1.0);
    vec3 col = u_c0;
    float total = 0.0;
    float n = floor(P_PLUMES + 0.5);
    for (int i = 0; i < 3; i++) {
        float fi = float(i);
        if (fi >= n) break;
        float seed = fi * 17.0;
        float a = plume_density(p - v * ph1, ang, seed);
        float b = plume_density(p - v * ph2 + vec2(0.37, 0.61), ang, seed);
        float d = mix(a, b, w1);
        // where this plume rises: its own place along the bottom, bent by the wind
        float x0 = n < 1.5 ? 0.5 : mix(0.25, 0.75, fi / (n - 1.0));
        float centre = x0 + P_WIND * 0.25 * height * height + 0.05 * sin(ang + height * 5.0 + fi * 2.0);
        float width = 0.1 + height * (0.2 + 0.6 * P_SPREAD);
        float shape = smoothstep(width, width * 0.1, abs(uv.x - centre) * aspect)
                    * smoothstep(0.0, 0.1, height) * smoothstep(1.05, 0.85, height);
        float dens = smoothstep(-0.25 + 0.1 * P_DRAMA, 0.3 - 0.1 * P_DRAMA, d) * shape;
        // lit from above: brighter where the smoke thins upwards (a cheap
        // three-octave look at the density just above)
        // (for both advected copies, cross-faded like the smoke itself)
        vec2 qa = (p - v * ph1) * vec2(1.4, 0.9) + seed * 3.1;
        vec2 qb = (p - v * ph2 + vec2(0.37, 0.61)) * vec2(1.4, 0.9) + seed * 3.1;
        float la = fl_fbm3(qa, vec2(1000.0), ang) - fl_fbm3(qa + vec2(0.0, -0.08), vec2(1000.0), ang);
        float lb = fl_fbm3(qb, vec2(1000.0), ang) - fl_fbm3(qb + vec2(0.0, -0.08), vec2(1000.0), ang);
        float lit = clamp(0.6 + mix(la, lb, w1) * 6.0, 0.0, 1.0);
        vec3 tint = i == 0 ? u_c1 : (i == 1 ? u_c2 : u_c3);
        vec3 smoke = tint * mix(0.35, 1.3, lit) * (0.6 + 0.6 * P_DRAMA);
        col = mix(col, smoke, clamp(dens * 1.2 * u_intensity, 0.0, 1.0) * (1.0 - total * 0.35));
        total += dens;
    }
    // a faint haze where smoke has gathered, and a little vignette
    col += (u_c1 + u_c2 + u_c3) * 0.02 * smoothstep(0.0, 2.0, total);
    return vec4(col * fl_vignette(uv, 0.6), 1.0);
}

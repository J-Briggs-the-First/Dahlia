// Lava flowing down a channel, glowing (u_c1 → u_c3 as it gets hotter)
// under a cooling crust (u_c0).
//
// Lava is a very viscous fluid. In a channel it moves fastest along the
// middle and hardly at all against the banks: the parabolic velocity profile
// of Poiseuille flow, u(y) = u_max (1 - y²). That shear tears the crust into
// plates and stretches the hot seams between them; the more viscous the
// lava, the smoother (more laminar) and slower it is, the less viscous, the
// more it eddies. The crust is carried along that velocity field with the
// two-phase flow-map method, so the flow never smears and loops exactly.
// Lava is hottest, and its crust thinnest, where it moves fastest.
//
// Physics: P_FLOW, P_VISCOSITY, P_CRUST, P_GLOW

float lava_crust(vec2 p, float ang) {
    vec2 per = vec2(1000.0);
    vec2 w = vec2(fl_fbm3(p * 0.7 + vec2(1.3, 4.1), per, 0.0), fl_fbm3(p * 0.7 + vec2(6.2, 2.4), per, 0.0));
    float plates = fl_fbm5(p * 1.2 + 1.2 * w, per, ang);
    float seam = 1.0 - abs(fl_noise(p * 2.2 + 2.0 * w, per, ang) * 2.0);
    return plates * 1.6 - pow(clamp(seam, 0.0, 1.0), 5.0) * 0.6;
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    // across the channel: -1 at one bank, 1 at the other
    float y = (uv.y - 0.5) * 2.0;
    float poiseuille = 1.0 - y * y;
    vec2 v = vec2(P_FLOW * 0.9 * poiseuille, 0.0);
    // low viscosity: the flow breaks into eddies
    v += fl_curl(p * 0.6, vec2(1000.0), ang) * 0.12 * (1.0 - P_VISCOSITY) * P_FLOW;
    float ph1 = fract(u_phase * 2.0);
    float ph2 = fract(u_phase * 2.0 + 0.5);
    float c1 = lava_crust(p - v * ph1, ang);
    float c2 = lava_crust(p - v * ph2 + vec2(3.7, 1.9), ang);
    float c = mix(c1, c2, abs(ph1 * 2.0 - 1.0));
    float heat = clamp(0.3 - c + 0.3 * poiseuille - 0.3 * P_CRUST, 0.0, 1.0);
    float crust = smoothstep(0.35, 0.15, heat) * (0.4 + 0.6 * P_CRUST);
    vec3 glow = fl_ramp(0.33 + 0.67 * heat) * (0.5 + 0.5 * P_GLOW);
    vec3 col = mix(glow, u_c0, crust);
    col += u_c3 * smoothstep(0.75, 1.0, heat) * 0.25 * P_GLOW;   // the hottest seams bloom
    return vec4(col * fl_vignette(uv, 0.5), 1.0);
}

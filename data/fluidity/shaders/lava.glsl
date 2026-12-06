// Molten lava: a glowing river (u_c1 → u_c3 as it gets hotter) under a
// cooling black crust (u_c0) that cracks and drifts with the flow. The flow
// is domain-warped noise that tiles along the river, moved one full tile per
// loop; the cracks are ridged noise riding on the same currents.

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    vec2 per = vec2(4.0, 1000.0);
    p.x -= u_phase * 4.0;                                // one tile downstream per loop
    vec2 w = vec2(fl_fbm3(p + vec2(1.3, 4.1), per, ang), fl_fbm3(p + vec2(6.2, 2.4), per, -ang));
    float heat = fl_fbm5(p + 1.2 * u_intensity * w, per, ang);
    float ridge = 1.0 - abs(fl_noise(p * 2.0 + 2.0 * w, per * 2.0, ang * 2.0)) * 2.0;
    float crack = pow(clamp(ridge, 0.0, 1.0), 6.0);
    float t = clamp(0.45 + heat * 1.6, 0.0, 1.0);
    float crust = smoothstep(0.35, 0.6, 1.0 - t) * (1.0 - crack);
    vec3 glow = fl_ramp(0.33 + 0.67 * t);
    vec3 col = mix(glow, u_c0, crust * 0.92);
    col += u_c3 * crack * 0.6 * (1.0 - crust);           // bright seams between plates
    return vec4(col * fl_vignette(uv, 0.5), 1.0);
}

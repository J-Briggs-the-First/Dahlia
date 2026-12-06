// Ink in water: billowing clouds of dye (u_c2, lit edges u_c3) over a
// studio backdrop (u_c0 at the edges, u_c1 in the middle). The density is
// flow noise carried along curl-noise currents, so it folds and curls the
// way dye does, and the cloud as a whole slowly breathes.

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    vec2 per = vec2(1000.0);
    vec2 v = fl_curl(p * 0.45 + vec2(3.0, 1.0), per, ang);
    vec2 q = p + 0.35 * u_intensity * P_TURBULENCE * v;
    float w = fl_fbm3(q * 0.9 + vec2(5.2, 1.3), per, -ang);
    float d = fl_fbm5(q * 1.3 + 1.6 * w, per, ang);
    // the cloud's outline: soft, larger in the middle, breathing over the loop
    float shape = 0.25 + 0.34 * P_SPREAD - length((uv - vec2(0.48, 0.42)) * vec2(1.0, 1.35))
                + 0.05 * sin(ang) + 0.3 * w;
    float dens = smoothstep(0.0, 0.3, shape + d * 0.7);
    // light from above-right: brighter where the density rises that way
    float lit = fl_fbm3(q * 1.3 + 1.6 * w + vec2(0.04, -0.04), per, ang) - d;
    vec3 back = mix(u_c1, u_c0, smoothstep(0.1, 0.9, length(uv - vec2(0.55, 0.5)) * 1.4));
    vec3 ink = mix(u_c2 * 0.75, u_c3, clamp(0.5 + lit * 9.0 + d * 0.8, 0.0, 1.0));
    vec3 col = mix(back, ink, dens);
    return vec4(col, 1.0);
}

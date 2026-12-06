// Clouds drifting across the sky (u_c0 at the top, u_c1 at the horizon);
// lit tops in u_c2, shaded undersides in u_c3.
//
// Wind carries the clouds, and wind grows with height (wind shear), so the
// high clouds at the top of the sky travel faster than the low ones near the
// horizon. Meanwhile convection makes their tops billow: the cloud texture is
// flow noise whose gradients turn, so shapes slowly grow and dissolve. The
// clouds are carried along with the two-phase flow-map method: seamless.
//
// Physics: P_WIND, P_SHEAR, P_COVER, P_BILLOW

float cloud_density(vec2 p, float ang) {
    vec2 per = vec2(1000.0);
    vec2 w = vec2(fl_fbm3(p + vec2(2.0, 3.0), per, ang), 0.0);
    return fl_fbm5(p * vec2(1.0, 1.7) + 0.6 * w, per, ang * floor(1.0 + P_BILLOW * 2.0));
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    float height = 1.0 - uv.y;                            // 1 at the top of the sky
    vec2 v = vec2(P_WIND * 0.8 * (1.0 - P_SHEAR + P_SHEAR * (0.3 + height)), 0.0);
    float ph1 = fract(u_phase * 2.0);
    float ph2 = fract(u_phase * 2.0 + 0.5);
    float w1 = abs(ph1 * 2.0 - 1.0);
    vec2 a = p - v * ph1;
    vec2 b = p - v * ph2 + vec2(5.3, 0.0);
    float d = mix(cloud_density(a, ang), cloud_density(b, ang), w1);
    float below = mix(cloud_density(a + vec2(0.0, 0.08), ang), cloud_density(b + vec2(0.0, 0.08), ang), w1);
    float cover = smoothstep(0.25 - 0.5 * P_COVER, 0.45 - 0.5 * P_COVER, d + 0.2 * (uv.y - 0.4));
    float shade = clamp((below - d) * 6.0 + 0.5, 0.0, 1.0);
    vec3 sky = mix(u_c0, u_c1, smoothstep(0.0, 1.0, uv.y));
    vec3 cloud = mix(u_c2, u_c3, shade);
    return vec4(mix(sky, cloud, cover * clamp(u_intensity, 0.0, 1.5)), 1.0);
}

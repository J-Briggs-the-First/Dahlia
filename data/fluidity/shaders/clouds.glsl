// Clouds drifting across the sky (u_c0 at the top, u_c1 at the horizon).
// Cloud tops are lit (u_c2), undersides in shadow (u_c3). The cloud field
// tiles across the sky and moves one tile per loop, and its shapes slowly
// boil and change as they go.

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    vec2 per = vec2(6.0, 1000.0);
    p.x -= u_phase * 6.0;
    vec2 w = vec2(fl_fbm3(p + vec2(2.0, 3.0), per, ang), 0.0);
    float d = fl_fbm5(p * vec2(1.0, 1.6) + 0.6 * u_intensity * w, per, ang);
    float below = fl_fbm5(p * vec2(1.0, 1.6) + 0.6 * u_intensity * w + vec2(0.0, 0.08), per, ang);
    float cover = smoothstep(-0.05, 0.35, d + 0.25 * (uv.y - 0.4));
    float shade = clamp((below - d) * 6.0 + 0.5, 0.0, 1.0);
    vec3 sky = mix(u_c0, u_c1, smoothstep(0.0, 1.0, uv.y));
    vec3 cloud = mix(u_c2, u_c3, shade);
    return vec4(mix(sky, cloud, cover), 1.0);
}

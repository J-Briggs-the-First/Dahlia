// Smoke: wisps (u_c2, lit edges u_c3) curling up through still air (u_c0 →
// u_c1). A smoke texture is carried along curl-noise currents with the
// two-phase flow-map method: two copies, each advected for half a loop and
// cross-faded, so the motion never stretches and loops exactly.

float smoke_density(vec2 p, float ang) {
    vec2 per = vec2(1000.0, 3.0);
    float d = fl_fbm5(p * vec2(1.6, 0.9), per, ang);
    return smoothstep(-0.05, 0.45, d);
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    vec2 per = vec2(1000.0);
    vec2 v = fl_curl(p * 0.6 + vec2(2.0, 5.0), per, ang) * 0.22 * u_intensity + vec2(0.0, 0.25);
    float ph1 = fract(u_phase * 2.0);
    float ph2 = fract(u_phase * 2.0 + 0.5);
    float d1 = smoke_density(p + v * ph1, ang);
    float d2 = smoke_density(p + v * ph2 + vec2(0.37, 0.61), ang);
    float d = mix(d1, d2, abs(ph1 * 2.0 - 1.0));
    float column = smoothstep(1.4, 0.1, abs(p.x / u_scale * 1.6 + 0.15 * sin(p.y * 1.2 + ang)));
    d *= column * smoothstep(-0.6, 0.4, -p.y / u_scale + 0.3);
    vec3 back = mix(u_c1, u_c0, uv.y);
    vec3 smoke = mix(u_c2, u_c3, smoothstep(0.2, 0.9, d));
    return vec4(mix(back, smoke, clamp(d * 1.2, 0.0, 1.0)), 1.0);
}

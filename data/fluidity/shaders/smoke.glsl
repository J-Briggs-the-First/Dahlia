// Smoke rising through still air: wisps in u_c2 with lit edges in u_c3,
// over a backdrop from u_c1 (top) to u_c0 (bottom).
//
// Buoyancy: warm smoke rises. Near its source it rises smoothly (laminar),
// then it turns turbulent, curling into eddies that grow as it climbs, and
// the plume spreads. A side wind bends it over. The smoke texture is carried
// up that velocity field with the two-phase flow-map method: seamless.
//
// Physics: P_BUOYANCY, P_TURBULENCE, P_SPREAD, P_WIND

float smoke_density(vec2 p, float ang) {
    vec2 per = vec2(1000.0);
    return smoothstep(-0.05, 0.45, fl_fbm5(p * vec2(1.6, 0.9), per, ang));
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    float height = clamp(1.0 - uv.y, 0.0, 1.0);           // 0 at the source (bottom)
    float turbulent = smoothstep(0.1, 0.7, height) * P_TURBULENCE;
    vec2 v = vec2(P_WIND * 0.35 * height, -0.45 * P_BUOYANCY)
           + fl_curl(p * 0.6 + vec2(2.0, 5.0), vec2(1000.0), ang) * 0.22 * turbulent;
    float ph1 = fract(u_phase * 2.0);
    float ph2 = fract(u_phase * 2.0 + 0.5);
    float d1 = smoke_density(p - v * ph1, ang);
    float d2 = smoke_density(p - v * ph2 + vec2(0.37, 0.61), ang);
    float d = mix(d1, d2, abs(ph1 * 2.0 - 1.0));
    // the plume: narrow at the source, spreading as it rises, bent by the wind
    float centre = 0.5 + P_WIND * 0.25 * height * height + 0.04 * sin(ang + height * 6.0);
    float width = 0.08 + height * (0.15 + 0.5 * P_SPREAD);
    d *= smoothstep(width, width * 0.2, abs(uv.x - centre) * (u_res.x / u_res.y));
    d *= smoothstep(0.0, 0.15, height) * smoothstep(1.0, 0.75, height);
    vec3 back = mix(u_c1, u_c0, uv.y);
    vec3 smoke = mix(u_c2, u_c3, smoothstep(0.2, 0.9, d));
    return vec4(mix(back, smoke, clamp(d * 1.2 * u_intensity, 0.0, 1.0)), 1.0);
}

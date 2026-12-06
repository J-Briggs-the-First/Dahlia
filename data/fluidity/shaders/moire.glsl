// Moiré rings: two sets of concentric black and white rings, one sliding
// around the other. Where they overlap they are combined with exclusive or,
// so the eye sees large, slow interference fringes sweeping across: the moiré
// effect, the same beat you hear between two close musical notes. The moving
// centre makes whole turns per loop: seamless.
//
// Physics: P_RINGS, P_ORBIT, P_TURNS
// Colours: u_c0 dark rings, u_c3 light rings (u_c1, u_c2 tint the fringes)

float rings(vec2 p, vec2 c, float freq, float px) {
    float d = length(p - c) * freq;
    float w = px * freq;
    return smoothstep(0.25 - w, 0.25 + w, abs(fract(d) - 0.5));   // 1 on the light rings
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU * floor(P_TURNS + 0.5);
    vec2 p = fl_space(uv);
    float px = u_scale / u_res.y;
    float freq = 6.0 * P_RINGS;
    vec2 a = vec2(cos(ang), sin(ang)) * 0.25 * P_ORBIT;
    float r1 = rings(p, a, freq, px);
    float r2 = rings(p, -a, freq, px);
    float x = abs(r1 - r2);                               // exclusive or
    float fringe = smoothstep(0.0, 1.0, 0.5 + 0.5 * sin(length(a) * freq * TAU * dot(normalize(p + 1e-4), normalize(a + 1e-4))));
    vec3 light = mix(u_c3, mix(u_c1, u_c2, fringe), 0.25);
    vec3 col = mix(u_c0, light, x);
    col *= smoothstep(1.6, 1.4, length(fl_space(uv) / u_scale) * 2.0) * 0.85 + 0.15;
    return vec4(col * u_intensity, 1.0);
}

// Water at night: a rolling surface seen at a low angle, lit by a cold light
// and a warm one (u_c2, u_c3) over deep water (u_c0, u_c1).
// The surface is a domain-warped flow-noise height field; its slope gives
// the normal, and the highlights are specular reflections of the two lights.

// Tiles every 4 units along y, so rolling the swell 4 units a loop is seamless.
float water_height(vec2 q, float ang) {
    vec2 per = vec2(64.0, 4.0);
    vec2 w = vec2(fl_fbm3(q + vec2(1.7, 9.2), per, ang),
                  fl_fbm3(q + vec2(8.3, 2.8), per, -ang));
    return fl_fbm3(q + 0.9 * w, per, ang);
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    // perspective: the far water (top) is squeezed towards the horizon
    float y = uv.y + 0.12;
    float dist = 1.0 / y;
    vec2 q = vec2((uv.x - 0.5) * (u_res.x / u_res.y) * dist, dist * 1.6) * u_scale * 0.55;
    q.y -= u_phase * 4.0;                                // the swell rolls towards you
    float e = 0.03 * dist;
    float h = water_height(q, ang);
    float hx = water_height(q + vec2(e, 0.0), ang);
    float hy = water_height(q + vec2(0.0, e), ang);
    vec3 n = normalize(vec3((h - hx) / e, (h - hy) / e, 1.4 / u_intensity));
    vec3 view = normalize(vec3(0.0, -0.8, 0.6));
    vec3 r = reflect(-view, n);
    vec3 cold = normalize(vec3(0.5, -0.65, 0.6));
    vec3 warm = normalize(vec3(-0.6, -0.7, 0.4));
    float s1 = pow(max(dot(r, cold), 0.0), 9.0);
    float s2 = pow(max(dot(r, warm), 0.0), 11.0);
    float fres = pow(1.0 - max(dot(n, view), 0.0), 3.0);
    vec3 col = mix(u_c0, u_c1, clamp(0.35 + h * 1.4 + fres * 0.8, 0.0, 1.0));
    col += u_c2 * s1 * 2.2 + u_c3 * s2 * 2.0;
    // fade into darkness at the horizon, and softly at the edges
    col *= smoothstep(0.0, 0.35, uv.y) * fl_vignette(uv, 0.6);
    return vec4(col, 1.0);
}

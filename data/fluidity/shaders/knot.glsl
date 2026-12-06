// A torus knot: a line wound p times around the axis of a doughnut and q
// times through its hole (p and q with no common factor tie a true knot;
// 2 and 3 is the trefoil). It turns in 3D, and a ripple runs along it.
// The curve is drawn by measuring the distance to a chain of short segments,
// nearer parts brighter; it turns whole turns per loop: seamless.
//
// Physics: P_WINDS (p), P_LOOPS (q), P_RIPPLE, P_THICKNESS
// Colours: u_c0 background, u_c1 the far side, u_c2 → u_c3 the near side

vec3 knot_point(float s, float pp, float qq, float ang) {
    float ripple = 1.0 + 0.12 * P_RIPPLE * sin(s * 14.0 - ang * 3.0);
    float r = (2.0 + cos(qq * s)) * ripple;
    vec3 v = vec3(r * cos(pp * s), r * sin(pp * s), -sin(qq * s) * 1.2 * ripple);
    // turn it: round the vertical axis once per loop, and a gentle tilt
    float c = cos(ang);
    float sn = sin(ang);
    v = vec3(c * v.x + sn * v.z, v.y, -sn * v.x + c * v.z);
    float tilt = 0.5 + 0.25 * sin(ang);
    v = vec3(v.x, cos(tilt) * v.y - sin(tilt) * v.z, sin(tilt) * v.y + cos(tilt) * v.z);
    return v;
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv) / u_scale * 6.5;
    float pp = floor(P_WINDS + 0.5);
    float qq = floor(P_LOOPS + 0.5);
    float w = 0.07 * P_THICKNESS;
    float lit = 0.0;
    vec3 line = u_c1;
    vec3 a = knot_point(0.0, pp, qq, ang);
    for (int i = 1; i <= 72; i++) {
        vec3 b = knot_point(float(i) / 72.0 * TAU, pp, qq, ang);
        vec2 a2 = a.xy / (1.0 - a.z * 0.08);
        vec2 b2 = b.xy / (1.0 - b.z * 0.08);
        float d = fl_seg(p, a2, b2);
        // nearer parts are brighter, so where the knot crosses itself the
        // strand in front shows over the one behind
        float near = smoothstep(-3.0, 3.0, (a.z + b.z) * 0.5);
        float v = (smoothstep(w, w * 0.3, d) + 0.2 * exp(-d / w)) * mix(0.3, 1.0, near);
        if (v > lit) {
            lit = v;
            line = mix(u_c1, mix(u_c2, u_c3, near), near);
        }
        a = b;
    }
    return vec4(mix(u_c0, line, clamp(lit * u_intensity, 0.0, 1.0)), 1.0);
}

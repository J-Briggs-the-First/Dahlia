// A vector field: a grid of small arrows (cool u_c2 when slow, hot u_c3 when
// fast) showing the direction and speed of a swirling, divergence-free flow
// over a dark background (u_c0) with faint grid lines (u_c1).

float segment(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a;
    vec2 ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-5), 0.0, 1.0);
    return length(pa - ba * h);
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    float cells = 6.0 * P_GRID;
    vec2 g = p * cells;
    vec2 cell = floor(g) + 0.5;
    vec2 f = g - cell;
    vec2 v = fl_curl(cell / cells * 0.8, vec2(1000.0), ang) * 0.35 * u_intensity * P_TURBULENCE;
    float speed = length(v);
    vec2 dir = v / max(speed, 1e-4);
    float len = clamp(speed, 0.08, 0.42);
    vec2 tip = dir * len;
    vec2 tail = -dir * len;
    float d = segment(f, tail, tip);
    vec2 side = vec2(-dir.y, dir.x);
    d = min(d, segment(f, tip, tip - dir * 0.16 + side * 0.1));
    d = min(d, segment(f, tip, tip - dir * 0.16 - side * 0.1));
    float px = cells * u_scale / u_res.y;
    float arrow = smoothstep(px * 2.2, px * 0.6, d);
    float gridline = smoothstep(px * 1.2, 0.0, min(abs(f.x + 0.5) , abs(f.y + 0.5)));
    vec3 col = u_c0 + u_c1 * gridline * 0.5;
    col = mix(col, mix(u_c2, u_c3, smoothstep(0.1, 0.5, speed)), arrow);
    return vec4(col, 1.0);
}

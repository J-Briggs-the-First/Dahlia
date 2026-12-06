// Summer rain: a soft, out-of-focus canopy of leaves (u_c0 shade, u_c1 leaf,
// u_c2 sunlit leaf) swaying a little, with three layers of rain (u_c3)
// falling in front of it, the nearest fastest, longest and most blurred.

float rain_layer(vec2 uv, float cols, float rows, float len, float width, float k, float slant, float seed) {
    vec2 r = vec2((uv.x + uv.y * slant) * cols, uv.y * rows - u_phase * k);
    vec2 cell = floor(r);
    vec2 f = fract(r);
    float h = fl_hash(vec2(cell.x, seed));
    float off = fl_hash(vec2(cell.x + 0.5, seed + 1.0));
    // which drops exist repeats every k rows: the rain falls k rows a loop
    float present = step(0.35, fl_hash(vec2(cell.x, mod(floor(r.y + off), k) + seed * 3.0)));
    float y = fract(r.y + off);
    float x = abs(f.x - (0.2 + 0.6 * h));
    float streak = smoothstep(width, 0.0, x) * smoothstep(0.0, 0.1, y)
                 * smoothstep(len, len * 0.6, y);
    return streak * present;
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    vec2 per = vec2(1000.0);
    // the canopy: big soft blobs of leaves that sway gently in the wind
    vec2 sway = vec2(sin(ang + p.y * 1.3), cos(ang * 2.0 + p.x)) * 0.03 * u_intensity;
    float leaves = fl_fbm3(p * 0.9 + sway + vec2(4.0, 1.0), per, ang);
    float light = fl_fbm3(p * 0.5 + vec2(1.0, 8.0), per, -ang);
    vec3 col = mix(u_c0, u_c1, smoothstep(-0.25, 0.25, leaves));
    col = mix(col, u_c2, smoothstep(0.05, 0.4, leaves + light * 0.8));
    // light from the sky at the top, through a gap in the leaves
    col += u_c3 * 0.35 * smoothstep(0.55, 0.0, length((uv - vec2(0.55, -0.05)) * vec2(1.0, 1.6)));
    // falling rain: far, middle, near (whole cells per loop, so it loops)
    float a = u_res.x / u_res.y;
    float rain = rain_layer(uv, 120.0 * a, 7.0, 0.55, 0.06, 21.0, 0.12, 1.0) * 0.35
               + rain_layer(uv, 70.0 * a, 4.0, 0.6, 0.07, 16.0, 0.14, 2.0) * 0.5
               + rain_layer(uv, 38.0 * a, 2.0, 0.7, 0.09, 11.0, 0.16, 3.0) * 0.7;
    col = mix(col, u_c3, clamp(rain * u_intensity, 0.0, 1.0));
    return vec4(col * fl_vignette(uv, 0.5), 1.0);
}

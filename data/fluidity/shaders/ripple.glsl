// Ripple: your picture seen through a pond. Rings spread from a few points
// that drift about, plus a soft breeze on the surface; the slope of the water
// bends the picture beneath it, and catches a little light.

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    vec2 slope = vec2(0.0);
    for (int i = 0; i < 3; i++) {
        float fi = float(i);
        vec2 c = vec2(0.6 * sin(ang + fi * 2.1), 0.35 * cos(ang * 2.0 + fi * 1.3)) * u_scale * 0.5;
        vec2 d = p - c;
        float r = length(d);
        float w = cos(r * 14.0 / P_RINGS - ang * (4.0 + fi)) * exp(-r * 0.9);
        slope += d / max(r, 1e-3) * w;
    }
    float e = 0.05;
    float n0 = fl_fbm3(p * 1.4, vec2(1000.0), ang);
    slope += vec2(fl_fbm3(p * 1.4 + vec2(e, 0.0), vec2(1000.0), ang) - n0,
                  fl_fbm3(p * 1.4 + vec2(0.0, e), vec2(1000.0), ang) - n0) / e * 0.6 * P_BREEZE;
    vec4 col = fl_image(uv + slope * 0.004 * u_intensity);
    col.rgb += 0.06 * max(slope.x + slope.y, 0.0) * u_intensity;
    return col;
}

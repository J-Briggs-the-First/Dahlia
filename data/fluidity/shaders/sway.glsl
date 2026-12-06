// Sway: your picture in a gentle breeze. Gusts (flow noise moving across) push
// it sideways, more at the top than the bottom, as wind moves leaves and
// grass while the ground stays put.

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    float gust = fl_fbm3(vec2(p.x * 0.8 - u_phase * 4.0, p.y * 0.8), vec2(4.0, 1000.0), ang);
    float flutter = fl_noise(p * 6.0, vec2(1000.0), ang * 3.0);
    float lift = 1.0 - uv.y * 0.7;
    vec2 off = vec2(gust * 0.012 + flutter * 0.0025, flutter * 0.0015) * lift * u_intensity;
    return fl_image(uv + off);
}

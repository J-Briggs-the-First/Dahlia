// Swirl: your picture, slowly carried by curl-noise currents, like ink in
// still water. Two copies are advected along the flow for half a loop each
// and cross-faded (the flow-map method used in games and films), so the
// picture never smears away and the loop is seamless.

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    vec2 v = fl_curl(p * 0.5 / P_EDDIES, vec2(1000.0), ang) * 0.035 * u_intensity
           + vec2(P_DRIFT * 0.03, 0.0);
    float ph1 = fract(u_phase * 2.0);
    float ph2 = fract(u_phase * 2.0 + 0.5);
    // each copy is carried downstream for its half loop (sampling upstream)
    vec4 a = fl_image(uv - v * ph1);
    vec4 b = fl_image(uv - v * ph2);
    return mix(a, b, abs(ph1 * 2.0 - 1.0));
}

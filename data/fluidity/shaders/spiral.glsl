// The golden spiral: logarithmic spiral arms in log-polar space, zooming in
// for ever. The pattern repeats every factor of the golden ratio cubed in
// size, and the zoom covers exactly that much per loop, so it is seamless.
// Colours run through u_c0 … u_c3; the eye glows.

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv) / u_scale * 2.0;
    float r = max(length(p), 1e-4);
    float a = atan(p.y, p.x);
    float phi = 1.61803398875;
    float period = log(phi) * 3.0;                        // one loop zooms in by phi³
    float l = log(r) + u_phase * period;
    float arms = floor(P_ARMS + 0.5);                    // whole arms: no seam at the cut
    float k = TAU / period;                               // whole turns per period
    float s1 = sin(arms * a + k * l * floor(2.0 * P_TWIST + 0.5));
    float s2 = sin(arms * 2.0 * a - k * l * 3.0 + ang);
    float bands = fract(l / period * 3.0);
    float v = 0.5 + 0.35 * s1 + 0.15 * s2 * u_intensity;
    vec3 col = fl_ramp(fract(bands + v * 0.5));
    col *= 0.55 + 0.45 * smoothstep(-0.2, 0.9, s1);
    col += u_c3 * 0.6 * smoothstep(0.35, 0.0, r);        // the eye
    return vec4(col * smoothstep(1.6, 0.4, r * 0.5) , 1.0);
}

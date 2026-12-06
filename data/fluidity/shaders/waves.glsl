// Sound waves: three sources circling slowly, each sending out rings; where
// the rings meet they add up or cancel (interference). Crests glow warm
// (u_c3), troughs cool (u_c2), over u_c0, with faint wavefronts in u_c1.
// The rings move out a whole number of wavelengths per loop.

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv) / u_scale * 3.0;
    float sum = 0.0;
    for (int i = 0; i < 3; i++) {
        float fi = float(i);
        vec2 src = P_SOURCES * vec2(cos(ang + fi * 2.094), sin(ang * (fi == 1.0 ? -1.0 : 1.0) + fi * 2.094 + 0.5)) * vec2(1.3, 0.8);
        float d = length(p - src);
        float k = (9.0 + fi * 2.0) / P_WAVELENGTH;        // wavenumber per source
        sum += sin(d * k - ang * (6.0 + fi * 2.0)) / sqrt(0.4 + d);
    }
    sum *= 0.55 * u_intensity;
    vec3 col = u_c0;
    col = mix(col, u_c3, smoothstep(0.2, 1.2, sum));
    col = mix(col, u_c2, smoothstep(-0.2, -1.2, sum));
    col += u_c1 * smoothstep(0.08, 0.0, abs(sum)) * 0.5;   // the nodes between crests
    return vec4(col * fl_vignette(uv, 0.7), 1.0);
}

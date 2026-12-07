// Sound waves: sources circling slowly, each sending out rings; where the
// rings meet they add up or cancel (superposition and interference). Drawn
// as soft bands of crest and trough, as fine contour lines, or as a rainbow.
// The rings move out a whole number of wavelengths per loop: seamless.
//
// Physics: P_SOURCES, P_WAVELENGTH, P_ORBIT, P_DAMPING, P_SHARPNESS, P_STYLE, P_HUE
// Colours: u_c0 background, u_c1 wavefronts, u_c2 troughs, u_c3 crests
// (rainbow style: the ramp through all four, shifted by P_HUE)

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv) / u_scale * 3.0;
    float n = floor(P_SOURCES + 0.5);
    float sum = 0.0;
    for (int i = 0; i < 6; i++) {
        float fi = float(i);
        if (fi >= n) break;
        float a = ang * (mod(fi, 2.0) < 0.5 ? 1.0 : -1.0) + fi * TAU / max(n, 1.0);
        vec2 src = P_ORBIT * vec2(cos(a) * 1.3, sin(a) * 0.8);
        if (n < 1.5) src = vec2(0.0);
        float d = length(p - src);
        float k = (9.0 + fi * 1.5) / P_WAVELENGTH;        // wavenumber per source
        float amp = 1.0 / (1.0 + d * P_DAMPING * 3.0);    // spreading and absorption
        sum += sin(d * k - ang * (6.0 + fi * 2.0)) * amp;
    }
    sum *= u_intensity / max(sqrt(n), 1.0);
    float style = floor(P_STYLE + 0.5);
    float sharp = 1.0 + P_SHARPNESS * 6.0;
    vec3 col = u_c0;
    if (style < 0.5) {                                    // bands of crest and trough
        float s = sign(sum) * pow(abs(sum), 1.0 / sharp);
        col = mix(col, u_c3, smoothstep(0.05, 0.9, s));
        col = mix(col, u_c2, smoothstep(-0.05, -0.9, s));
        col += u_c1 * smoothstep(0.08, 0.0, abs(sum)) * 0.4;
    } else if (style < 1.5) {                             // contour lines
        float level = sum * 6.0;
        float line = abs(fract(level) - 0.5);
        float w = 0.08 + 0.25 / sharp;
        float t = smoothstep(-1.5, 1.5, sum);
        col = mix(col, mix(u_c2, u_c3, t), smoothstep(w, w * 0.3, line));
        col += u_c1 * smoothstep(0.1, 0.0, abs(sum)) * 0.3;
    } else {                                               // rainbow
        float t = fract(0.5 + sum * 0.35 + P_HUE);
        vec3 c = fl_ramp(t);
        col = mix(u_c0, c, pow(smoothstep(0.0, 1.2, abs(sum)), 1.0 / sharp) * 0.85 + 0.15);
    }
    // the hue shift also tints the other styles a little
    col = mix(col, col.gbr, P_HUE * 0.3 * step(style, 1.5));
    return vec4(col * fl_vignette(uv, 0.6), 1.0);
}

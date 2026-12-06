// Wind over dunes: smooth dunes (shadow u_c0, sand u_c1, sunlit u_c2) with
// small ripples marching downwind, and sand (u_c3) blowing off the crests in
// streaks. Ripples and streaks tile along the wind and move whole tiles per
// loop, so it loops seamlessly.

// Dune height: sharp crests (a ridged wave), bending as they run across.
float dune(vec2 p) {
    float x = p.x * 0.9 + sin(p.y * 0.7) * 1.2 + 0.8 * fl_noise(p * 0.5, vec2(1000.0), 0.0);
    float ridge = 1.0 - abs(sin(x));
    return ridge * ridge * 0.8 + 0.15 * fl_noise(p * 0.9, vec2(1000.0), 0.0);
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    float h = dune(p);
    float hx = dune(p + vec2(0.02, 0.0));
    float slope = (hx - h) / 0.02;
    float sun = clamp(0.6 + slope * 0.45, 0.0, 1.0);
    float lee = smoothstep(-0.2, -0.9, slope);            // the steep shaded side of a crest
    vec3 col = mix(u_c0, u_c1, smoothstep(0.0, 0.5, sun));
    col = mix(col, u_c2, smoothstep(0.55, 1.0, sun));
    col = mix(col, u_c0, lee * 0.55);
    // ripples: fine stripes across the wind, creeping downwind
    float rip = sin((p.x + 0.3 * h) * 26.0 - u_phase * TAU * 3.0 + fl_noise(p * vec2(2.0, 5.0), vec2(1000.0), ang) * 4.0);
    col *= 1.0 - 0.035 * rip * smoothstep(0.2, 0.9, sun) * smoothstep(0.6, 0.0, abs(h));
    // blowing sand: streaky noise stretched along the wind, strongest on crests
    vec2 s = vec2(p.x * 0.6 - u_phase * 4.0, p.y * 6.0);
    float drift = fl_fbm3(s, vec2(4.0, 1000.0) , ang);
    float crest = smoothstep(0.15, 0.5, h);
    col = mix(col, u_c3, clamp(smoothstep(0.0, 0.35, drift) * crest * 0.8 * u_intensity, 0.0, 1.0));
    return vec4(col, 1.0);
}

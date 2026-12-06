// Flow lines: the streamlines of a slowly changing, divergence-free flow,
// drawn as fine ink lines (u_c1) on paper (u_c0). The lines are contours of
// the stream function, so they are exactly the paths the fluid follows;
// where the flow speeds up they crowd together and the paper darkens.

float lines_psi(vec2 p, float ang) {
    vec2 per = vec2(1000.0);
    vec2 w = vec2(fl_fbm3(p * 0.5 + vec2(2.0, 7.0), per, ang), fl_fbm3(p * 0.5 + vec2(9.0, 3.0), per, -ang));
    return fl_fbm3(p * 0.7 + P_TURBULENCE * w, per, ang) + p.y * P_DRIFT;
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    float e = 0.004;
    float psi = lines_psi(p, ang);
    vec2 g = vec2(lines_psi(p + vec2(e, 0.0), ang) - psi, lines_psi(p + vec2(0.0, e), ang) - psi) / e;
    float density = 110.0 * P_DENSITY;                                // lines per unit of the stream function
    float speed = length(g);
    // distance to the nearest line, in screen units, for even, smooth lines
    float t = abs(fract(psi * density) - 0.5) / (density * max(speed, 1e-4));
    float px = 1.0 / u_res.y * u_scale;
    float width = px * (0.7 + 0.6 * u_intensity);
    float line = 1.0 - smoothstep(width * 0.5, width * 1.6, t);
    // where lines crowd closer than a few pixels they can't be told apart:
    // show their average tone instead, which darkens where the flow is fast
    float spacing = 1.0 / (density * max(speed, 1e-4) * px);
    float average = clamp(1.6 * (0.7 + 0.6 * u_intensity) / spacing, 0.0, 1.0);
    float crowd = smoothstep(0.3, 2.2, speed);
    float ink = mix(average, line, smoothstep(2.0, 5.0, spacing)) * (0.45 + 0.55 * crowd);
    return vec4(mix(u_c0, u_c1, ink), 1.0);
}

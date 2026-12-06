// Warp stars: flying through a field of stars. Perspective puts a star at
// depth z on screen at its position divided by z, so stars race outwards
// and grow as they come close, streaking with speed. Several layers of
// stars, each coming K layers closer per loop, so the flight never ends and
// the loop is seamless (a layer fades out before it wraps to the back).
//
// Physics: P_SPEED, P_STREAKS, P_DENSITY
// Colours: u_c0 space, u_c1 faint stars, u_c2 stars, u_c3 the hottest stars

vec4 fl_main(vec2 uv) {
    vec2 p = fl_space(uv);
    vec3 col = u_c0;
    float layers = 5.0;
    for (int l = 0; l < 5; l++) {
        float fl = float(l);
        float z = fract(fl / layers - u_phase * floor(P_SPEED + 0.5));   // 1 far … 0 near
        z = max(z, 0.02);
        float fade = smoothstep(1.0, 0.7, z) * smoothstep(0.02, 0.15, z);
        vec2 q = p / z;                                   // perspective
        float cells = 1.6 * P_DENSITY;
        vec2 g = q * cells + vec2(fl * 7.3, fl * 3.1);
        vec2 cell = floor(g);
        vec2 h = fl_hash2(cell + fl * 11.0);
        vec2 star = (cell + 0.2 + 0.6 * h) / cells - vec2(fl * 7.3, fl * 3.1) / cells;
        vec2 s = star * z;                                // where the star is on screen
        // streak: from where it was a moment ago, outwards from the centre
        vec2 tail = s / (1.0 + 0.5 * P_STREAKS * (1.0 - z) * (1.0 - z));
        float d = fl_seg(p, tail, s);
        float size = 0.002 + 0.012 * (1.0 - z);
        vec3 tint = mix(u_c1, mix(u_c2, u_c3, h.x), smoothstep(0.6, 0.0, z));
        col += tint * fl_glow(d, size) * fade * step(0.72, h.y);
    }
    return vec4(col * u_intensity, 1.0);
}

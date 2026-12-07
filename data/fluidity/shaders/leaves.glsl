// Dappled light: sunlight falling through leaves that stir in the breeze
// onto a pale wall.
//
// Most of the wall is in the soft shade of the canopy. Where there is a gap
// between the leaves, the gap acts as a pinhole camera and throws a little
// image of the sun onto the wall: a round (or, on a slanted wall, oval) sun
// fleck, soft at the rim where the sun's disc is only partly seen (the
// penumbra). Gaps high in the tree make big, faint flecks; low ones small,
// bright ones. Each branch is a damped spring pushed by gusts: it sways at
// its own natural frequency (the stiffer, the faster and the less far), so
// the flecks shimmer and slide, and the leaves' shadows open and close the
// gaps. Every sway completes whole cycles per loop: seamless.
//
// Physics: P_WIND, P_GUSTS, P_STIFFNESS
// Colours: u_c0 deep shadow, u_c1 shade, u_c2 sunlit wall, u_c3 sun

vec2 sway_at(vec2 p, float ang, float seed) {
    float k = 1.0 + floor(P_STIFFNESS * 3.0);             // natural frequency: sways per loop
    float gust = 1.0 + P_GUSTS * fl_noise(vec2(p.x * 0.3 - u_phase * 4.0, seed),
                                         vec2(4.0, 1000.0), 0.0) * 2.0;
    return vec2(fl_noise(p * 0.5 + seed, vec2(1000.0), ang * k),
                fl_noise(p * 0.5 + seed + 4.3, vec2(1000.0), ang * k))
           * 0.22 * P_WIND * gust * (1.2 - 0.8 * P_STIFFNESS);
}

// One layer of sun flecks, CELLS across, softness SOFT. Each fleck stays
// within reach of its own cell (jitter + radius + sway < one cell), so the
// 3×3 cells searched always find it.
float flecks(vec2 p, float ang, float cells, float size, float soft, float seed) {
    vec2 g = p * cells;
    vec2 base = floor(g);
    float light = 0.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 c = base + vec2(float(i), float(j));
            vec2 h = fl_hash2(c + seed);
            // is there a gap above this spot? (the gaps open and close as it sways)
            vec2 centre = (c + 0.5 + (h - 0.5) * 0.6) / cells;
            vec2 s = sway_at(centre, ang, seed);
            s *= min(1.0, (0.18 / cells) / max(length(s), 1e-5));
            vec2 moved = centre + s;
            float gap = fl_fbm3(centre * 1.6 + seed, vec2(1000.0), ang * (1.0 + floor(P_STIFFNESS * 3.0)));
            float open = smoothstep(0.0, 0.18, gap + (h.x - 0.5) * 0.12);
            if (open <= 0.0) continue;
            // the sun's image: an oval, soft at its rim
            vec2 d = (p - moved) * vec2(1.0, 1.35);
            float r = (0.28 + 0.22 * h.y) / cells * size;
            // overlapping sun images add up: where many gaps cluster they merge
            // into patches with the scalloped, rounded edges of real dapples
            light += open * smoothstep(r, r * (1.0 - soft), length(d));
        }
    }
    return clamp(light, 0.0, 1.0);
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    // the canopy's shade: mostly dark, a little lighter where it is thin
    vec2 sp = p + sway_at(p, ang, 1.0) * 0.6;
    float thin = fl_fbm3(sp * 1.4 + 3.0, vec2(1000.0), 0.0);
    vec3 col = mix(u_c0, u_c1, smoothstep(-0.35, 0.35, thin));
    // light that leaks through thin leaves: a soft glow where the canopy is thin
    col = mix(col, u_c2 * 0.55, smoothstep(0.15, 0.5, thin) * 0.35);
    // sun flecks: small and bright from gaps low down, big and faint from high up
    float low = flecks(p, ang, 7.0, 1.0, 0.45, 2.0);
    float high = flecks(p * 0.8 + 3.0, ang, 3.0, 1.0, 0.85, 7.0);
    float sun = max(low, high * 0.55);
    col = mix(col, u_c2, sun);
    col += u_c3 * pow(low, 3.0) * 0.35 * u_intensity;
    col *= 0.94 + 0.06 * fl_noise(p * 3.0, vec2(1000.0), 0.0);   // the wall's texture
    return vec4(col * fl_vignette(uv, 0.5), 1.0);
}

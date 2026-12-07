// Wind over desert dunes.
//
// Transverse dunes form across the wind: a long, gentle windward (stoss)
// slope rises to a sharp crest, then the steep lee slip face drops away at
// the angle of repose. Here the crests are sinuous and break up at random,
// with random heights, and smaller dunes ride on the big ones. The wind
// (blowing to the right) drives saltation: grains hop downwind, building
// irregular ripples that creep along the windward slopes, and blowing off the
// crests in gusty streamers. Ripples and streamers move whole tiles per loop.
//
// Physics: P_WIND, P_GUSTS, P_DUNES, P_RIPPLES, P_SUN
// Colours: u_c0 shadow, u_c1 sand, u_c2 sunlit sand, u_c3 blowing sand

// Position within a dune (0 trough … 0.78 crest … 1 trough) and its height.
float dune_profile(float s) {
    float crest = 0.78;
    return s < crest ? pow(s / crest, 1.6) : pow(1.0 - (s - crest) / (1.0 - crest), 2.2);
}

// Height of the dune field at P, and (out) where on its dune P lies.
float dune_height(vec2 p, out float s) {
    vec2 per = vec2(1000.0);
    vec2 w = vec2(fl_noise(p * 0.35 + vec2(2.0, 9.0), per, 0.0),
                  fl_noise(p * 0.35 + vec2(7.0, 3.0), per, 0.0));
    vec2 q = p + w * vec2(1.6, 0.6);                      // sinuous crests
    float x = q.x * 0.55 + 0.35 * fl_noise(q * vec2(0.2, 0.7), per, 0.0);
    s = fract(x);
    float idx = floor(x);
    // each dune (and each stretch of it) has its own height; some break up
    float amp = 0.55 + 0.45 * fl_noise(vec2(idx * 3.7, q.y * 0.6), per, 0.0) * 2.0;
    amp = clamp(amp, 0.05, 1.2);
    float h = dune_profile(s) * amp;
    // smaller dunes on the big ones
    float s2 = fract(x * 3.1 + 0.4 * fl_noise(q * 0.9, per, 0.0));
    h += 0.12 * dune_profile(s2) * smoothstep(0.1, 0.6, amp);
    return h * P_DUNES;
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    // seen at a low angle: the far dunes (top) squeezed towards a hazy horizon
    float horizon = 0.18;
    float y = max(uv.y - horizon, 0.002);
    float dist = 1.0 / (y + 0.1);
    vec2 p = vec2((uv.x - 0.5) * (u_res.x / u_res.y) * dist, dist * 1.8) * u_scale * 0.35;
    p = vec2(p.x * 0.8 + p.y * 0.6, p.y * 0.8 - p.x * 0.6);   // the wind blows across, at an angle
    float s;
    float h = dune_height(p, s);
    float sx;
    float e = 0.01 * dist;
    float hx = dune_height(p + vec2(e, 0.0), sx);
    float hy = dune_height(p + vec2(0.0, e), sx);
    vec3 n = normalize(vec3(-(hx - h) / e, -(hy - h) / e, 1.0));
    // a low sun from the upwind side (left), a little from behind
    vec3 sun = normalize(vec3(-0.85, -0.3, P_SUN * 1.6));
    float diffuse = max(dot(n, sun), 0.0);
    float lee = smoothstep(0.78, 0.86, s);                // the steep slip face
    vec3 col = mix(u_c0, u_c1, smoothstep(0.0, 0.55, diffuse));
    col = mix(col, u_c2, smoothstep(0.55, 1.0, diffuse));
    col = mix(col, u_c0 * 0.9, lee * (1.0 - P_SUN) * 0.6);
    // ripples: irregular, stretched across the wind, creeping downwind; only
    // on the windward slopes (the slip face avalanches them away)
    float k = floor(1.0 + P_WIND * 2.0);                  // tiles crept per loop
    vec2 rq = vec2(p.x * 14.0 - u_phase * 4.0 * k, p.y * 3.0);
    float ripple = 1.0 - abs(fl_noise(rq + vec2(0.0, 0.7 * fl_noise(p * 2.0, vec2(1000.0), 0.0)),
                                      vec2(4.0, 1000.0), 0.0) * 2.0);
    float stoss = smoothstep(0.05, 0.3, s) * (1.0 - smoothstep(0.7, 0.78, s));
    col *= 1.0 - P_RIPPLES * 0.12 * (ripple - 0.5) * stoss * (0.5 + diffuse);
    // gusts: patches of stronger wind of every size, drifting downwind at
    // random (flow noise moved whole tiles per loop, so it loops)
    float gust = fl_fbm3(vec2(p.x * 0.5 - u_phase * 4.0, p.y * 0.9), vec2(4.0, 1000.0), ang);
    gust = clamp(0.45 + 1.8 * gust * P_GUSTS + 0.35 * (1.0 - P_GUSTS), 0.0, 1.0);
    // where sand can be lifted: crests and upper windward slopes, more where
    // the slope faces the wind
    float off = smoothstep(0.5, 0.78, s) * (1.0 - smoothstep(0.92, 1.0, s));
    // streamers: thin, broken threads of sand in bands, each band racing
    // downwind at its own random speed
    float row = floor(p.y * 9.0);
    float hr = fl_hash(vec2(row, 3.7));
    float speed = 8.0 * (1.0 + floor(hr * 3.0)) * k;      // whole tiles per loop
    vec2 sq = vec2(p.x * 2.4 - u_phase * speed, p.y * 22.0 + hr * 9.0);
    float streak = fl_fbm3(sq, vec2(8.0, 1000.0), ang * (1.0 + floor(hr * 2.0)));
    float thread = smoothstep(0.05, 0.4, streak) * (0.4 + 0.6 * fl_hash(vec2(row, 8.1)));
    float blow = thread * off * gust * P_WIND;
    // saltation: single grains hopping downwind in parabolic arcs, each lane
    // of grains at its own speed, each grain at its own height and rhythm
    for (int lane = 0; lane < 2; lane++) {
        float fl = float(lane);
        vec2 gq = vec2(p.x, p.y + fl * 0.37) * vec2(26.0, 46.0);
        float grow = floor(gq.y);
        float lh = fl_hash(vec2(grow, 5.0 + fl));
        float kk = 48.0 + 8.0 * floor(lh * 4.0);          // cells per loop: whole, so it loops
        float xm = gq.x - u_phase * kk * k;
        float cell = floor(xm);
        float id = mod(cell, kk * k);                     // the same grains come round again
        vec2 h = fl_hash2(vec2(id, grow + fl * 31.0));
        if (h.x < 0.82) continue;
        float hop = fract(h.y * 7.0 + u_phase * floor(3.0 + h.x * 9.0));   // where in its hop
        float arc = 4.0 * hop * (1.0 - hop) * (0.2 + 0.6 * h.y);          // a parabola
        vec2 local = vec2(fract(xm) - 0.5, fract(gq.y) - 0.85 + arc);
        float g = smoothstep(0.18, 0.0, length(local * vec2(1.0, 1.7)));
        blow += g * off * gust * P_WIND * 0.75;
    }
    col = mix(col, u_c3, clamp(blow * u_intensity, 0.0, 0.85));
    // haze towards the horizon, and a pale sky above it
    float haze = smoothstep(0.55, 0.0, uv.y - horizon);
    col = mix(col, mix(u_c2, vec3(1.0), 0.35), haze * 0.75);
    vec3 sky = mix(mix(u_c2, vec3(1.0), 0.6), mix(u_c2, vec3(0.55, 0.7, 0.9), 0.55), 1.0 - uv.y / horizon);
    col = mix(sky, col, smoothstep(horizon - 0.004, horizon + 0.004, uv.y));
    return vec4(col, 1.0);
}

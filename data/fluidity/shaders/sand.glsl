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
    // gusts: they come and go along the dunes, at random but in step with the loop
    float gust = 0.5 + 0.5 * sin(TAU * (u_phase * 2.0 + fl_hash(vec2(floor(p.y * 1.5), 2.0))))
               * P_GUSTS;
    gust *= 0.6 + 0.4 * fl_noise(vec2(p.y * 2.0, 0.0), vec2(1000.0), ang * 2.0) * 2.0;
    // streamers blowing off the crests, downwind
    float off = smoothstep(0.65, 0.8, s) * (1.0 - smoothstep(0.95, 1.0, s));
    vec2 sq = vec2(p.x * 3.0 - u_phase * 8.0 * k, p.y * 18.0);
    float streak = fl_fbm3(sq, vec2(8.0, 1000.0), ang);
    float blow = smoothstep(0.0, 0.35, streak) * off * gust * P_WIND;
    // individual grains leaping off the crest
    vec2 gq = vec2(p.x * 40.0 - u_phase * 64.0 * k, p.y * 40.0);
    vec2 gc = floor(gq);
    float grain = step(0.93, fl_hash(vec2(mod(gc.x, 64.0 * k), gc.y)))
                * smoothstep(0.25, 0.0, length(fract(gq) - 0.5));
    blow += grain * off * gust * P_WIND * 0.6;
    col = mix(col, u_c3, clamp(blow * u_intensity, 0.0, 0.85));
    // haze towards the horizon, and a pale sky above it
    float haze = smoothstep(0.55, 0.0, uv.y - horizon);
    col = mix(col, mix(u_c2, vec3(1.0), 0.35), haze * 0.75);
    vec3 sky = mix(mix(u_c2, vec3(1.0), 0.6), mix(u_c2, vec3(0.55, 0.7, 0.9), 0.55), 1.0 - uv.y / horizon);
    col = mix(sky, col, smoothstep(horizon - 0.004, horizon + 0.004, uv.y));
    return vec4(col, 1.0);
}

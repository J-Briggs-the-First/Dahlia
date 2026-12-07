// Rain, falling under gravity past a soft canopy of leaves.
//
// Every drop is its own: a random place, a random size (most small, a few
// big: a heavy-tailed size distribution, as in real rain), and its own speed,
// the terminal velocity for its size (Gunn & Kinzer 1949; Atlas et al. 1973:
// v = 9.65 - 10.3 e^(-0.6 d) m/s for a drop d mm across), give or take the
// air it falls through. Big drops fall faster and, seen with a camera's
// shutter, leave longer streaks. Wind tilts the rain, each drop by its own
// speed, and gusts sway it; the rain thickens and thins in drifting bands.
// Four layers at different depths: the nearest are bigger, faster on screen
// and out of focus. Every drop falls a whole number of times per loop, and
// the bands drift whole tiles, so it loops seamlessly.
//
// Physics: P_HEAVINESS, P_DROPSIZE, P_WIND, P_GUSTS, P_DEPTH, P_SWAY
// Colours: u_c0 deep shade, u_c1 leaves, u_c2 sunlit leaves, u_c3 rain and sky

float rain_seg(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a;
    vec2 ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-7), 0.0, 1.0);
    return length(pa - ba * h);
}

// z: 0 far … 1 near
float rain_layer(vec2 uv, float aspect, float z, float seed) {
    vec2 r = vec2(uv.x * aspect, uv.y);
    // gusts: they come and go across the screen, at random but loop-locked
    float gust = P_GUSTS * 0.8 * fl_noise(vec2(r.x * 0.6 - u_phase * 4.0, seed),
                                          vec2(4.0, 1000.0), 0.0) * 2.0;
    float wind = (P_WIND + gust) * 1.8;                   // m/s sideways
    float slope = wind / 7.0;
    // bands of heavier and lighter rain drifting past
    float band = 0.55 + 0.9 * fl_noise(vec2(r.x * 1.1 - u_phase * 8.0, r.y * 0.6 + seed),
                                        vec2(8.0, 1000.0), 0.0);
    float cols = mix(90.0, 18.0, z) * (0.85 + 0.3 * fl_hash(vec2(seed, 1.0)));
    float off = seed * 0.137;                             // each layer on its own grid
    float xs = r.x - slope * r.y + off;                   // sheared along the mean tilt
    float col0 = floor(xs * cols);
    float lit = 0.0;
    for (int dc = -1; dc <= 1; dc++) {
        float col = col0 + float(dc);
        for (int i = 0; i < 4; i++) {
            vec2 hc = vec2(col, float(i) * 13.0 + seed * 71.0);
            float h1 = fl_hash(hc);
            float h2 = fl_hash(hc + vec2(3.1, 1.7));
            float h3 = fl_hash(hc + vec2(5.7, 8.2));
            float h4 = fl_hash(hc + vec2(9.3, 4.4));
            float h5 = fl_hash(hc + vec2(2.2, 6.6));
            if (h4 > 0.5 * P_HEAVINESS * band) continue;
            float d = mix(0.4, 4.5, h1 * h1 * h1) * P_DROPSIZE;       // most small, a few big
            float vt = max(1.0, 9.65 - 10.3 * exp(-0.6 * d));        // terminal velocity
            vt *= 0.9 + 0.2 * h5;                                     // eddies in the air
            float k = max(1.0, floor(vt * (0.7 + 1.5 * z) + h5 * 1.99)); // whole falls per loop
            float y = fract(h2 + u_phase * k) * 1.8 - 0.4;            // the drop's head
            float tilt = slope * (7.0 / vt) * 0.35 + slope * 0.65 + (h3 - 0.5) * 0.05;
            // anywhere in its column (and a little beyond), back on screen
            float x = (col + h3 * 1.6 - 0.3) / cols - off + slope * y + (tilt - slope) * (y - 0.5);
            vec2 head = vec2(x, y);
            vec2 dir = normalize(vec2(tilt, 1.0));
            float len = vt * mix(0.005, 0.022, z) * (0.5 + h4 * 2.0 / max(0.5 * P_HEAVINESS, 0.01));
            len = min(len, 0.22);
            float width = mix(0.0006, 0.0028, z) * (0.6 + 0.22 * d);
            float soft = width * (1.0 + P_DEPTH * z * z * 6.0);       // the nearest are out of focus
            float dist = rain_seg(r, head - dir * len, head);
            float along = clamp(dot(r - (head - dir * len), dir) / len, 0.0, 1.0);
            float b = smoothstep(soft + width, width * 0.3, dist) * (0.25 + 0.75 * h1);
            b *= 0.4 + 0.6 * along;                                   // brightest at the head
            // now and then a drop catches the light
            b *= 1.0 + 1.5 * pow(max(0.0, sin(TAU * (u_phase * floor(2.0 + h2 * 5.0) + h5))), 24.0);
            b *= mix(0.5, 1.0, z) / (1.0 + P_DEPTH * z * 1.5);
            lit = max(lit, b);
        }
    }
    return lit;
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    vec2 per = vec2(1000.0);
    float aspect = u_res.x / u_res.y;
    // the canopy: soft, out-of-focus leaves that sway in the gusts
    vec2 sway = vec2(sin(ang + p.y * 1.3), cos(ang * 2.0 + p.x)) * 0.05 * P_SWAY;
    float leaves = fl_fbm3(p * 0.9 + sway + vec2(4.0, 1.0), per, ang * floor(1.0 + P_SWAY * 2.0));
    float light = fl_fbm3(p * 0.5 + vec2(1.0, 8.0), per, -ang);
    vec3 col = mix(u_c0, u_c1, smoothstep(-0.25, 0.25, leaves));
    col = mix(col, u_c2, smoothstep(0.05, 0.4, leaves + light * 0.8));
    col += u_c3 * 0.35 * smoothstep(0.55, 0.0, length((uv - vec2(0.55, -0.05)) * vec2(1.0, 1.6)));
    // drops landing on leaves: brief glints at random places and times
    vec2 g = p * 6.0;
    vec2 gc = floor(g);
    float gh = fl_hash(gc + 0.5);
    float flash = pow(max(0.0, sin(TAU * (u_phase * floor(2.0 + gh * 4.0) + gh))), 40.0);
    float spot = smoothstep(0.12, 0.0, length(fract(g) - 0.5 - (fl_hash2(gc) - 0.5) * 0.6));
    col += u_c3 * flash * spot * step(0.55, gh) * 0.6 * smoothstep(0.0, 0.3, leaves + light);
    // the rain: four layers from far to near
    float rain = rain_layer(uv, aspect, 0.0, 1.0) * 0.5
               + rain_layer(uv, aspect, 0.33, 2.0) * 0.65
               + rain_layer(uv, aspect, 0.66, 3.0) * 0.8
               + rain_layer(uv, aspect, 1.0, 4.0);
    col = mix(col, u_c3, clamp(rain * u_intensity, 0.0, 1.0));
    // a veil of fine rain and mist, thicker the heavier it rains
    col = mix(col, u_c3, 0.06 * P_HEAVINESS * smoothstep(1.0, 0.2, uv.y));
    return vec4(col * fl_vignette(uv, 0.5), 1.0);
}

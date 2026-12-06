// Rain, falling under gravity past a soft canopy of leaves.
//
// Every drop has its own random position, size and brightness. It falls at
// its terminal velocity, which grows with its size (Gunn & Kinzer 1949,
// Atlas et al. 1973: v = 9.65 - 10.3 e^(-0.6 d) m/s for d mm), so big drops
// fall faster and, seen with a camera's shutter, leave longer streaks. Wind
// tilts the rain and gusts sway it. Three layers at different depths: the
// nearest are bigger, faster on screen and out of focus.
// Each drop crosses the screen a whole number of times per loop: seamless.
//
// Physics: P_HEAVINESS, P_DROPSIZE, P_WIND, P_GUSTS, P_DEPTH, P_SWAY
// Colours: u_c0 deep shade, u_c1 leaves, u_c2 sunlit leaves, u_c3 rain and sky

float seg_dist(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a;
    vec2 ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-7), 0.0, 1.0);
    return length(pa - ba * h);
}

// z: 0 far … 1 near
float rain_layer(vec2 uv, float aspect, float z, float seed) {
    vec2 r = vec2(uv.x * aspect, uv.y);
    float gust = P_GUSTS * 0.7 * sin(TAU * (u_phase * 2.0 + r.y * 0.35 + r.x * 0.12 + seed));
    float wind = (P_WIND + gust) * 1.8;                   // m/s sideways
    float slope = wind / 7.0;                             // the layer's mean tilt
    float cols = mix(95.0, 22.0, z);                      // columns per screen height
    float xs = r.x - slope * r.y;
    float col0 = floor(xs * cols);
    float lit = 0.0;
    for (int dc = -1; dc <= 1; dc++) {
        float col = col0 + float(dc);
        for (int i = 0; i < 3; i++) {
            vec2 hc = vec2(col, float(i) * 13.0 + seed * 71.0);
            float h1 = fl_hash(hc);
            float h2 = fl_hash(hc + vec2(3.1, 1.7));
            float h3 = fl_hash(hc + vec2(5.7, 8.2));
            float h4 = fl_hash(hc + vec2(9.3, 4.4));
            if (h4 > 0.42 * P_HEAVINESS) continue;
            float d = mix(0.5, 4.0, h1 * h1) * P_DROPSIZE;            // diameter, mm
            float vt = max(1.0, 9.65 - 10.3 * exp(-0.6 * d));        // terminal velocity, m/s
            float k = max(1.0, floor(vt * (0.8 + 1.4 * z) + 0.5));    // whole falls per loop
            float y = fract(h2 + u_phase * k) * 1.7 - 0.35;           // the drop's head
            // lighter, slower drops are blown further off vertical
            float tilt = mix(slope, wind / vt, 0.2);
            float x = (col + 0.15 + 0.7 * h3) / cols + slope * y + (tilt - slope) * (y - 0.5);
            vec2 head = vec2(x, y);
            vec2 dir = normalize(vec2(tilt, 1.0));
            float len = vt * mix(0.006, 0.02, z) * (0.7 + 0.6 * h2);  // motion blur
            float width = mix(0.0007, 0.0026, z) * (0.6 + 0.2 * d);
            float soft = width * (1.0 + P_DEPTH * z * z * 5.0);       // nearest are out of focus
            float dist = seg_dist(r, head - dir * len, head);
            float along = clamp(dot(r - (head - dir * len), dir) / len, 0.0, 1.0);
            float b = smoothstep(soft + width, width * 0.3, dist) * (0.35 + 0.65 * h1);
            b *= 0.45 + 0.55 * along;                                  // brightest at the head
            b *= mix(0.55, 1.0, z) / (1.0 + P_DEPTH * z * 1.5);       // blur spreads the light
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
    // the rain: far, middle and near
    float rain = rain_layer(uv, aspect, 0.0, 1.0) * 0.55
               + rain_layer(uv, aspect, 0.5, 2.0) * 0.75
               + rain_layer(uv, aspect, 1.0, 3.0);
    col = mix(col, u_c3, clamp(rain * u_intensity, 0.0, 1.0));
    // a veil of fine rain and mist, thicker the heavier it rains
    col = mix(col, u_c3, 0.06 * P_HEAVINESS * smoothstep(1.0, 0.2, uv.y));
    return vec4(col * fl_vignette(uv, 0.5), 1.0);
}

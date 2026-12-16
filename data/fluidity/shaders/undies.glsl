// A whole screen of knickers, of every kind, drifting past each other.
//
// Eight cuts, each drawn from its half-width at every height: a classic
// brief, a bikini, a high-waist, a thong, a string bikini (a triangle on
// strings), boyshorts (legs, with a notch between them), a low hipster, and a
// frilly brief. Each piece has its own fabric: plain, polka dots, stripes,
// hearts or gingham, and some have a lace edge, a contrasting waistband and a
// bow. All of it is drawn in the piece's own coordinates, so the pattern moves
// with the fabric.
//
// They hang in three layers, the nearest biggest, casting soft shadows on the
// ones behind. Each row drifts its own way (neighbouring rows pass each other)
// by whole cells per loop, and the pieces repeat every DRIFT_CELLS cells along
// a row, so the end of a loop is its start. On the way each piece wanders,
// sways and may spin round; the fabric ripples, catching the light; and now
// and then a piece turns over (a flip about its upright: we see its back), is
// folded in half and opened out again, or rolls up from the bottom like a
// blind and unrolls. Every rhythm is a whole number of beats per loop.
//
// Physics: P_DRIFT, P_TUMBLE, P_FOLD, P_FLUTTER, P_FRILLS, P_PATTERNS,
//          P_VARIETY, P_CROWD
// Colours: u_c0 background, u_c1 u_c2 u_c3 the fabrics

#define DRIFT_CELLS 12.0

// The cut of type T: a = (waist height, hip half-width, where the leg opening
// starts, crotch half-width); b = (bottom, how high the leg is cut, the notch
// between boyshort legs, strings). The back of a thong is a T.
void un_cut(float t, float back, out vec4 a, out vec4 b) {
    if (t < 0.5)      { a = vec4(0.55, 0.92, 0.05, 0.22); b = vec4(-0.75, 1.6, 0.0, 0.0); }
    else if (t < 1.5) { a = vec4(0.38, 0.98, 0.22, 0.17); b = vec4(-0.7, 2.2, 0.0, 0.0); }
    else if (t < 2.5) { a = vec4(0.82, 0.86, -0.08, 0.24); b = vec4(-0.8, 1.4, 0.0, 0.0); }
    else if (t < 3.5) { a = vec4(0.45, 1.0, 0.32, 0.08); b = vec4(-0.78, 3.2, 0.0, 0.0); }
    else if (t < 4.5) { a = vec4(0.3, 0.55, 0.28, 0.12); b = vec4(-0.7, 1.7, 0.0, 1.0); }
    else if (t < 5.5) { a = vec4(0.5, 0.92, -0.6, 0.92); b = vec4(-0.62, 1.0, 0.28, 0.0); }
    else if (t < 6.5) { a = vec4(0.28, 1.0, -0.12, 0.26); b = vec4(-0.75, 1.3, 0.0, 0.0); }
    else              { a = vec4(0.5, 0.9, 0.08, 0.2); b = vec4(-0.72, 1.8, 0.0, 0.0); }
    if (back > 0.5) {
        if (t > 2.5 && t < 3.5) { a.w = 0.04; b.y = 7.0; }      // a thong's back: a T
        else { a.w *= 1.25; b.y *= 0.8; }                        // more seat
    }
}

// How far P is inside the cut (negative outside), in the piece's units; and
// (out) where its waistband and leg openings are.
float un_shape(vec2 p, vec4 a, vec4 b, out float waist, out float leg) {
    float ax = abs(p.x);
    float top = a.x + 0.07 * p.x * p.x - 0.03;               // the waist rises at the hips
    float hw;
    if (p.y > a.z) {
        hw = a.y * (1.0 - 0.05 * (p.y - a.z));
    } else {
        float t = clamp((p.y - b.x) / max(a.z - b.x, 0.01), 0.0, 1.0);
        hw = mix(a.w, a.y, pow(t, b.y));
    }
    float side = hw - ax;
    float d = min(min(side, top - p.y), p.y - b.x);
    // boyshorts: two short legs with a notch between them
    if (b.z > 0.0) {
        float nw = b.z * (1.0 - (p.y - b.x) / 0.32);
        d = min(d, max(ax - nw, p.y - b.x - 0.32));
    }
    // a string bikini hangs from strings tied at the hips
    if (b.w > 0.5) {
        float s = 0.025 - abs(p.y - (top - 0.025));
        d = max(d, min(s, 1.0 - ax));
    }
    waist = top - p.y;
    leg = p.y < a.z + 0.05 ? side : 1.0;
    return d;
}

// A heart, its point down: negative inside.
float un_heart(vec2 q) {
    q *= 3.3;
    q.y -= 0.25;
    float k = q.x * q.x + q.y * q.y - 1.0;
    return k * k * k - q.x * q.x * q.y * q.y * q.y;
}

// Turn the hue of C by A radians (round the grey axis).
vec3 un_hue(vec3 c, float a) {
    vec3 k = vec3(0.57735);
    float ca = cos(a);
    return c * ca + cross(k, c) * sin(a) + k * dot(k, c) * (1.0 - ca);
}

// One side of a piece at local point P: its colour, and (returned) coverage.
// H and G are the piece's random numbers; BACK is 1 when we see its back.
float un_piece(vec2 p, vec4 h, vec4 g, float back, float px, out vec3 col) {
    float type = floor(h.x * 8.0);
    vec4 a, b;
    un_cut(type, back, a, b);
    float waist, leg;
    float d = un_shape(p, a, b, waist, leg);
    // the fabric: one of the palette's colours, its hue turned a little
    float pick = floor(h.y * 3.0);
    vec3 base = pick < 0.5 ? u_c1 : (pick < 1.5 ? u_c2 : u_c3);
    vec3 other = pick < 0.5 ? u_c2 : (pick < 1.5 ? u_c3 : u_c1);
    base = clamp(un_hue(base, (g.x - 0.5) * 2.4 * P_VARIETY), 0.0, 1.0);
    base *= 1.0 + (g.y - 0.5) * 0.4 * P_VARIETY;
    vec3 ink = mix(vec3(1.0, 0.98, 0.96), other, step(0.5, g.z));
    col = base;
    // the pattern
    if (g.w < P_PATTERNS) {
        float kind = floor(fract(g.w * 37.0) * 5.0);
        vec2 q = p * (5.0 + floor(h.z * 3.0));
        float on = 0.0;
        if (kind < 0.5) {                                     // polka dots
            on = smoothstep(0.24, 0.2, length(fract(q + vec2(0.5 * floor(q.y), 0.0)) - 0.5));
        } else if (kind < 1.5) {                              // stripes
            float s = h.w > 0.5 ? q.y : (q.x + q.y) * 0.7;
            on = smoothstep(0.04, 0.0, abs(fract(s) - 0.5) - 0.2);
        } else if (kind < 2.5) {                              // hearts
            on = step(un_heart(fract(q * 0.8) - 0.5), 0.0);
        } else if (kind < 3.5) {                              // gingham
            vec2 c = step(0.5, fract(q * 0.8));
            on = 0.35 * (c.x + c.y);
        } else {                                              // pinstripes
            on = smoothstep(0.08, 0.0, abs(fract(q.x * 1.4) - 0.5) - 0.02);
        }
        col = mix(col, ink, on * 0.85);
    }
    // the waistband, a shade apart (or the trim colour)
    float band = smoothstep(0.0, 0.01, waist) * smoothstep(0.13, 0.11, waist) * (1.0 - b.w);
    col = mix(col, mix(base * 0.78, ink, step(0.7, h.z)), band);
    // lace along the leg openings (and the frilly brief everywhere): a
    // scalloped edge just outside the cut, with holes
    float frilly = type > 6.5 ? 1.0 : step(fract(h.w * 13.0), P_FRILLS * 0.7);
    float cover = smoothstep(-px, px, d);
    if (frilly > 0.5 && b.w < 0.5) {
        float along = leg < 0.99 ? p.y * 26.0 : p.x * 22.0;
        float lip = 0.07 * (0.55 + 0.45 * abs(cos(along)));
        float lace = smoothstep(-lip - px, -lip + px, d) * (1.0 - cover);
        lace *= step(p.y - b.x, 0.0) < 0.5 ? 1.0 : 0.0;        // not under the crotch
        float holes = smoothstep(0.3, 0.22, length(fract(vec2(along / PI, d * 30.0)) - 0.5));
        vec3 lc = mix(ink, vec3(1.0), 0.5);
        col = mix(col, lc, lace);
        cover = max(cover, lace * (1.0 - 0.6 * holes));
    }
    // a bow at the front of the waist
    if (fract(h.z * 7.0) < P_FRILLS && back < 0.5) {
        vec2 bp = p - vec2(0.0, a.x - 0.1);
        float bow = step(abs(bp.y), 0.7 * abs(bp.x)) * step(abs(bp.x), 0.11);
        bow = max(bow, step(length(bp), 0.035));
        col = mix(col, ink * 0.95, bow);
        cover = max(cover, bow);
    }
    // the back of the fabric is a little duller
    col *= 1.0 - 0.18 * back;
    return cover;
}

// How a piece moves: its transform from cell space to its own coordinates.
// Returns local P, and (out) the fold or flip, how rolled up, and the light.
vec2 un_local(vec2 v, vec4 h, vec4 g, float ang, out float flip, out float halffold,
              out float furl, out float light) {
    // sway and, for some, whole turns per loop
    float spin = h.w < 0.25 * P_TUMBLE ? (h.y < 0.5 ? -1.0 : 1.0) : 0.0;
    float sway = 0.45 * P_TUMBLE * sin(TAU * (u_phase * floor(1.0 + g.x * 3.0) + h.z));
    v = fl_rot(v, sway + TAU * u_phase * spin);
    // the fabric ripples, a wave running across it
    float k = floor(2.0 + g.y * 3.0);
    float w = TAU * (u_phase * k + g.z) + v.y * 3.0 + v.x * 1.4;
    v.x += 0.07 * P_FLUTTER * sin(w);
    v.y += 0.03 * P_FLUTTER * sin(TAU * (u_phase * (k + 1.0) + g.w) + v.x * 2.0 - v.y * 1.1);
    light = 1.0 + 0.22 * P_FLUTTER * cos(w);
    // turning over (a flip about the upright), folding in half, or rolling up
    float mode = fract(g.w * 91.0);
    float beat = pow(max(sin(TAU * (u_phase * floor(1.0 + h.x * 2.0) + g.x)), 0.0), 2.0);
    flip = 1.0;
    halffold = 1.0;
    furl = 0.0;
    if (mode < 0.33 * P_FOLD) {
        flip = cos(TAU * (u_phase * (h.z < 0.5 ? 1.0 : 2.0) + g.y));
    } else if (mode < 0.66 * P_FOLD) {
        halffold = cos(PI * fl_ease(beat, 2.0));
    } else if (mode > 1.0 - 0.3 * P_FLUTTER) {
        furl = fl_ease(beat, 2.0) * 0.75;
    }
    return v;
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    float aspect = u_res.x / max(u_res.y, 1.0);
    vec2 q = vec2((uv.x - 0.5) * aspect, 0.5 - uv.y);
    // the ground: the background colour, lit softly from above, and a weave
    vec3 col = u_c0 * (0.88 + 0.2 * (0.5 + q.y));
    col *= 1.0 + 0.03 * fl_noise(vec2(uv.x * aspect, uv.y) * 220.0, vec2(1000.0), 0.0);
    float drift = floor(P_DRIFT + 0.5) * DRIFT_CELLS;
    for (int li = 0; li < 3; li++) {
        float l = float(li);
        float cs = (0.24 + 0.12 * l) / max(u_scale, 0.2);        // cell size: nearer is bigger
        float px = 1.0 / max(u_res.y, 1.0) / cs;
        vec2 gq = q / cs + vec2(l * 3.7, l * 1.9 + u_seed);
        // pieces of this layer reach into neighbouring cells, so look at the
        // four cells round the nearest corner; draw them in a fixed order
        float rb = floor(gq.y - 0.5);
        vec3 shade = vec3(0.0);
        float shadow = 0.0;
        vec4 layer = vec4(0.0);
        for (int rj = 0; rj < 2; rj++) {
            float row = rb + float(rj);
            float dir = mod(row, 2.0) < 0.5 ? 1.0 : -1.0;
            float speed = drift * (1.0 + floor(fl_hash(vec2(row, l + 4.0)) * 1.999));
            float gx = gq.x - dir * u_phase * speed;
            float cb = floor(gx - 0.5);
            for (int cj = 0; cj < 2; cj++) {
                float cell = cb + float(cj);
                vec2 id = vec2(mod(cell, DRIFT_CELLS), row + l * 57.0);
                vec4 h = vec4(fl_hash2(id + 0.37), fl_hash2(id + 11.2));
                vec4 g = vec4(fl_hash2(id + 23.9), fl_hash2(id + 41.4));
                if (fract(h.x * 53.0 + h.y * 17.0) > 0.3 + 0.7 * P_CROWD) continue;
                // wandering round its place
                vec2 wander = 0.1 * vec2(sin(TAU * (u_phase * floor(1.0 + g.y * 2.0) + h.w)),
                                          sin(TAU * (u_phase * floor(1.0 + g.z * 2.0) + g.x)));
                // half its size, in cells: small enough that, turned, rippling and
                // wandering, it never reaches past the four cells we look at
                float hs = 0.5 * (0.7 + 0.18 * g.w);
                vec2 v = (vec2(gx, gq.y) - vec2(cell + 0.5, row + 0.5) - wander) / hs;
                float flip, halffold, furl, light;
                vec2 p = un_local(v, h, g, ang, flip, halffold, furl, light);
                float lpx = px / hs;
                // rolled up from the bottom like a blind: the fabric below the
                // roll is gone into it
                float a0 = 0.6;
                p.y = a0 - (a0 - p.y) / (1.0 - furl);
                float tube = furl * smoothstep(0.35 * (1.0 - furl) + 0.25, 0.0, p.y + 0.8) * step(-0.85, p.y);
                // the shadow it casts on the layers behind (down and right)
                vec2 sp = v - vec2(0.09, -0.12) / hs;
                float sw, sl;
                vec4 sa, sb;
                un_cut(floor(h.x * 8.0), 0.0, sa, sb);
                float sd = un_shape(vec2(sp.x / max(abs(flip), 0.15), sp.y), sa, sb, sw, sl);
                shadow = max(shadow, smoothstep(-0.12, 0.18, sd) * (0.5 + 0.5 * abs(flip)));
                // the piece: flipped (we see its back when FLIP < 0), or with
                // its left half folded over on to its right
                vec3 c1 = vec3(0.0);
                float a1 = 0.0;
                float side = 1.0;
                if (abs(flip) > 0.02) {
                    float back = flip < 0.0 ? 1.0 : 0.0;
                    vec2 fp = vec2(p.x / flip, p.y);
                    if (halffold < 0.999 && p.x < 0.0 && halffold > 0.0) fp.x = p.x / halffold;
                    a1 = un_piece(fp, h, g, back, lpx / abs(flip), c1);
                    if (halffold < 0.999 && p.x < 0.0 && halffold <= 0.0) a1 = 0.0;
                    side = 0.72 + 0.28 * abs(flip);
                }
                c1 *= light * side * (1.0 - 0.35 * tube);
                // the folded-over half, on top, showing its back
                if (halffold < 0.0 && p.x > 0.0) {
                    vec3 c2;
                    float a2 = un_piece(vec2(p.x / halffold, p.y), h, g, 1.0,
                                        lpx / max(-halffold, 0.05), c2);
                    c2 *= light * (0.7 + 0.3 * -halffold);
                    c1 = mix(c1, c2, a2);
                    a1 = max(a1, a2);
                    shadow = max(shadow, a2 * 0.3);
                }
                layer = layer * (1.0 - a1) + vec4(c1, 1.0) * a1;      // over (premultiplied)
            }
        }
        // distant layers are a little hazed towards the background
        float haze = 0.28 * (2.0 - l) / 2.0;
        layer.rgb = layer.rgb * (1.0 - haze) + u_c0 * haze * layer.a;
        col *= 1.0 - 0.28 * shadow * (1.0 - layer.a) * u_intensity;
        col = col * (1.0 - layer.a) + layer.rgb;
    }
    return vec4(col, 1.0);
}

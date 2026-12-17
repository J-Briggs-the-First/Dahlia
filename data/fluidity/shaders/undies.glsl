// Lace lingerie falling slowly, like snowflakes, on to a heap.
//
// Sixteen kinds, all cut to the same hip width (half of it is 1), so every
// piece is the same size and in proportion: lace thongs (plain, strappy, with
// a cage of straps behind, or with a deep lace V laced up the front), G-strings
// (some strung with pearls), satin string bikinis tied with bows or held by
// O-rings, cheeky briefs (laced up the back, or frilled across it), satin
// briefs with a lace V, dotted tulle briefs, lace boyshorts, high-waisted lace
// briefs (some with suspenders), satin French knickers with a lace hem, and
// sheer mesh tangas bound in a contrasting trim. Each is drawn from its
// half-width at every height, and each piece's rise, leg and gusset vary a
// little, so no two are quite alike.
//
// Lace is a sheer hexagonal net carrying dense flowers, roses and sprays of leaves,
// each outlined in a raised cord; its edges are scalloped. Satin is opaque,
// with a soft sheen that moves as the fabric turns. Everything is drawn in
// the piece's own coordinates, so the lace moves with it.
//
// The pieces fall in columns slanted a little by the wind, swinging from side
// to side like a falling leaf (tilting into each swing, a little faster at
// the bottom of it), rippling, and now and then turning over to show the
// back. As one reaches the heap it slows, settles flat and lies there, and in
// time sinks into the heap. A farther layer, smaller and hazier, falls behind
// the heap. The heap is a still jumble of the same pieces, darker deeper in.
//
// Each piece lives one loop (falling, resting, sinking), its start offset in
// time, and every rhythm is a whole number of beats per loop, so the end of
// the loop is its start.
//
// Physics: P_WIND, P_SWAY, P_TUMBLE, P_FLUTTER, P_SHEER, P_HEAP, P_VARIETY,
//          P_CROWD
// Colours: u_c0 the backdrop, u_c1 u_c2 u_c3 the fabrics (mostly the first two)

#define UN_SLOTS 3

// The heap's height above the bottom at X (screen heights).
float un_heap(float x) {
    float hh = 0.07 + 0.2 * P_HEAP;
    return hh * (0.72 + 0.3 * sin(1.9 * x + 1.3 + u_seed) + 0.1 * sin(4.3 * x + 0.4 + 2.0 * u_seed));
}

// The cut of kind T: a = (waist height, hip half-width, where the leg
// opening starts, crotch half-width); b = (bottom, how high the leg is cut,
// the V at the front of the waist (the flare, for French knickers), and
// 1 strings / 2 a boyshort hem / 3 three straps at each hip / 4 French legs).
// Every kind keeps the same hip width; J (the piece's own random numbers)
// varies the rest of its cut a little, as no two pairs are quite alike.
void un_cut(float t, float back, vec4 j, out vec4 a, out vec4 b) {
    if (t < 0.5)       { a = vec4(0.42, 0.96, 0.26, 0.11); b = vec4(-0.74, 2.6, 0.0, 0.0); }  // lace thong
    else if (t < 1.5)  { a = vec4(0.46, 0.98, 0.14, 0.17); b = vec4(-0.74, 1.9, 0.0, 0.0); }  // laced cheeky
    else if (t < 2.5)  { a = vec4(0.30, 0.34, 0.26, 0.05); b = vec4(-0.66, 1.15, 0.0, 1.0); } // G-string
    else if (t < 3.5)  { a = vec4(0.32, 0.64, 0.28, 0.15); b = vec4(-0.70, 1.5, 0.0, 1.0); }  // string bikini
    else if (t < 4.5)  { a = vec4(0.52, 0.99, -0.5, 0.99); b = vec4(-0.52, 1.0, 0.0, 2.0); }  // boyshorts
    else if (t < 5.5)  { a = vec4(0.80, 0.92, -0.04, 0.21); b = vec4(-0.76, 1.45, 0.0, 0.0); } // high-waisted
    else if (t < 6.5)  { a = vec4(0.38, 0.97, 0.18, 0.15); b = vec4(-0.72, 2.0, 0.0, 0.0); }  // mesh tanga
    else if (t < 7.5)  { a = vec4(0.52, 0.96, 0.22, 0.11); b = vec4(-0.74, 2.5, 0.3, 0.0); }  // laced V thong
    else if (t < 8.5)  { a = vec4(0.36, 0.55, 0.26, 0.10); b = vec4(-0.74, 1.8, 0.0, 3.0); }  // strappy thong
    else if (t < 9.5)  { a = vec4(0.50, 0.95, -0.66, 0.95); b = vec4(-0.62, 1.0, 0.1, 4.0); } // French knickers
    else if (t < 10.5) { a = vec4(0.44, 0.97, 0.12, 0.18); b = vec4(-0.74, 1.7, 0.0, 0.0); }  // ruffled cheeky
    else if (t < 11.5) { a = vec4(0.74, 0.93, -0.02, 0.2); b = vec4(-0.76, 1.5, 0.0, 0.0); }  // with suspenders
    else if (t < 12.5) { a = vec4(0.40, 0.96, 0.26, 0.11); b = vec4(-0.74, 2.6, 0.0, 0.0); }  // cage-back thong
    else if (t < 13.5) { a = vec4(0.50, 0.96, 0.08, 0.2); b = vec4(-0.75, 1.6, 0.0, 0.0); }   // dotted tulle
    else if (t < 14.5) { a = vec4(0.46, 0.97, 0.16, 0.18); b = vec4(-0.74, 1.8, 0.0, 0.0); }  // satin, lace V
    else               { a = vec4(0.34, 0.6, 0.26, 0.13); b = vec4(-0.70, 1.7, 0.0, 1.0); }   // O-ring tanga
    // no two alike: the rise, the leg and the gusset vary a little
    float boy = step(1.5, b.w) * step(b.w, 2.5) + step(3.5, b.w);
    a.x += (j.w - 0.5) * 0.1;
    b.y *= mix(0.85 + 0.35 * j.y, 1.0, boy);
    a.w *= mix(0.85 + 0.3 * j.x, 1.0, boy);
    if (back > 0.5) {
        if (t < 0.5 || (t > 6.5 && t < 8.5) || (t > 11.5 && t < 12.5)) {
            a.w = 0.035; b.y = 7.0; b.z = 0.0; a.y = max(a.y, 0.4);      // a thong's back: a T
        } else if (t > 1.5 && t < 2.5) { a.y = 0.12; a.w = 0.025; }       // a G-string's: next to nothing
        else if ((t > 5.5 && t < 6.5) || t > 14.5) { a.w = 0.07; b.y = 3.5; }   // tangas: cheeky
        else if (b.w < 1.5 && (t < 3.5 || t > 4.5)) { a.w *= 1.3; b.y *= 0.8; }  // briefs: more seat
    }
}

// How far P is inside the cut (negative outside), and (out) how far from the
// waistband and from the leg openings.
float un_shape(vec2 p, vec4 a, vec4 b, out float waist, out float leg) {
    float ax = abs(p.x);
    float legs = step(1.5, b.w) * step(b.w, 2.5) + step(3.5, b.w);     // boyshorts, French legs
    float top = a.x + 0.06 * p.x * p.x - (1.0 - legs) * b.z * max(0.0, 1.0 - ax / 0.55);
    float bot = b.x;
    if (b.w > 1.5 && b.w < 2.5) bot += 0.22 * (1.0 - ax) * (1.0 - ax);  // boyshorts: the hem rises to the middle
    if (b.w > 3.5) bot += 0.24 * pow(max(0.0, 1.0 - ax / 0.42), 1.5);    // French: the legs part at the middle
    float hw;
    if (p.y > a.z) {
        hw = a.y * (1.0 - 0.04 * (p.y - a.z));
    } else {
        float t = clamp((p.y - bot) / max(a.z - bot, 0.01), 0.0, 1.0);
        hw = mix(a.w, a.y, pow(t, b.y));
    }
    if (b.w > 3.5) hw *= 1.0 + b.z * max(0.0, 0.25 - p.y);              // ...and flare
    float side = hw - ax;
    float d = min(min(side, top - p.y), p.y - bot);
    if (b.w > 0.5 && b.w < 1.5) {                            // strings round to the hips
        float s = 0.02 - abs(p.y - (a.x - 0.02));
        d = max(d, min(s, 1.0 - ax));
    } else if (b.w > 2.5 && b.w < 3.5) {                     // three straps at each hip
        float y0 = a.x - 0.02;
        float s = 0.016 - min(abs(p.y - y0), min(abs(p.y - y0 + 0.1), abs(p.y - y0 + 0.2)));
        d = max(d, min(min(s, 1.0 - ax), ax - hw + 0.05));
    }
    waist = top - p.y;
    leg = legs > 0.5 ? p.y - bot : (p.y < a.z + 0.05 ? side : 9.0);
    return d;
}

// Lace at P (PX: a pixel, in the same units): (how much light it stops, how
// much of it is raised cord).
vec2 un_lace(vec2 p, float px, float seed) {
    // the net: a fine hexagonal mesh, fading to its average where too fine to see
    vec2 q = p * 21.0;
    float n = max(abs(fract(q.x) - 0.5), max(abs(fract(0.5 * q.x + 0.866 * q.y) - 0.5),
                                            abs(fract(0.5 * q.x - 0.866 * q.y) - 0.5)));
    float fine = clamp(px * 21.0 * 2.2 - 0.3, 0.0, 1.0);
    float net = mix(smoothstep(0.39, 0.47, n), 0.32, fine);
    float sheer = mix(0.72, 0.22, P_SHEER);
    float alpha = sheer + (1.0 - sheer) * 0.6 * net;
    // the motifs: flowers and sprays of leaves on a staggered grid
    float cell = 0.33 + 0.15 * fract(seed * 1.37);
    vec2 m = p / cell + vec2(seed * 7.13, seed * 3.71);
    m.x += 0.5 * floor(m.y);
    vec2 id = floor(m);
    vec2 f = fract(m) - 0.5;
    float hh = fl_hash(id + seed);
    f = fl_rot(f, hh * TAU);
    float F;
    float kind = fract(hh + fract(seed * 0.61));
    if (kind < 0.25) {
        // a rose: petals wound in a spiral
        float r = length(f);
        float th = atan(f.y, f.x);
        F = min(0.4 - r, 0.2 - abs(fract(r * 7.0 - th / TAU) - 0.5));
        F = min(F, r - 0.04);
    } else if (kind < 0.6) {
        // a flower: five petals round an eyelet
        float r = length(f);
        float th = atan(f.y, f.x);
        float R = 0.4 * (0.55 + 0.45 * abs(cos(2.5 * th)));
        F = min(R - r, r - 0.07);
        F = min(F, abs(r - 0.21) - 0.014 + 0.03 * step(0.3, r));   // a ring of open-work
    } else {
        // a spray of three leaves, each split down its vein
        F = -1.0;
        vec2 o = f + vec2(0.0, 0.46);
        for (int k = 0; k < 3; k++) {
            float an = (float(k) - 1.0) * 0.7;
            vec2 dir = vec2(sin(an), cos(an));
            float u = dot(o, dir) - 0.04;
            float v = dot(o, vec2(dir.y, -dir.x));
            float L = k == 1 ? 0.9 : 0.68;
            float hw = 0.17 * pow(sin(PI * clamp(u / L, 0.0, 1.0)), 0.7);
            float leaf = min(min(hw - abs(v), min(u, L - u)), abs(v) - 0.014);
            F = max(F, leaf);
        }
    }
    float aa = px / cell * 1.2;
    float dense = smoothstep(-aa, aa, F);
    float cord = (1.0 - smoothstep(0.022 - aa, 0.022 + aa, abs(F))) * (1.0 - clamp(aa * 6.0, 0.0, 0.7));
    alpha = mix(alpha, 0.95, dense);
    alpha = max(alpha, cord);
    return vec2(alpha, cord);
}

// A bow at Q (its own units, about 1 across): negative inside.
float un_bow(vec2 q) {
    vec2 a = vec2(abs(q.x), q.y);
    float loops = length((a - vec2(0.46, 0.06)) * vec2(1.0, 1.55)) - 0.4;
    float knot = length(q) - 0.17;
    float tail = max(abs(a.x - 0.1 - 0.32 * -q.y) - 0.08, max(-q.y - 0.75, q.y + 0.05));
    return min(min(loops, knot), tail);
}

// One side of a piece at P: its colour (out), and how much light it stops.
// TYPE its kind, BACK 1 when we see its back, H its random numbers, BASE its
// colour and OTHER a contrasting one, LIGHT how lit it is.
float un_piece(vec2 p, float type, float back, vec4 h, float px, vec3 base, vec3 other,
               float light, out vec3 col) {
    col = vec3(0.0);
    vec4 a, b;
    un_cut(type, back, h, a, b);
    float waist, leg;
    float d = un_shape(p, a, b, waist, leg);
    float ax = abs(p.x);
    // straps that reach beyond the cut: suspenders, a cage back, O-rings
    float strap = -1.0;
    if (type > 10.5 && type < 11.5) {
        strap = min(0.035 - abs(ax - 0.58), min(a.x - p.y, p.y + 1.04));
    } else if (type > 11.5 && type < 12.5 && back > 0.5) {
        vec2 q = vec2(ax, p.y);
        strap = 0.018 - min(fl_seg(q, vec2(0.95, a.x - 0.05), vec2(0.02, a.x - 0.52)),
                            fl_seg(q, vec2(0.95, a.x - 0.34), vec2(0.02, a.x - 0.04)));
    }
    float ring = type > 14.5 ? 0.014 - abs(length(vec2(ax - a.y - 0.12, p.y - a.x + 0.02)) - 0.045) : -1.0;
    d = max(d, max(strap, ring));
    if (d < -0.16) return 0.0;
    float lum = dot(base, vec3(0.3, 0.59, 0.11));
    vec3 cordc = lum < 0.3 ? base + vec3(0.13, 0.11, 0.12) : base * 0.72;
    float sheen = pow(0.5 + 0.5 * sin(p.x * 2.2 - p.y * 2.9 + 5.0 * (light - 1.0) + h.w * 6.0), 6.0);
    vec3 satin = (base + 0.32 * sheen * mix(vec3(1.0), base, 0.35)) * light;
    float pearl = (type > 1.5 && type < 2.5 && h.w < 0.5) ? 1.0 : 0.0;
    // the fabrics: where it is lace, sheer mesh or satin, and which edges are scalloped
    float lace = 0.0, mesh = 0.0, scallop = 0.0, lacing = 0.0, depth = 0.0;
    if (type < 0.5) {                                     // lace thong
        lace = back > 0.5 ? step(waist, 0.17) : 1.0;
        scallop = 1.0;
    } else if (type < 1.5) {                              // cheeky brief, laced up the back
        lace = step(min(waist, leg), 0.27);
        scallop = 1.0;
        lacing = back;
        depth = 0.3;
    } else if (type < 2.5) {                              // G-string
        mesh = step(0.75, h.w);
    } else if (type < 3.5) {                              // satin string bikini
    } else if (type < 5.5) {                              // boyshorts, high-waisted brief
        lace = 1.0;
        scallop = 1.0;
    } else if (type < 6.5) {                              // mesh tanga
        mesh = 1.0;
    } else if (type < 7.5) {                              // the deep lace V, laced up the front
        lace = step(waist, back > 0.5 ? 0.17 : 0.36);
        scallop = 1.0;
        lacing = 1.0 - back;
        depth = 0.36;
    } else if (type < 8.5 || (type > 11.5 && type < 12.5)) {   // strappy and cage-back thongs
        lace = back > 0.5 ? step(waist, 0.17) : 1.0;
        scallop = 1.0;
    } else if (type < 9.5) {                              // French knickers: satin, a lace hem
        lace = step(leg, 0.24);
        scallop = lace;
    } else if (type < 10.5) {                             // ruffled cheeky: rows of frills behind
        lace = back;
        scallop = 1.0;
    } else if (type < 11.5) {                             // lace, with suspenders
        lace = 1.0;
        scallop = 1.0;
    } else if (type < 13.5) {                             // dotted tulle
        mesh = 1.0;
    } else if (type < 14.5) {                             // satin with a lace V in front
        lace = back > 0.5 ? step(waist, 0.17) : step(ax, 0.62 - 0.85 * waist);
        scallop = back;
    }
    lace *= step(strap, 0.0) * step(ring, 0.0);
    if (scallop > 0.5) {
        float along = (waist < leg || b.w > 1.5) ? p.x * 17.0 : p.y * 14.0;
        float fabric = step(strap, 0.0) * step(ring, 0.0) * (b.w > 2.5 && b.w < 3.5 ? step(ax, a.y) : 1.0);
        if (waist >= leg && leg < 9.0) fabric *= smoothstep(0.16, 0.3, leg + ax);   // not on a thong's string
        d -= 0.045 * (1.0 - abs(sin(along))) * step(min(waist, leg), 0.2) * fabric;
    }
    float cover = smoothstep(-px, px, d);
    vec3 c = satin;
    float al = 1.0;
    if (lace > 0.5) {
        vec2 L = un_lace(p, px, h.z * 10.0);
        al = mix(L.x, 1.0, lum < 0.3 ? 0.3 : 0.0);        // black lace: a denser net
        c = mix(base, cordc, L.y) * light;
        // the scalloped border: a band of cord along the edge
        float bd = smoothstep(0.055, 0.03, d);
        c = mix(c, cordc * light, bd * 0.85);
        al = max(al, bd * 0.95);
    } else if (mesh > 0.5) {
        vec2 q = p * 26.0;
        float n = abs(fract(q.x + 0.5 * floor(q.y)) - 0.5) + abs(fract(q.y) - 0.5);
        float fine = clamp(px * 26.0 * 2.2 - 0.3, 0.0, 1.0);
        al = mix(0.56, 0.2, P_SHEER) + 0.25 * mix(smoothstep(0.4, 0.5, n), 0.3, fine);
        c = (base + 0.15 * sheen) * light;
        if (type > 12.5) {                                // flocked dots on the tulle
            vec2 dq = p * 6.5;
            dq.x += 0.5 * floor(dq.y);
            float dot = smoothstep(0.17 + px * 6.5, 0.17 - px * 6.5, length(fract(dq) - 0.5));
            c = mix(c, base * 0.85 * light, dot);
            al = mix(al, 1.0, dot);
        }
    } else {
        // elastic along the edges of satin, gathered on the bikini
        c *= 1.0 - 0.16 * smoothstep(0.04, 0.02, d);
        if (type > 2.5 && type < 3.5)
            c *= 1.0 - 0.18 * smoothstep(0.14, 0.0, min(waist, leg)) * (0.5 + 0.5 * sin((waist < leg ? p.x : p.y) * 70.0));
    }
    // rows of frills across the back, each scalloped and shaded where it folds
    if (type > 9.5 && type < 10.5 && back > 0.5) {
        float f = fract((p.y - b.x) / 0.17);
        float edge = 0.3 + 0.14 * (1.0 - abs(sin(p.x * 18.0)));
        float frill = smoothstep(edge - 0.04, edge + 0.04, f);
        c *= 0.7 + 0.4 * f;
        c = mix(cordc * light, c, smoothstep(0.0, 0.08, abs(f - edge)));
        al = mix(al * 0.6, al, frill);
    }
    if (type > 13.5 && type < 14.5 && back < 0.5) {      // the cord round the lace V
        float e = abs(ax - (0.62 - 0.85 * waist));
        float cd = smoothstep(0.028, 0.012, e) * step(0.0, 0.62 - 0.85 * waist);
        c = mix(c, cordc * light, cd);
        al = max(al, cd);
    }
    if (strap > 0.0) {
        float clip = type < 11.5 ? step(p.y, -0.94) : 0.0;
        vec3 gold = vec3(0.86, 0.72, 0.42) * (0.75 + 0.5 * sheen) * light;
        c = mix(satin * 0.95, gold, clip);
        al = 1.0;
    }
    if (ring > 0.0) {
        c = vec3(0.88, 0.76, 0.46) * (0.7 + 0.6 * sheen) * light;
        al = 1.0;
    }
    // a mesh piece is bound in the other colour
    if (mesh > 0.5) {
        float tr = smoothstep(0.05 + px, 0.05 - px, d);
        c = mix(c, other * light, tr);
        al = mix(al, 1.0, tr);
    }
    // the strings
    if (b.w > 0.5 && b.w < 3.5 && (b.w < 1.5 || b.w > 2.5)) {
        float st = step(a.y + 0.02, ax) * step(abs(p.y - (a.x - 0.12)), 0.13);
        c = mix(c, satin, st);
        al = mix(al, 1.0, st);
    }
    // laced up: ribbons criss-crossing a gap down the middle
    if (lacing > 0.5) {
        float gw = 0.085;
        float gap = (1.0 - smoothstep(gw - px, gw + px, ax)) * step(waist, depth) * step(-0.02, waist);
        float u1 = abs(fract((p.y + p.x * 1.15) * 8.0) - 0.5);
        float u2 = abs(fract((p.y - p.x * 1.15) * 8.0) - 0.5);
        float rib = smoothstep(0.19, 0.12, min(u1, u2));
        float ring = abs(length(vec2(ax - gw - 0.03, (fract(p.y * 8.0 + 0.5) - 0.5) / 8.0)) - 0.018);
        float eye = smoothstep(0.012, 0.006, ring) * step(waist, depth) * step(ax, gw + 0.06);
        c = mix(c, satin * 1.08, gap);
        al = mix(al, rib, gap);
        c = mix(c, cordc * light * 0.8, eye);
        al = max(al, eye);
    }
    // a G-string with pearls: no fabric, only the string and a strand of pearls
    if (pearl > 0.5) {
        float st = smoothstep(0.02 + px, 0.02 - px, abs(p.y - (a.x - 0.02))) * step(ax, 1.0);
        cover = st;
        al = 1.0;
        c = satin;
        float py = (fract(p.y / 0.07) - 0.5) * 0.07;
        float r = length(vec2(p.x, py));
        float on = smoothstep(0.031 + px, 0.031 - px, r) * step(b.x, p.y) * step(p.y, a.x);
        vec3 nrm = vec3(p.x, py, sqrt(max(0.031 * 0.031 - r * r, 0.0))) / 0.031;
        float spec = pow(max(dot(nrm, normalize(vec3(-0.4, 0.5, 0.8))), 0.0), 18.0);
        vec3 pc = vec3(0.95, 0.91, 0.87) * (0.55 + 0.45 * nrm.z) * light + 0.5 * spec;
        c = mix(c, pc, on);
        cover = max(cover, on);
    }
    // bows: at the front of the waist, or tying a bikini at the hips
    float bowc = 0.0;
    if (type > 2.5 && type < 3.5) {
        vec2 bq = (vec2(ax - a.y - 0.07, p.y - a.x + 0.03)) / 0.13;
        bowc = smoothstep(px / 0.13, -px / 0.13, un_bow(bq));
    } else if (back < 0.5 && pearl < 0.5 && fract(h.x * 9.7) < 0.6) {
        float top = a.x - (b.w > 1.5 ? 0.0 : b.z);
        vec2 bq = vec2(p.x, p.y - top + 0.05) / 0.1;
        bowc = smoothstep(px / 0.1, -px / 0.1, un_bow(bq));
    }
    vec3 bowcol = (fract(h.y * 5.3) < 0.5 ? other : base) * light;
    bowcol += 0.25 * pow(max(0.0, sin(p.x * 30.0 + p.y * 20.0)), 4.0) * light;
    c = mix(c, bowcol, bowc);
    al = max(al, bowc);
    cover = max(cover, bowc);
    // the inside of the fabric is a little duller
    col = c * (1.0 - 0.14 * back);
    return cover * al;
}

// Draw a piece centred at C (screen heights), HS half its width, turned ANG
// in the picture and FA, FB about its upright and its crosswise axis (FA
// past a quarter turn: we see its back), over ACC (premultiplied).
void un_draw(vec2 w, vec2 c, float hs, float ang, float fa, float fb, float type, vec4 h,
             vec3 base, vec3 other, float light, float rip, float alpha, float pxw,
             inout vec4 acc) {
    vec2 v = (w - c) / hs;
    if (dot(v, v) > 2.2) return;
    v = fl_rot(v, -ang);
    float fx = cos(fa);
    if (abs(fx) < 0.03) return;
    vec2 p = vec2(v.x / fx, v.y / cos(fb));
    // the fabric ripples as it falls; on the heap it lies crumpled
    float k = floor(2.0 + h.y * 3.0);
    float wv = TAU * (k * u_phase + h.x) + p.y * 3.0 + p.x * 1.3;
    p.x += 0.05 * rip * sin(wv);
    p.y += 0.035 * rip * sin(TAU * ((k + 1.0) * u_phase + h.z) + p.x * 2.1);
    p.y += 0.04 * (1.0 - rip) * sin(p.x * 2.7 + h.w * 6.0);
    light *= (1.0 + 0.15 * rip * cos(wv)) * (0.78 + 0.22 * abs(fx));
    vec3 pc;
    float a = un_piece(p, type, fx < 0.0 ? 1.0 : 0.0, h, pxw / hs / abs(fx), base, other, light, pc);
    a *= alpha;
    acc = acc * (1.0 - a) + vec4(pc * a, a);
}

// A piece's kind and colours, from its random numbers.
float un_kind(vec4 h, vec4 g, out vec3 base, out vec3 other) {
    float pk = fract(h.y * 7.31 + g.z * 3.17);
    base = pk < 0.46 ? u_c1 : (pk < 0.84 ? u_c2 : u_c3);
    float a = (g.x - 0.5) * 1.6 * P_VARIETY;
    vec3 k = vec3(0.57735);
    base = base * cos(a) + cross(k, base) * sin(a) + k * dot(k, base) * (1.0 - cos(a));
    base = clamp(base * (1.0 + (g.y - 0.5) * 0.3 * P_VARIETY), 0.0, 1.0);
    other = dot(base, vec3(0.3, 0.59, 0.11)) < 0.3 ? u_c2 : u_c1;
    return floor(fract(h.z * 13.7 + h.x * 5.1) * 16.0);
}

// One layer of falling pieces, premultiplied. LAND 1: they land on the heap
// (and cast shadows, into SHADOW); 0: they fall on behind it.
vec4 un_layer(vec2 w, float pxw, float hs, float land, float lid, float asp, inout float shadow) {
    float sl = 0.4 * P_WIND;
    vec2 ex = vec2(cos(sl), sin(sl));
    vec2 ey = vec2(-ex.y, ex.x);
    float X = dot(w, ex);
    float Y = dot(w, ey);
    float colw = 2.4 * hs;
    float cb = floor(X / colw - 0.5);
    float Y0 = 1.0 + asp * abs(ex.y) + 1.6 * hs;
    vec4 acc = vec4(0.0);
    for (int cj = 0; cj < 2; cj++) {
        float ci = cb + float(cj);
        float Xc = (ci + 0.5) * colw;
        // where this column meets the heap
        float Yl = (0.2 - Xc * ex.y) / ex.x;
        for (int it = 0; it < 2; it++)
            Yl = (un_heap(Xc * ex.x - Yl * ex.y) - Xc * ex.y) / ex.x;
        Yl += land > 0.5 ? 0.12 * hs : -1.2 * hs;
        for (int j = 0; j < UN_SLOTS; j++) {
            float fj = float(j);
            vec2 id = vec2(ci, fj + lid * 17.0);
            vec4 h = vec4(fl_hash2(id + 0.31), fl_hash2(id + 12.7));
            vec4 g = vec4(fl_hash2(id + 25.3), fl_hash2(id + 40.9));
            if (g.w > 0.3 + 0.7 * P_CROWD) continue;
            float t = fract(u_phase + (fj + 0.7 * h.x) / float(UN_SLOTS));
            float tf = land > 0.5 ? 0.72 : 0.95;
            float s = min(t / tf, 1.0);
            float e = 0.16;
            float wl = land * smoothstep(1.0 - e, 1.0, s);
            float fs = land > 0.5 ? (s - pow(max(s - 1.0 + e, 0.0), 2.0) / (2.0 * e)) / (1.0 - 0.5 * e) : s;
            float Yc = mix(Y0, Yl, fs);
            float phl = u_phase + tf - t;                 // when it lands (or landed)
            float k = 3.0 + floor(h.y * 3.0);             // swings per loop
            float sw = TAU * (k * u_phase + h.z);
            float swl = TAU * (k * phl + h.z);
            float sx = 0.55 * hs * P_SWAY * mix(sin(sw), sin(swl), wl);
            Yc += 0.14 * hs * P_SWAY * cos(2.0 * sw) * (1.0 - wl);
            vec2 c = (Xc + sx) * ex + Yc * ey;
            float fade = 1.0 - smoothstep(land > 0.5 ? 0.86 : 0.9, 1.0, t);
            if (land > 0.5) {
                vec2 sv = (w - c - vec2(0.016, -0.026)) / hs;
                shadow = max(shadow, fade * smoothstep(1.0, 0.2, length(sv * vec2(1.05, 1.5))));
            }
            if (abs(X - Xc - sx) > 1.5 * hs || abs(Y - Yc) > 1.5 * hs) continue;
            // tilting into each swing; turning about its upright; some turn right over
            float base_ang = 0.3 * (h.w - 0.5);
            float ang = base_ang - 0.42 * P_SWAY * mix(cos(sw), cos(swl), wl);
            float k2 = floor(1.0 + g.y * 3.0);
            float turns = g.z < 0.5 * P_TUMBLE ? (g.x < 0.5 ? 1.0 : -1.0) * (h.y < 0.6 ? 1.0 : 2.0) : 0.0;
            float fa = 0.55 * P_FLUTTER * sin(TAU * (k2 * u_phase + g.y)) + TAU * u_phase * turns;
            float fal = 0.55 * P_FLUTTER * sin(TAU * (k2 * phl + g.y)) + TAU * phl * turns;
            fa = mix(fa, PI * floor(fal / PI + 0.5), wl);
            float fb = 0.35 * P_FLUTTER * sin(TAU * (k2 * u_phase + g.x + 0.25)) * (1.0 - wl);
            vec3 base, other;
            float type = un_kind(h, g, base, other);
            float light = 1.0 - 0.3 * smoothstep(0.8, 1.0, t);
            un_draw(w, c, hs, ang, fa, fb, type, h, base, other, light, P_FLUTTER * (1.0 - wl),
                    fade, pxw, acc);
        }
    }
    return acc;
}

// The heap: a still jumble of the same pieces, premultiplied.
vec4 un_heaplayer(vec2 w, float pxw, float hs) {
    vec4 acc = vec4(0.0);
    if (w.y > un_heap(w.x) + 1.7 * hs) return acc;
    float cs = 1.7 * hs;
    for (int L = 0; L < 3; L++) {
        float fl = float(L);
        vec2 off = vec2(fl * 0.37, fl * 0.61);
        vec2 gq = w / cs + off;
        vec2 cb = floor(gq - 0.5);
        for (int j = 0; j < 4; j++) {
            vec2 cell = cb + vec2(mod(float(j), 2.0), floor(float(j) / 2.0));
            vec2 id = cell + fl * 31.7;
            vec4 h = vec4(fl_hash2(id + 3.1), fl_hash2(id + 9.4));
            vec4 g = vec4(fl_hash2(id + 21.6), fl_hash2(id + 33.8));
            vec2 c = (cell + 0.5 + (h.xy - 0.5) * 0.4 - off) * cs;
            float depth = un_heap(c.x) - c.y;
            if (depth < 0.3 * hs) continue;
            vec3 base, other;
            float type = un_kind(h, g, base, other);
            float fa = (g.x < 0.5 ? 0.0 : PI) + (g.y - 0.5) * 0.9;
            float light = 1.0 - 0.55 * smoothstep(0.4 * hs, 3.5 * hs, depth);
            un_draw(w, c, hs, (h.z - 0.5) * 2.8, fa, (g.z - 0.5) * 0.8, type, h, base, other,
                    light, 0.0, 1.0, pxw, acc);
        }
    }
    return acc;
}

vec4 fl_main(vec2 uv) {
    float asp = u_res.x / max(u_res.y, 1.0);
    vec2 w = vec2(uv.x * asp, 1.0 - uv.y);        // screen heights, y up
    float pxw = 1.0 / max(u_res.y, 1.0);
    float hs = 0.088 / max(u_scale, 0.2);          // half a piece's width
    // the backdrop: draped satin, its sheen drifting slowly
    float n = fl_noise(w * 1.4 + 3.0 * u_seed, vec2(1000.0), TAU * u_phase);
    float folds = sin(w.x * 2.1 + w.y * 3.3 + 2.4 * n);
    vec3 col = u_c0 * (0.97 + 0.05 * folds) + 0.06 * pow(max(folds, 0.0), 10.0);
    col *= fl_vignette(uv, 0.3);
    float shadow = 0.0;
    // the far layer, smaller and hazy, falling behind the heap
    vec4 far = un_layer(w, pxw * 1.6, hs * 0.72, 0.0, 1.0, asp, shadow);
    far.rgb = far.rgb * 0.86 + col * 0.14 * far.a;
    col = col * (1.0 - far.a * 0.92) + far.rgb * 0.92;
    // the heap: dark between its pieces, with a soft shadow just above it
    float top = un_heap(w.x);
    vec3 deep = (u_c1 * 0.7 + u_c3 * 0.3) * 0.8 + u_c0 * 0.08;
    col = mix(col, deep, 0.85 * smoothstep(0.1 * hs, 1.8 * hs, top - w.y));
    col *= 1.0 - 0.1 * smoothstep(0.8 * hs, 0.0, w.y - top);
    vec4 heap = un_heaplayer(w, pxw, hs);
    col = col * (1.0 - heap.a) + heap.rgb;
    // the near layer, landing on the heap, its shadows on everything behind
    vec4 near = un_layer(w, pxw, hs, 1.0, 0.0, asp, shadow);
    col *= 1.0 - 0.16 * shadow * u_intensity;
    col = col * (1.0 - near.a) + near.rgb;
    return vec4(col, 1.0);
}

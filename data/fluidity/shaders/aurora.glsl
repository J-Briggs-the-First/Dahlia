// The northern lights (aurora borealis) over a Nordic landscape at night.
//
// Electrons from the solar wind are funnelled down the Earth's magnetic field
// lines, which near the poles are almost vertical, and strike the upper air.
// Oxygen at 100–250 km glows green (557.7 nm), oxygen above about 250 km glows
// red (630 nm), and in strong displays nitrogen lights a pink-violet fringe
// along the bottom edge. So an aurora is a tall, thin curtain: a sharp lower
// edge where the electrons stop, fading upwards; striped with rays along the
// field lines (fanning out from the magnetic zenith overhead); green below and
// red above.
//
// The curtains fold and ripple as the currents in them shear. Where a fold
// turns a curtain edge-on to us we look through more of it, so it is brighter:
// the brightness here is the curtain's density along the line of sight, the
// derivative of the fold map. Waves and brightness surges run along the
// curtains, and the whole display pulses. The rays slide, the folds turn by
// whole turns and the surges move by whole tiles per loop, so it loops exactly.
//
// The land does not move: mountains (ridged noise), a far shore with a few
// lights, a lake that mirrors the sky (more at a glancing angle, as water
// does: Fresnel), and spruces, one of which now and then sways in a gust.
// Snow is lit by the aurora above it. Stars twinkle (scintillation), more
// near the horizon, where their light crosses more air.
//
// Physics: P_ACTIVITY, P_FOLDS, P_HEIGHT, P_STARS, P_TWINKLE, P_MOUNTAINS,
//          P_FOREST, P_LAKE
// Colours: u_c0 night sky, u_c1 land, u_c2 aurora (green oxygen),
//          u_c3 aurora high up (red oxygen)

// Where the far shore meets the sky (or the lake), from the top.
float au_shore() {
    return 0.76 - 0.07 * P_LAKE;
}

// ---- the sky

vec3 au_stars(vec2 uv, float x, float ys) {
    vec3 s = vec3(0.0);
    float px = 1.0 / max(u_res.y, 1.0);
    // more air near the horizon: more twinkling, and dimmer, redder stars
    float air = smoothstep(0.05, ys, uv.y);
    for (int l = 0; l < 2; l++) {
        float fl = float(l);
        float cells = 26.0 + fl * 22.0;                    // per screen height
        vec2 g = vec2(x, uv.y) * cells;
        vec2 c = floor(g);
        vec2 h = fl_hash2(c + vec2(fl * 41.0, 3.0));
        float here = step(fl_hash(c + vec2(9.1, fl * 5.0)), (0.22 + 0.2 * fl) * P_STARS);
        // a few bright stars, many faint ones (magnitudes)
        float b = fl < 0.5 ? mix(0.25, 1.6, pow(h.x, 5.0)) : mix(0.08, 0.35, h.x);
        vec2 at = c + 0.2 + 0.6 * h;
        float d = length(g - at) / cells / px;             // in pixels
        float r = 0.6 + 0.9 * b;
        float shine = exp(-d * d / (r * r)) + 0.12 * b * exp(-d / (r * 3.0));
        // scintillation: two random rhythms, whole numbers of beats per loop
        float k1 = floor(18.0 + h.y * 40.0);
        float k2 = floor(31.0 + h.x * 50.0);
        float tw = 0.55 * sin(TAU * (u_phase * k1 + h.y)) + 0.45 * sin(TAU * (u_phase * k2 + h.x * 3.0));
        b *= max(0.0, 1.0 + P_TWINKLE * (0.35 + 0.65 * air) * 0.85 * tw);
        b *= 1.0 - 0.6 * air * air;
        vec3 hue = mix(vec3(0.72, 0.82, 1.0), vec3(1.0, 0.84, 0.64), fl_hash(c + 5.5));
        hue = mix(hue, vec3(1.0, 0.7, 0.5), air * 0.4);
        s += hue * b * shine * here;
    }
    return s;
}

// How bright curtain I is along its length at S: surges of brightness that
// run along it, and gaps where it breaks up.
float au_surge(float s, float i, float ang) {
    float k = 1.0 + floor(P_ACTIVITY * 1.5);
    float n = fl_noise(vec2(s * 0.75 - u_phase * 4.0 * k, i * 2.3 + 1.0), vec2(4.0, 1000.0), ang * k);
    float on = smoothstep(-0.2 + 0.12 * P_ACTIVITY, 0.25, n + 0.12 * fl_noise(vec2(s * 2.3, i + 0.5), vec2(1000.0), -ang));
    // the whole curtain pulses slowly
    float pulse = 0.82 + 0.18 * sin(TAU * (u_phase * (2.0 + i) + i * 0.37));
    // a gap dims a curtain, it doesn't put the display out
    return mix(0.3, 1.0, on) * pulse;
}

// The fold map: how far the curtain at screen X has been pushed sideways.
float au_fold(float x, float i, float ang) {
    float k = 1.0 + floor(P_ACTIVITY);
    float a = fl_noise(vec2(x * 1.6 + i * 5.3, i * 3.1), vec2(1000.0), ang * k);
    float b = fl_noise(vec2(x * 3.7 - u_phase * 8.0, i * 7.7 + 2.0), vec2(8.0, 1000.0), -ang * (k + 1.0));
    return 0.15 * P_FOLDS * (a + 0.5 * b);
}

vec3 au_aurora(vec2 uv, float x, float ys, float ang) {
    vec3 fringe_col = mix(u_c3, vec3(0.62, 0.3, 1.0), 0.5);
    vec3 e_sum = vec3(0.0);
    float act = P_ACTIVITY;
    for (int ci = 0; ci < 3; ci++) {
        float i = float(ci);
        // far curtains sit low over the horizon, near ones high in the sky
        float base = ys - 0.07 - 0.12 * i - 0.04 * i * i;
        float tall = (0.16 + 0.13 * i) * P_HEIGHT;
        float vis = smoothstep(i * 0.55 - 0.45, i * 0.55 + 0.15, act);
        if (vis <= 0.0) continue;
        // where on the curtain this column looks, and how folded it is there
        float e = 0.01;
        float f1 = au_fold(x - e, i, ang);
        float f2 = au_fold(x + e, i, ang);
        float s = x + 0.5 * (f1 + f2);
        float dens = clamp(1.0 + (f2 - f1) / (2.0 * e), 0.12, 3.0);
        // the lower edge: a long arc, tilted, with slow waves along it
        float tilt = (fl_hash(vec2(i, 2.0)) - 0.5) * 0.22;
        // where the curtain swings towards us it stands higher, and taller
        float near = fl_noise(vec2(s * 1.1 - u_phase * 4.0, i * 9.1), vec2(4.0, 1000.0), ang)
                   + 0.6 * fl_noise(vec2(s * 3.2, i * 3.7 + 5.0), vec2(1000.0), -ang * 2.0)
                   + 0.9 * fl_noise(vec2(s * 0.45, i * 1.3 + 2.0), vec2(1000.0), ang);
        float low = base + tilt * s + 0.03 * s * s - 0.11 * (0.6 + 0.4 * P_FOLDS) * near;
        tall *= 1.0 + 0.8 * near;
        float h = low - uv.y;                              // height above the lower edge
        // rays along the field lines, fanning out from the zenith above
        float sr = s - x * 0.45 * max(h, 0.0);
        float kr = 1.0 + floor(act);
        float r1 = fl_noise(vec2(sr * 24.0 - u_phase * 48.0 * kr, i * 4.7), vec2(48.0, 1000.0), ang * 2.0);
        float r2 = fl_noise(vec2(sr * 7.0 + u_phase * 16.0, i * 6.1 + 3.0), vec2(16.0, 1000.0), -ang);
        float ray = smoothstep(0.0, 1.0, 0.45 + 1.1 * r1 + 0.8 * r2);
        float H = tall * (0.5 + 0.9 * ray);
        float bottom = smoothstep(-0.004, 0.01, h);        // the electrons stop: a sharp edge
        float hp = max(h, 0.0);
        float green = bottom * exp(-hp / (0.36 * H));
        // red oxygen only well above the green, at the tops of the rays
        float red = smoothstep(0.45 * H, 1.05 * H, h) * exp(-max(h - 1.05 * H, 0.0) / (0.9 * H));
        float fr = exp(-pow((h - 0.006) / 0.009, 2.0)) * smoothstep(0.5, 1.6, act);
        float under = 0.06 * exp(min(h, 0.0) / 0.025);     // scattered glow below
        float surge = au_surge(s, i, ang);
        vec3 em = u_c2 * (green * (0.8 + 0.8 * ray) + under)
                + u_c3 * red * (0.25 + 0.2 * act) * (0.6 + 0.6 * ray)
                + fringe_col * fr * 0.9;
        e_sum += em * surge * dens * vis * (0.75 + 0.25 * i);
    }
    // a faint diffuse glow over the sky where the display is strong
    float diffuse = smoothstep(-0.2, 0.5, fl_noise(vec2(x * 0.6, uv.y * 1.2), vec2(1000.0), ang));
    e_sum += u_c2 * 0.06 * act * diffuse * smoothstep(0.0, ys, uv.y);
    e_sum *= u_intensity * (0.45 + 0.4 * act);
    return 1.0 - exp(-e_sum * 1.1);                     // bright, but still coloured
}

// The aurora's light falling on the land below, at column X (no rays or
// edges: light from the whole display, softly).
vec3 au_glow(float x, float ang) {
    float g = 0.0;
    for (int ci = 0; ci < 3; ci++) {
        float i = float(ci);
        g += au_surge(x, i, ang) * smoothstep(i * 0.55 - 0.45, i * 0.55 + 0.15, P_ACTIVITY);
    }
    return u_c2 * g * 0.06 * u_intensity * (0.45 + 0.4 * P_ACTIVITY)
         + (u_c0 + vec3(0.025, 0.03, 0.04)) * 0.85;
}

// ---- the land

#define SNOW vec3(0.78, 0.84, 0.95)

// sharp peaks and ridges: ridged noise
float au_ridge(float x, float o) {
    float h = 0.0;
    float a = 0.5;
    float f = 1.3;
    for (int i = 0; i < 4; i++) {
        float n = 1.0 - abs(fl_noise(vec2(x * f, o + float(i) * 3.1), vec2(1000.0), 0.0) * 2.0);
        h += a * n * n;
        f *= 2.3;
        a *= 0.38;
    }
    return h;
}

// a spruce of height H at P (x across, y up from its foot); its coverage, and
// (out) how much snow lies on its branches
float au_spruce(vec2 p, float h, float seed, out float snow) {
    float px = 1.0 / max(u_res.y, 1.0);
    float t = p.y / h;
    float tiers = 6.0 + floor(seed * 5.0);
    float tier = fract((1.0 - t) * tiers);
    float rag = fl_hash(vec2(floor((1.0 - t) * tiers), seed * 17.0 + sign(p.x)));
    float w = h * 0.16 * pow(1.0 - t, 0.9) * (0.45 + 0.55 * tier) * (0.75 + 0.45 * rag) + h * 0.008;
    float inside = smoothstep(w + px, w - px, abs(p.x)) * step(0.0, t) * step(t, 1.0);
    float trunk = smoothstep(h * 0.03 + px, h * 0.03, abs(p.x)) * step(-0.04, t) * step(t, 0.05);
    snow = smoothstep(0.3, 0.0, tier) * step(0.0, t);
    return max(inside, trunk);
}

// The near shore, from the top: the lake reaches it, and a wooded bank
// rises from the bottom on one side.
float au_ground(float x) {
    float ys = au_shore();
    float aspect = u_res.x / max(u_res.y, 1.0);
    float side = fl_hash(vec2(3.0, 3.0)) > 0.5 ? 1.0 : -1.0;
    float g = ys + (1.02 - ys) * P_LAKE + 0.012 * fl_noise(vec2(x * 2.0, 8.0), vec2(1000.0), 0.0);
    float bank = 1.0 - smoothstep(-aspect * 0.5, -aspect * 0.5 + 0.6, x * side);
    float hb = bank * (0.1 + 0.08 * fl_noise(vec2(x * 3.0, 2.0), vec2(1000.0), 0.0) + 0.05 * P_FOREST);
    return max(ys, min(g, 1.0 - hb));
}

// A row of spruces; returns coverage (and the snow on them). Row 1 is the
// far shore's tree line, standing on FOOT. Rows 2 to 4 stand across the near
// land, each tree at its own depth and sized by it, where there is land (not
// lake) under it. One in a few sways in a gust now and then, once a loop at
// its own moment; the rest stand still.
float au_trees(float x, float y, float foot, float size, float density, float row, out float snow) {
    float ys = au_shore();
    float cover = 0.0;
    snow = 0.0;
    float near = step(1.5, row);
    float depth = clamp((row - 1.6) * 0.33, 0.0, 1.0);   // rows 2, 3, 4: far to near
    float big = mix(0.03, 0.3, depth * depth);
    float cell = mix(size * 0.42, big * 0.36, near);
    float c0 = floor(x / cell);
    for (int d = -1; d <= 1; d++) {
        float c = c0 + float(d);
        vec2 h = fl_hash2(vec2(c, row));
        float tx = (c + 0.2 + 0.6 * h.x) * cell;
        float f = foot;
        float sz = size;
        if (near > 0.5) {
            float dd = clamp(depth + (fl_hash(vec2(c, row + 9.0)) - 0.5) * 0.25, 0.02, 1.0);
            f = ys + (1.0 - ys) * dd + 0.004;
            sz = mix(0.03, 0.3, dd * dd);
            // only on land: on the bank, or where there is no lake
            if (f < au_ground(tx) + 0.002) continue;
        }
        if (fl_hash(vec2(c, row + 7.0)) > density) continue;
        float th = sz * (0.55 + 0.45 * h.y);
        vec2 p = vec2(x - tx, f - y);
        float gusty = step(0.7, fl_hash(vec2(c, row + 3.0)));
        float env = pow(max(0.0, sin(TAU * (u_phase + h.x * 5.0))), 10.0);
        float k = floor(5.0 + h.y * 4.0);
        float lean = gusty * env * sin(TAU * u_phase * k) * 0.09;
        float t = clamp(p.y / th, 0.0, 1.0);
        p.x -= lean * th * t * t;
        float sn;
        float a = au_spruce(p, th, h.y, sn);
        if (a > cover) {
            snow = sn;
        }
        cover = max(cover, a);
    }
    return cover;
}

// town lights along the far shore; STRETCH > 1 draws their reflections,
// long streaks broken by the ripples
vec3 au_lights(float x, float y, float ly, float stretch) {
    float px = 1.0 / max(u_res.y, 1.0);
    vec3 col = vec3(0.0);
    float cells = 80.0;
    float c0 = floor(x * cells);
    for (int d = -1; d <= 1; d++) {
        float c = c0 + float(d);
        // the lights come in villages
        float village = fl_noise(vec2(c / cells * 3.0, 4.2), vec2(1000.0), 0.0);
        vec2 h = fl_hash2(vec2(c, 11.0));
        if (village < 0.12 + 0.25 * h.x || h.y > 0.6) continue;
        float lx = (c + 0.5 + (h.x - 0.5) * 0.8) / cells;
        float up = fl_hash(vec2(c, 13.0));
        float dx = (x - lx) / px;
        float dir = stretch > 1.5 ? 1.0 : -1.0;              // a reflection hangs downwards
        float dy = (y - ly - dir * up * up * 0.012) / px / stretch;
        float b = 0.8 + 0.6 * h.y;
        col += mix(vec3(1.0, 0.72, 0.38), vec3(1.0, 0.9, 0.7), h.x) * b * exp(-(dx * dx + dy * dy) / 1.6);
    }
    return col;
}

// everything above the far shore: sky, stars, aurora, mountains, the shore
vec3 au_above(vec2 uv, float x, float ys, float ang) {
    float M = P_MOUNTAINS;
    float far_top = ys - 0.006 - M * (0.02 + 0.15 * au_ridge(x + 3.0, 1.0));
    float near_top = ys - 0.006 - M * (0.01 + 0.13 * au_ridge(x * 1.3 - 1.7, 7.0))
                   * smoothstep(-0.1, 0.25, fl_noise(vec2(x * 0.9, 5.5), vec2(1000.0), 0.0));
    float shore_top = ys - 0.006;
    float t_sky = clamp(uv.y / ys, 0.0, 1.0);
    vec3 horizon_sky = u_c0 * 2.4 + vec3(0.012, 0.016, 0.022);
    if (uv.y < min(min(far_top, near_top), shore_top)) {
        // the night sky
        vec3 col = mix(u_c0 * 0.7, u_c0 * 2.4 + vec3(0.012, 0.016, 0.022), t_sky * t_sky);
        // airglow: a faint green band some ten degrees above the horizon
        col += u_c2 * 0.025 * exp(-pow((ys - uv.y - 0.1) / 0.06, 2.0));
        col += au_stars(uv, x, ys);
        col += au_aurora(uv, x, ys, ang);
        return col;
    }
    vec3 light = au_glow(x, ang);
    vec3 col;
    if (uv.y < near_top && uv.y < shore_top) {
        // the far range: snowy, and hazy with distance
        float d = uv.y - far_top;
        float gully = fl_noise(vec2(x * 30.0 + d * 40.0, d * 60.0), vec2(1000.0), 0.0);
        float snow = smoothstep(0.0, 0.01, 0.03 * M + 0.012 - d + gully * 0.025);
        col = mix(u_c1 * light * 2.0, SNOW * light * 2.2, snow);
        col = mix(col, horizon_sky, 0.5);
    } else if (uv.y < shore_top) {
        // the near range: rock and snow, the slopes shaded by their steepness
        float top2 = ys - 0.006 - M * (0.01 + 0.13 * au_ridge((x + 0.02) * 1.3 - 1.7, 7.0))
                   * smoothstep(-0.1, 0.25, fl_noise(vec2((x + 0.02) * 0.9, 5.5), vec2(1000.0), 0.0));
        float slope = clamp((top2 - near_top) / 0.02, -1.5, 1.5);
        float d = uv.y - near_top;
        // gullies run down the fall line: along the slope, not straight down
        vec2 gq = vec2(x - slope * d * 0.6, d) * vec2(26.0, 20.0);
        float gully = fl_noise(gq, vec2(1000.0), 0.0) + 0.5 * fl_noise(gq * 2.7 + 1.0, vec2(1000.0), 0.0);
        float snow = smoothstep(0.0, 0.012, 0.035 * M + 0.008 - d + gully * 0.03 - abs(slope) * 0.004);
        float shade = mix(1.0, clamp(0.8 + 0.45 * slope, 0.35, 1.25), exp(-d / 0.04));
        col = mix(u_c1 * light * 1.4, SNOW * light * 2.4 * shade, snow);
        col = mix(col, horizon_sky, 0.15);
    } else {
        // the far shore: a dark strip with a line of small trees
        col = u_c1 * light * 1.2;
    }
    return col;
}

// ---- the scene

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    float aspect = u_res.x / max(u_res.y, 1.0);
    float x = (uv.x - 0.5) * aspect;
    float ys = au_shore();
    float ground = au_ground(x);
    float density = 0.35 + 0.4 * P_FOREST;
    float sn;
    vec3 col;
    if (uv.y < ys) {
        col = au_above(uv, x, ys, ang);
        // the tree line and the lights of the far shore
        float tl = au_trees(x, uv.y, ys - 0.004, 0.018, density, 1.0, sn);
        col = mix(col, u_c1 * au_glow(x, ang) * 1.2, tl);
        col += au_lights(x, uv.y, ys - 0.006, 1.0);
    } else if (uv.y < ground) {
        // the lake: a mirror, roughened by ripples that grow nearer to us
        float dz = uv.y - ys;
        float z = 0.04 / (dz + 0.004);
        vec2 wp = vec2(x * z, z);
        float rip = fl_noise(wp * vec2(4.0, 9.0), vec2(1000.0), ang * 2.0)
                  + 0.5 * fl_noise(wp * vec2(9.0, 21.0) + 3.0, vec2(1000.0), -ang * 3.0);
        float mx = x + rip * 0.0025 * (0.3 + dz * 6.0);
        float my = min(ys - dz + rip * 0.009 * dz, ys - 0.0005);
        col = au_above(vec2(mx / aspect + 0.5, my), mx, ys, ang);
        float tl = au_trees(mx, my, ys - 0.004, 0.018, density, 1.0, sn);
        col = mix(col, u_c1 * au_glow(mx, ang) * 1.2, tl);
        // water reflects more at a glancing angle (Fresnel)
        float fres = mix(0.8, 0.3, smoothstep(0.0, 0.3, dz));
        col = col * fres + u_c0 * 0.25;
        col += au_lights(mx, uv.y, ys + 0.006, 9.0) * 0.55 * fres;
    } else {
        // snow on the near shore, lit by the aurora
        // (drifts seen in perspective: stretched across, finer far off)
        vec3 light = au_glow(x, ang);
        float dz = uv.y - ys + 0.01;
        vec2 gp = vec2(x / dz, 1.0 / dz) * 0.08;
        float n = fl_noise(gp * vec2(1.0, 2.5), vec2(1000.0), 0.0)
                + 0.5 * fl_noise(gp * vec2(2.3, 6.0) + 4.0, vec2(1000.0), 0.0);
        col = SNOW * light * (1.7 + 0.8 * n) * (1.0 - 0.35 * smoothstep(ground, 1.0, uv.y));
    }
    // spruces along the near shore: big on the bank, small far off
    if (uv.y > ys - 0.3) {
        vec3 tree = vec3(0.0);
        float cover = 0.0;
        for (int r = 2; r <= 4; r++) {
            float c = au_trees(x, uv.y, 0.0, 0.0, P_FOREST * 0.5, float(r), sn);
            vec3 t = mix(u_c1 * 0.25, SNOW * au_glow(x, ang) * 1.5, sn * 0.4);
            tree = mix(tree, t, c);                        // nearer rows in front
            cover = max(cover, c);
        }
        col = mix(col, tree / max(cover, 1e-3), cover);
    }
    col = min(col, vec3(1.0));
    return vec4(col * fl_vignette(uv, 0.35), 1.0);
}

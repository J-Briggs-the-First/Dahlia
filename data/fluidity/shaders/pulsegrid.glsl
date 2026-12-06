// Pulse grid: a lattice of bars that turn and stretch in a wave spreading
// out from the middle. Each bar's clock runs a little behind its inner
// neighbour (a phase delay proportional to distance), and every move is
// eased, so the bars pause on each beat: the clockwork feel of the best
// geometric loops. Each bar turns half a turn per loop: seamless.
//
// Physics: P_DELAY, P_STRETCH, P_EASE, P_CELLS
// Colours: u_c0 background, u_c1 → u_c2 bars by distance, u_c3 highlights

vec4 fl_main(vec2 uv) {
    vec2 p = fl_space(uv);
    float cells = 3.0 * P_CELLS;
    vec2 g = p * cells;
    vec2 cell = floor(g) + 0.5;
    vec2 f = g - cell;
    float dist = length(cell) / cells;
    float beat = u_phase * 2.0 - dist * P_DELAY;            // two beats per loop
    float e = fl_ease(fract(beat), P_EASE);
    // whole quarter turns, eased: after two beats the bar has turned half a
    // turn and looks exactly as it started
    vec2 q = fl_rot(f, -(floor(beat) + e) * PI * 0.5);
    float stretch = 1.0 + P_STRETCH * 0.7 * sin(e * PI);
    vec2 half_ = vec2(0.34 * stretch, 0.09 / stretch);
    vec2 d = abs(q) - half_;
    float box = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - 0.03;
    float px = cells * u_scale / u_res.y;
    float shape = smoothstep(px * 1.5, 0.0, box);
    vec3 bar = mix(u_c1, u_c2, smoothstep(0.0, 1.2, dist));
    bar = mix(bar, u_c3, 0.6 * (1.0 - abs(e * 2.0 - 1.0)));   // they flash mid-move
    return vec4(mix(u_c0, bar, shape * u_intensity), 1.0);
}

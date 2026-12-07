// Data flow: streams of particles circling in closed loops around a pair of
// vortices that turn opposite ways (blue round one, gold round the other),
// meeting and mixing where the loops come together.
//
// A vortex's stream function is ±Γ log r, so around a pair the streamlines
// are closed loops: the particles cycle round and round. They go fastest near
// a core (speed falls off as 1/r, as in a real vortex), so the inner loops
// lap the outer ones. The pair itself slowly turns around its centre. Every
// lane makes a whole number of laps per loop: seamless.
//
// Physics: P_FLOW, P_TURBULENCE, P_DENSITY, P_SPIN
// Colours: u_c0 background, u_c1 the mixing between them, u_c2 one vortex's
// particles, u_c3 the other's

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv) / u_scale * 3.0;
    float turn = ang * floor(P_SPIN + 0.5);
    vec2 a = fl_rot(vec2(-0.75, 0.0), turn);              // the two vortices
    vec2 b = -a;
    // a little turbulence wobbles the lanes
    p += fl_curl(p * 0.8, vec2(1000.0), ang) * 0.05 * P_TURBULENCE;
    float ra = length(p - a);
    float rb = length(p - b);
    float psi = log(max(ra, 1e-3)) - log(max(rb, 1e-3));   // the pair's stream function
    float lanes = 7.0 * P_DENSITY;
    float lane = floor(psi * lanes);
    float across = abs(fract(psi * lanes) - 0.5);
    bool nearA = ra < rb;
    vec2 c = nearA ? a : b;
    float r = nearA ? ra : rb;
    float theta = atan(p.y - c.y, p.x - c.x) - turn;       // round its own vortex
    if (!nearA) theta = -theta;                            // the other turns the other way
    float h = fl_hash(vec2(lane, nearA ? 1.0 : 2.0));
    // laps per loop: more near the core (speed ∝ 1/r), whole numbers
    float laps = floor((1.0 + 2.5 / (0.4 + r)) * P_FLOW + 0.5);
    float dots = floor(5.0 + h * 9.0);
    float pos = fract(theta / TAU * dots - u_phase * laps + h * 7.0);
    float particle = smoothstep(0.16, 0.0, across) * smoothstep(0.0, 0.04, pos) * smoothstep(0.42, 0.06, pos);
    float glow = smoothstep(0.5, 0.0, across) * 0.12;
    vec3 tint = nearA ? u_c2 : u_c3;
    vec3 col = u_c0;
    // where the two families of loops meet, they mix
    float mixing = smoothstep(0.35, 0.0, abs(ra - rb) / (ra + rb));
    col += u_c1 * mixing * 0.25;
    col += mix(tint, u_c1, mixing * 0.5) * (particle * 1.4 + glow) * u_intensity;
    col += tint * 0.5 * smoothstep(0.18, 0.0, r);            // the cores glow
    return vec4(col * fl_vignette(uv, 0.7), 1.0);
}

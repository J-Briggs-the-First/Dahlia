// Flow field: the flow itself, drawn as streaks of light travelling along
// its streamlines, like an animated wind map.
//
// The velocity is the curl of a stream function made of a few travelling
// waves, ψ = Σ a·sin(k·x + φ − mωt), so it is divergence-free (an
// incompressible flow) and its velocity is known exactly at every point.
// For each point on screen the streamline is traced back a few steps
// (line integral convolution): sparse specks of light along it are smeared
// into streaks that run downstream. Every wave turns whole cycles per loop
// and the streaks move whole steps along their lines: seamless.
//
// Physics: P_TURBULENCE, P_DENSITY, P_LENGTH, P_SPEED
// Colours: u_c0 background, u_c1 slow flow, u_c2 → u_c3 faster flow

vec2 flow_velocity(vec2 p, float ang) {
    vec2 v = vec2(0.0);
    for (int i = 0; i < 5; i++) {
        float fi = float(i);
        vec2 h = fl_hash2(vec2(fi, 4.0));
        float th = h.x * TAU;
        vec2 k = vec2(cos(th), sin(th)) * (0.8 + fi * 0.45 * (0.5 + P_TURBULENCE));
        float a = 1.0 / (1.0 + fi * 0.8);
        float m = 1.0 + floor(h.y * 2.0);                   // whole cycles per loop
        float c = cos(dot(k, p) + h.y * TAU - ang * m);
        v += a * c * vec2(k.y, -k.x);                       // the curl of a·sin(k·x …)
    }
    // a gentle stream along the whole field, so the flow goes somewhere
    return v + vec2(0.6, 0.1);
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    float steps = 20.0;
    float stepLen = 0.012 * P_LENGTH;
    float speed = floor(P_SPEED + 0.5);
    vec2 q = p;
    float lit = 0.0;
    float fast = 0.0;
    for (int i = 0; i < 20; i++) {
        float fi = float(i);
        vec2 v = flow_velocity(q, ang);
        float s = length(v);
        if (i == 0) fast = s;
        q -= v / max(s, 1e-3) * stepLen;                    // one step upstream
        // sparse specks of light, fixed in the flow: tiny points, which the
        // tracing smears into thin streaks along the streamline
        vec2 g = q * 40.0 * P_DENSITY;
        vec2 cell = floor(g);
        vec2 jit = fl_hash2(cell + 7.0);
        float speck = step(0.78, fl_hash(cell)) * smoothstep(0.25, 0.05, length(fract(g) - jit));
        // a pulse that runs downstream: whole steps per loop, so it loops
        float pulse = fract(fi / steps + u_phase * speed * 4.0 + fl_hash(cell + 3.3));
        lit += speck * pow(1.0 - pulse, 3.0);
    }
    lit /= steps * 0.05;
    vec3 tint = mix(u_c1, mix(u_c2, u_c3, smoothstep(1.0, 2.2, fast)), smoothstep(0.4, 1.4, fast));
    vec3 col = u_c0 + tint * clamp(lit * u_intensity, 0.0, 1.5);
    return vec4(col * fl_vignette(uv, 0.5), 1.0);
}

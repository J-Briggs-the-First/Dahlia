// Data flow: streams of glowing particles, cool (u_c2) from the left and
// warm (u_c3) from the right, colliding and swirling together in the middle
// over a dark field (u_c0 → u_c1). Particles travel along the streamlines of
// a divergence-free flow; each streamline carries dashes that move a whole
// number of steps per loop.

float stream(vec2 p, float dir, float ang, float seed, out float glow) {
    vec2 per = vec2(1000.0);
    float psi = p.y + 0.45 * fl_fbm3(p * 0.8 + vec2(seed, 1.0), per, ang)
              + 0.25 * sin(p.x * 0.8 * dir + ang);
    float lanes = 26.0 * P_DENSITY;
    float lane = floor(psi * lanes);
    float across = abs(fract(psi * lanes) - 0.5);
    float h = fl_hash(vec2(lane, seed));
    float speed = floor((2.0 + h * 4.0) * P_FLOW + 0.5);  // whole dashes per loop
    float along = fract(p.x * dir * 2.2 + h * 7.0 - u_phase * speed);
    float dot_ = smoothstep(0.16, 0.0, across) * smoothstep(0.0, 0.03, along) * smoothstep(0.35, 0.05, along);
    glow = smoothstep(0.5, 0.0, across) * 0.15;
    return dot_ * step(0.35, fl_hash(vec2(lane, seed + 3.0)));
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    vec2 p = fl_space(uv);
    float g1;
    float g2;
    // the meeting line between the streams wanders over the loop
    float meet = 0.25 * sin(ang + p.y * 1.5) + 0.15 * fl_noise(p * 1.2, vec2(1000.0), ang);
    float left = smoothstep(0.6, -0.6, p.x - meet);
    vec2 q = p + 0.2 * u_intensity * P_TURBULENCE * fl_curl(p * 0.7, vec2(1000.0), ang) * smoothstep(1.2, 0.0, abs(p.x - meet));
    float a = stream(q, 1.0, ang, 1.0, g1) * left;
    float b = stream(q, -1.0, ang, 5.0, g2) * (1.0 - left);
    vec3 col = mix(u_c0, u_c1, smoothstep(1.5, 0.0, abs(p.x - meet)) * 0.6);
    col += u_c2 * (a * 1.4 + g1 * left) + u_c3 * (b * 1.4 + g2 * (1.0 - left));
    col += (u_c2 + u_c3) * 0.12 * smoothstep(0.5, 0.0, abs(p.x - meet));   // the collision glows
    return vec4(col * fl_vignette(uv, 0.7), 1.0);
}

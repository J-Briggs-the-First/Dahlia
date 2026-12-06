// Ocean water at night, seen at a low angle, lit by a cold light and a
// warm one (u_c2, u_c3) over deep water (u_c0, u_c1).
//
// The surface is a sum of deep-water waves. Deep water obeys the dispersion
// relation ω² = g·k, so a wave of wavelength λ travels at √(gλ/2π): long
// swells run faster than short chop. A wave that completes m whole cycles in
// one loop of length T must have ω = 2πm/T, hence λ = gT²/(2π m²): every wave
// here takes m = 1 … 6, so the sea follows the true dispersion and still
// loops exactly. Directions spread around the wind and phases are random.
// Small capillary ripples (flow noise) ride on top.
//
// Physics: P_WIND (direction), P_HEIGHT, P_SPREAD, P_CHOPPINESS, P_RIPPLES, P_GLINTS

// height and slope (h, dh/dx, dh/dy) of the swell at Q
vec3 ocean(vec2 q) {
    float wind = P_WIND * PI * 0.5 + PI * 0.5;            // waves come towards the viewer
    vec3 sum = vec3(0.0);
    for (int n = 0; n < 18; n++) {
        float fn = float(n);
        float m = 1.0 + floor(fn / 3.0);                  // cycles per loop: 1 … 6
        float lambda = 7.0 / (m * m);                      // wavelength from the dispersion
        float k = TAU / lambda;
        float th = wind + P_SPREAD * (fl_hash(vec2(fn, 1.3)) - 0.5) * PI;
        vec2 dir = vec2(cos(th), sin(th));
        // the spectrum: most energy in the second band, steepness kept below breaking
        float a = 0.06 * lambda * P_HEIGHT * exp(-0.18 * (m - 2.0) * (m - 2.0))
                * (0.6 + 0.4 * fl_hash(vec2(fn, 7.1)));
        float phase = dot(dir, q) * k - TAU * m * u_phase + TAU * fl_hash(vec2(fn, 4.7));
        sum += vec3(a * cos(phase), -a * k * sin(phase) * dir);
    }
    return sum;
}

vec4 fl_main(vec2 uv) {
    float ang = u_phase * TAU;
    // perspective: the far water (top) is squeezed towards the horizon
    float y = uv.y + 0.12;
    float dist = 1.0 / y;
    vec2 q = vec2((uv.x - 0.5) * (u_res.x / u_res.y) * dist, dist * 1.6) * u_scale * 0.55;
    vec3 w = ocean(q);
    // capillary ripples on top of the swell
    vec2 per = vec2(1000.0);
    float e = 0.03;
    vec2 rq = q * 3.0;
    float r0 = fl_fbm3(rq, per, ang * 2.0);
    vec2 rs = vec2(fl_fbm3(rq + vec2(e, 0.0), per, ang * 2.0) - r0,
                   fl_fbm3(rq + vec2(0.0, e), per, ang * 2.0) - r0) / e * 0.16 * P_RIPPLES;
    // choppiness: wind-driven waves have sharper crests than troughs
    vec2 slope = w.yz * (1.0 + P_CHOPPINESS * smoothstep(-0.02, 0.06, w.x)) + rs;
    vec3 n = normalize(vec3(-slope, 1.2 / max(u_intensity, 0.05)));
    vec3 view = normalize(vec3(0.0, -0.8, 0.6));
    vec3 r = reflect(-view, n);
    vec3 cold = normalize(vec3(0.5, -0.65, 0.6));
    vec3 warm = normalize(vec3(-0.6, -0.7, 0.4));
    float s1 = pow(max(dot(r, cold), 0.0), 9.0);
    float s2 = pow(max(dot(r, warm), 0.0), 11.0);
    float fres = pow(1.0 - max(dot(n, view), 0.0), 3.0);
    vec3 col = mix(u_c0, u_c1, clamp(0.35 + w.x * 3.0 + fres * 0.8, 0.0, 1.0));
    col += (u_c2 * s1 * 2.2 + u_c3 * s2 * 2.0) * P_GLINTS;
    col *= smoothstep(0.0, 0.35, uv.y) * fl_vignette(uv, 0.6);
    return vec4(col, 1.0);
}

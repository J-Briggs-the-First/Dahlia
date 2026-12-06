// Fluidity: shared shader library.
//
// Every preset is a function  vec4 fl_main(vec2 uv)  with uv in [0, 1],
// (0, 0) at the top left. The host (GNOME Shell on the desktop, GTK for
// previews) declares these uniforms before this file:
//
//   u_phase      0 → 1 over one loop. Every motion is a periodic function of
//                it, so the last frame meets the first exactly: a seamless loop.
//   u_res        size of what is being drawn, in pixels
//   u_scale      size of the features (larger = more, smaller detail)
//   u_intensity  how strong the motion is (about 0.2 – 1.5)
//   u_seed       varies the pattern
//   u_c0 … u_c3  the model's four colours
//
// and, for presets that animate a picture, vec4 fl_image(vec2 uv).
//
// Fluid motion comes from curl noise: the velocity is the curl of a scalar
// "stream function", so it is divergence-free, like an incompressible fluid
// (Bridson, Houriham & Nordenstam, "Curl-noise for procedural fluid flow",
// SIGGRAPH 2007). The stream function itself is flow noise whose gradients
// rotate by whole turns over a loop (after Perlin & Neyret's flow noise), so
// it swirls and evolves rather than sliding, and still loops exactly.

#define TAU 6.28318530718
#define PI 3.14159265359

float fl_hash(vec2 p) {
    return fract(sin(dot(p, vec2(12.9898, 78.233)) + u_seed * 0.1731) * 43758.5453);
}

vec2 fl_hash2(vec2 p) {
    return vec2(fl_hash(p), fl_hash(p + vec2(17.17, 31.31)));
}

// The gradient at a lattice point, turned by a whole number of turns per loop.
vec2 fl_grad(vec2 cell, float ang) {
    float h = fl_hash(cell);
    float k = floor(fl_hash(cell + 7.7) * 4.0);          // 0 1 2 3
    k = k < 2.0 ? k - 2.0 : k - 1.0;                     // -2 -1 1 2
    float a = h * TAU + ang * k;
    return vec2(cos(a), sin(a));
}

// Gradient noise that tiles every `per` cells, with gradients rotated by
// ANG (pass u_phase * TAU, or a whole multiple of it, for a seamless loop).
// Roughly in [-0.7, 0.7].
float fl_noise(vec2 p, vec2 per, float ang) {
    vec2 i = floor(p);
    vec2 f = p - i;
    vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    vec2 i00 = mod(i, per);
    vec2 i10 = mod(i + vec2(1.0, 0.0), per);
    vec2 i01 = mod(i + vec2(0.0, 1.0), per);
    vec2 i11 = mod(i + vec2(1.0, 1.0), per);
    float a = dot(fl_grad(i00, ang), f);
    float b = dot(fl_grad(i10, ang), f - vec2(1.0, 0.0));
    float c = dot(fl_grad(i01, ang), f - vec2(0.0, 1.0));
    float d = dot(fl_grad(i11, ang), f - vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

// Fractal sums. Each octave turns twice as many times per loop, so finer
// detail moves faster, as eddies do in real turbulence.
float fl_fbm3(vec2 p, vec2 per, float ang) {
    float s = 0.0;
    float a = 0.5;
    for (int i = 0; i < 3; i++) {
        s += a * fl_noise(p, per, ang);
        p = p * 2.0 + vec2(13.1, 7.3);
        per *= 2.0;
        ang *= 2.0;
        a *= 0.5;
    }
    return s;
}

// (Settings ▸ Fluidity ▸ Detail ▸ Light: three octaves instead of five)
#ifdef FL_LOW_DETAIL
#define FL_OCTAVES 3
#else
#define FL_OCTAVES 5
#endif

float fl_fbm5(vec2 p, vec2 per, float ang) {
    float s = 0.0;
    float a = 0.5;
    for (int i = 0; i < FL_OCTAVES; i++) {
        s += a * fl_noise(p, per, ang);
        p = p * 2.0 + vec2(13.1, 7.3);
        per *= 2.0;
        ang *= 2.0;
        a *= 0.5;
    }
    return s;
}

// Divergence-free velocity: the curl of the stream function fl_fbm3.
vec2 fl_curl(vec2 p, vec2 per, float ang) {
    float e = 0.02;
    float n1 = fl_fbm3(p + vec2(0.0, e), per, ang);
    float n2 = fl_fbm3(p - vec2(0.0, e), per, ang);
    float n3 = fl_fbm3(p + vec2(e, 0.0), per, ang);
    float n4 = fl_fbm3(p - vec2(e, 0.0), per, ang);
    return vec2(n1 - n2, n4 - n3) / (2.0 * e);
}

// Centred coordinates, 1 unit = the height of the picture, times u_scale.
vec2 fl_space(vec2 uv) {
    return (uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0) * u_scale;
}

// A four-stop colour ramp through the model's colours.
vec3 fl_ramp(float t) {
    t = clamp(t, 0.0, 1.0) * 3.0;
    if (t < 1.0) return mix(u_c0, u_c1, t);
    if (t < 2.0) return mix(u_c1, u_c2, t - 1.0);
    return mix(u_c2, u_c3, t - 2.0);
}

float fl_vignette(vec2 uv, float amount) {
    vec2 d = uv - 0.5;
    return 1.0 - amount * dot(d, d) * 1.6;
}

// ---- geometry helpers (the geometric presets)

// distance from P to the segment A–B
float fl_seg(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a;
    vec2 ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-7), 0.0, 1.0);
    return length(pa - ba * h);
}

vec2 fl_rot(vec2 v, float a) {
    float c = cos(a);
    float s = sin(a);
    return vec2(c * v.x - s * v.y, s * v.x + c * v.y);
}

// Easing for looping motion: 0 → 1 with a pause at each end; SHARP 0 is
// gentle (smoothstep), 1 snappy. Motion that eases stops on whole beats,
// which is what makes geometric loops feel deliberate.
float fl_ease(float t, float sharp) {
    t = clamp(t, 0.0, 1.0);
    float k = 1.0 + sharp * 5.0;
    float a = pow(t, k);
    return a / (a + pow(1.0 - t, k));
}

// a soft glowing dot of radius R at distance D
float fl_glow(float d, float r) {
    return smoothstep(r, r * 0.4, d) + 0.35 * exp(-d / max(r, 1e-4) * 1.6);
}

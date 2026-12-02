#version 330 core
in vec3 direccion;
out vec4 fragColor;
uniform float luz;

float azar(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float ruido(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(azar(i), azar(i + vec2(1, 0)), f.x), mix(azar(i + vec2(0, 1)), azar(i + vec2(1, 1)), f.x), f.y);
}

void main() {
    vec3 d = normalize(direccion);
    float alto = clamp(d.y, 0.0, 1.0);
    // del horizonte claro a un gris azulado arriba
    vec3 c = mix(vec3(0.84, 0.86, 0.87), vec3(0.58, 0.68, 0.80), pow(alto, 0.6));
    // nubes: varias capas de ruido sobre un plano alto
    vec2 p = d.xz / (alto + 0.12) * 1.3;
    float n = 0.0, a = 0.5;
    for (int i = 0; i < 5; i++) {
        n += a * ruido(p);
        p = p * 2.1 + 7.3;
        a *= 0.5;
    }
    float nube = smoothstep(0.34, 0.72, n);
    c = mix(c, vec3(0.93, 0.93, 0.94) - 0.12 * smoothstep(0.62, 0.85, n), nube * 0.85);
    // bajo el horizonte: la bruma del suelo
    c = mix(c, vec3(0.56, 0.52, 0.45), smoothstep(0.0, -0.08, d.y));
    fragColor = vec4(c * luz, 1.0);
}

#version 330 core
in vec2 uv;
in float edad;
in float semilla;
in float tipo;
out vec4 fragColor;

uniform float tiempo;
uniform float luzAmbiente;

float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

// ruido de valor: interpola valores al azar puestos en una grilla
float ruido(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x),
               mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}

// varias capas de ruido, cada una con el doble de detalle y la mitad de peso
float fbm(vec2 p) {
    float v = 0.0, a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * ruido(p);
        p *= 2.0;
        a *= 0.5;
    }
    return v;
}

void main() {
    float r = length(uv);
    if (r > 1.0) discard;

    vec2 q = uv * 1.6 + semilla * 37.0;
    vec3 color;
    float alfa;

    if (tipo < 0.5) {
        // fuego: el ruido sube con el tiempo y recorta la forma de la llama
        float n = fbm(q * 1.5 + vec2(0.0, -tiempo * 2.5));
        float forma = smoothstep(1.0, 0.1, r + (n - 0.5) * 0.9);
        float calor = forma * (1.0 - edad);
        // de blanco amarillento en el centro a rojo oscuro al enfriarse
        color = mix(vec3(0.9, 0.12, 0.0), vec3(1.0, 0.55, 0.05), smoothstep(0.1, 0.5, calor));
        color = mix(color, vec3(1.0, 0.95, 0.7), smoothstep(0.55, 0.95, calor));
        alfa = calor * smoothstep(0.0, 0.1, edad) * 0.85;
        color *= 1.6;
    } else {
        float n = fbm(q + vec2(tiempo * 0.15, -tiempo * 0.1));
        float forma = smoothstep(1.0, 0.2, r + (n - 0.5) * 0.8);
        float aparece = smoothstep(0.0, 0.15, edad) * (1.0 - smoothstep(0.6, 1.0, edad));
        if (tipo < 1.5) {
            color = mix(vec3(0.05), vec3(0.32, 0.31, 0.3), n) * (0.35 + luzAmbiente);
            alfa = forma * aparece * 0.55;
        } else {
            color = vec3(0.55, 0.5, 0.43) * (0.3 + luzAmbiente);
            alfa = forma * aparece * 0.3;
        }
    }
    fragColor = vec4(pow(clamp(color, 0.0, 1.0), vec3(1.0 / 2.2)), alfa);
}

#version 330 core
#define MAX_LUCES 32

struct Luz {
    int tipo;          // 0 direccional, 1 puntual, 2 focal
    vec3 color;
    vec3 posicion;
    vec3 direccion;
    float kc, kl, kq;
    float cosInt, cosExt;
};

struct Material {
    vec3 color;
    float brillo;
    float especular;
    float emisivo;
    float triplanar;
    float opacidad;
    bool usaColor, usaNormal, usaRugosidad, usaEmisiva;
    bool usaPiso;        // en triplanar: otra textura para lo que mira hacia arriba
};

in vec3 posMundo;
in vec3 normal;
in vec2 uv;
in vec4 posLuz;
out vec4 fragColor;

uniform Luz luces[MAX_LUCES];
uniform int numLuces;
uniform int luzConSombra;        // indice de la luz que usa el mapa de sombras (-1 ninguna)
uniform Material material;
uniform sampler2D texColor;
uniform sampler2D texNormal;
uniform sampler2D texRugosidad;
uniform sampler2D texEmisiva;
uniform sampler2D texPiso;
uniform sampler2DShadow mapaSombra;

uniform vec3 posCamara;
uniform float ambiente;
uniform float niebla;            // densidad; 0 = sin humo
uniform vec3 colorNiebla;
uniform float alturaHumo;
uniform float corteY;            // lo que queda mas arriba no se dibuja (para ver sin techo)
uniform float resalte;           // objeto seleccionado

// Proyeccion triplanar: la textura se proyecta por los tres ejes del mundo y se
// mezcla segun hacia donde mira la superficie. Sirve para mallas sin buenas UV.
vec3 pesosTriplanar(vec3 N) {
    vec3 w = pow(abs(N), vec3(4.0));
    return w / (w.x + w.y + w.z);
}

vec4 muestraTriplanar(sampler2D t, vec3 w) {
    vec3 p = posMundo / material.triplanar;
    return texture(t, p.zy) * w.x + texture(t, p.xz) * w.y + texture(t, p.xy) * w.z;
}

vec3 normalTriplanar(vec3 N, vec3 w) {
    vec3 p = posMundo / material.triplanar;
    vec3 tx = texture(texNormal, p.zy).xyz * 2.0 - 1.0;
    vec3 ty = texture(texNormal, p.xz).xyz * 2.0 - 1.0;
    vec3 tz = texture(texNormal, p.xy).xyz * 2.0 - 1.0;
    tx = vec3(tx.xy + N.zy, N.x);
    ty = vec3(ty.xy + N.xz, N.y);
    tz = vec3(tz.xy + N.xy, N.z);
    return normalize(tx.zyx * w.x + ty.xzy * w.y + tz.xyz * w.z);
}

// Base tangente armada con derivadas de pantalla (no hace falta guardar tangentes en la malla)
vec3 normalConMapa(vec3 N) {
    vec3 dp1 = dFdx(posMundo), dp2 = dFdy(posMundo);
    vec2 d1 = dFdx(uv), d2 = dFdy(uv);
    vec3 T = cross(dp2, N) * d1.x + cross(N, dp1) * d2.x;
    vec3 B = cross(dp2, N) * d1.y + cross(N, dp1) * d2.y;
    float inv = inversesqrt(max(dot(T, T), dot(B, B)) + 1e-12);
    vec3 t = texture(texNormal, uv).xyz * 2.0 - 1.0;
    return normalize(mat3(T * inv, B * inv, N) * t);
}

// PCF 3x3: promedia 9 comparaciones de profundidad para suavizar el borde
float sombra(vec3 N, vec3 L) {
    vec3 p = posLuz.xyz / posLuz.w * 0.5 + 0.5;
    if (p.z > 1.0 || p.x < 0.0 || p.x > 1.0 || p.y < 0.0 || p.y > 1.0) return 1.0;
    float sesgo = max(0.0025 * (1.0 - dot(N, L)), 0.0006);
    vec2 texel = 1.0 / vec2(textureSize(mapaSombra, 0));
    float s = 0.0;
    for (int i = -1; i <= 1; i++)
        for (int j = -1; j <= 1; j++)
            s += texture(mapaSombra, vec3(p.xy + vec2(i, j) * texel, p.z - sesgo));
    return s / 9.0;
}

vec3 blinnPhong(Luz luz, vec3 N, vec3 V, vec3 base, float ks) {
    vec3 L;
    float aten = 1.0;

    if (luz.tipo == 0) {
        L = normalize(-luz.direccion);
    } else {
        vec3 hacia = luz.posicion - posMundo;
        float d = length(hacia);
        L = hacia / d;
        aten = 1.0 / (luz.kc + luz.kl * d + luz.kq * d * d);

        if (luz.tipo == 2) {
            float theta = dot(L, normalize(-luz.direccion));
            aten *= clamp((theta - luz.cosExt) / (luz.cosInt - luz.cosExt), 0.0, 1.0);
        }
    }

    vec3 H = normalize(L + V);
    float dif = max(dot(N, L), 0.0);
    float esp = (dif > 0.0) ? pow(max(dot(N, H), 0.0), material.brillo) : 0.0;

    return aten * luz.color * (dif * base + ks * esp);
}

// curva ACES aproximada: comprime los valores altos en vez de quemarlos
vec3 tonos(vec3 c) {
    return clamp((c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14), 0.0, 1.0);
}

void main() {
    if (posMundo.y > corteY) discard;

    vec3 N = normalize(normal);
    if (!gl_FrontFacing) N = -N;
    vec3 V = normalize(posCamara - posMundo);

    vec3 base = material.color;
    float ks = material.especular;
    bool tri = material.triplanar > 0.0;
    vec3 w = tri ? pesosTriplanar(N) : vec3(0.0);

    if (material.usaColor) {
        vec4 t = tri ? muestraTriplanar(texColor, w) : texture(texColor, uv);
        if (tri && material.usaPiso && N.y > 0.0) {
            vec3 p = posMundo / material.triplanar;
            t = texture(texColor, p.zy) * w.x + texture(texPiso, p.xz * 1.5) * w.y + texture(texColor, p.xy) * w.z;
        }
        if (t.a < 0.3) discard;
        base *= t.rgb;
    }
    if (material.usaRugosidad) {
        float r = tri ? muestraTriplanar(texRugosidad, w).r : texture(texRugosidad, uv).r;
        ks *= (1.0 - r) * 2.0;
    }
    if (material.usaNormal) N = tri ? normalTriplanar(N, w) : normalConMapa(N);

    // ambiente hemisferico: algo mas de luz desde arriba que desde abajo
    vec3 c = ambiente * base * mix(vec3(0.55, 0.52, 0.5), vec3(1.0), N.y * 0.5 + 0.5);

    for (int i = 0; i < numLuces; i++) {
        vec3 aporte = blinnPhong(luces[i], N, V, base, ks);
        if (i == luzConSombra) aporte *= sombra(N, normalize(-luces[i].direccion));
        c += aporte;
    }

    if (material.usaEmisiva) c += texture(texEmisiva, uv).rgb * 1.5;
    c += base * material.emisivo;
    c = mix(c, vec3(1.0, 0.85, 0.1), resalte * (0.12 + 0.88 * pow(1.0 - max(dot(N, V), 0.0), 2.0)));

    // niebla exponencial cuadratica: f = e^-(densidad*d)^2
    // el humo queda bajo el techo: solo cuenta el tramo del rayo que va por dentro
    float d = length(posCamara - posMundo);
    if (posCamara.y > alturaHumo)
        d *= clamp((alturaHumo - posMundo.y) / max(posCamara.y - posMundo.y, 0.001), 0.0, 1.0);
    float f = exp(-pow(niebla * d, 2.0));
    c = mix(colorNiebla, c, clamp(f, 0.0, 1.0));

    // los calculos se hacen en espacio lineal; al final curva de tonos y gamma 2.2
    // vidrio: el reflejo especular sube la opacidad (se ve mas en angulo rasante)
    float a = material.opacidad;
    if (a < 1.0) a = clamp(a + 0.5 * pow(1.0 - max(dot(N, V), 0.0), 3.0), 0.0, 1.0);
    fragColor = vec4(pow(tonos(c), vec3(1.0 / 2.2)), a);
}

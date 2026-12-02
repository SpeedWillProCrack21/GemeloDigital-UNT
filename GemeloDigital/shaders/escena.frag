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
    float reflejo;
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
// boca del avatar que habla: centro y media anchura en reposo; bocaAbre de 0 (cerrada) a 1
in vec3 posReposo;
uniform vec4 boca;
uniform float bocaAbre;
uniform float ambiente;
uniform float niebla;            // densidad; 0 = sin humo
uniform vec3 colorNiebla;
uniform float alturaHumo;
uniform float corteY;            // lo que queda mas arriba no se dibuja (para ver sin techo)
uniform float resalte;           // objeto seleccionado

// ray tracing: BVH de los triangulos fijos (TrazadoRayos.h)
uniform samplerBuffer bvhNodos;  // 2 texeles por nodo: (min, primero|derecho) (max, cuenta)
uniform samplerBuffer bvhTris;   // 3 texeles por triangulo: (v0, r) (e1, g) (e2, b)
uniform bool trazado;
uniform int sombrasTrazadas;     // 0: sombras del volumen precalculado; 2 o 4: rayos de sombra por pixel
uniform sampler3D visibilidad;   // volumen de visibilidad: franja en X por cada luz
uniform vec3 visMin, visTam;
uniform int visLuces;
uniform samplerBuffer luzTris;   // luz precalculada por triangulo: (normales) (emergencia)
uniform float factorNormal, factorEmergencia;   // estado del apagon y parpadeo de emergencia
uniform bool pasadaReflejo;      // pasada a media resolucion: solo traza el reflejo de los pisos y espejos
uniform sampler2D texReflejo;    // resultado de esa pasada, que la pasada normal lee
uniform vec2 pantalla;           // tamano de la ventana en pixeles

// Visibilidad precalculada de la luz i en p (0 tapada, 1 llega). El filtro trilineal mezcla las 8 celdas
// vecinas, y la sombra queda suave como la de una luminaria de verdad.
float luzVisible(int i, vec3 p) {
    if (i >= visLuces) return 1.0;
    vec3 u = (p - visMin) / visTam;
    float nx = float(textureSize(visibilidad, 0).x) / float(visLuces);
    float x = clamp(u.x * nx, 0.5, nx - 0.5);   // sin mezclar con la franja de la luz vecina
    return texture(visibilidad, vec3((float(i) * nx + x) / (nx * float(visLuces)), u.y, u.z)).r;
}
uniform bool soloProfundidad;  // pasada previa: solo llena el z-buffer

// rayo contra caja alineada (metodo de las losas): t de entrada, o 1e30 si no la toca antes de tMax
float rayoCaja(vec3 o, vec3 inv, vec3 mn, vec3 mx, float tMax) {
    vec3 t0 = (mn - o) * inv, t1 = (mx - o) * inv;
    vec3 a = min(t0, t1), b = max(t0, t1);
    float tEntra = max(max(a.x, a.y), max(a.z, 0.0)), tSale = min(min(b.x, b.y), b.z);
    return (tSale >= tEntra && tEntra < tMax) ? tEntra : 1e30;
}

float cajaNodo(int i, vec3 o, vec3 inv, float tMax) {
    return rayoCaja(o, inv, texelFetch(bvhNodos, 2 * i).xyz, texelFetch(bvhNodos, 2 * i + 1).xyz, tMax);
}

// Moller-Trumbore: resuelve o + t*d = v0 + u*e1 + v*e2 con la regla de Cramer
float rayoTriangulo(vec3 o, vec3 d, vec3 v0, vec3 e1, vec3 e2) {
    vec3 p = cross(d, e2);
    float det = dot(e1, p);
    if (abs(det) < 1e-8) return -1.0;
    float inv = 1.0 / det;
    vec3 s = o - v0;
    float u = dot(s, p) * inv;
    if (u < 0.0 || u > 1.0) return -1.0;
    vec3 q = cross(s, e1);
    float v = dot(d, q) * inv;
    if (v < 0.0 || u + v > 1.0) return -1.0;
    return dot(e2, q) * inv;
}

// Recorre la BVH con una pila, primero la caja hija que el rayo atraviesa antes; una caja que
// empieza mas lejos que el choque ya encontrado se descarta entera. Con 'cualquiera' corta en el
// primer choque (rayo de sombra); si no, busca el mas cercano (reflejo) y devuelve en 'tri' cual fue.
float trazar(vec3 o, vec3 d, float tMax, bool cualquiera, out int tri) {
    vec3 inv = 1.0 / d;
    int pila[24];
    float entra[24];
    int n = 0;
    float t = tMax;
    tri = -1;
    float e0 = cajaNodo(0, o, inv, t);
    if (e0 < t) { pila[0] = 0; entra[0] = e0; n = 1; }
    while (n > 0) {
        n--;
        if (entra[n] >= t) continue;
        int i = pila[n];
        vec4 a = texelFetch(bvhNodos, 2 * i);
        int cuenta = int(texelFetch(bvhNodos, 2 * i + 1).w);
        if (cuenta > 0) {
            int primero = int(a.w);
            for (int k = primero; k < primero + cuenta; k++) {
                vec4 v0 = texelFetch(bvhTris, 3 * k);
                if (cualquiera && v0.w < 0.0) continue;   // columna o viga: no tapa la luz
                float h = rayoTriangulo(o, d, v0.xyz, texelFetch(bvhTris, 3 * k + 1).xyz, texelFetch(bvhTris, 3 * k + 2).xyz);
                if (h > 0.001 && h < t) {
                    t = h;
                    tri = k;
                    if (cualquiera) return t;
                }
            }
        } else {
            int cerca = i + 1, lejos = int(a.w);
            float ec = cajaNodo(cerca, o, inv, t), el = cajaNodo(lejos, o, inv, t);
            if (ec > el) {
                int x = cerca; cerca = lejos; lejos = x;
                float y = ec; ec = el; el = y;
            }
            // el mas cercano queda arriba de la pila para salir primero
            if (el < t && n < 24) { pila[n] = lejos; entra[n] = el; n++; }
            if (ec < t && n < 24) { pila[n] = cerca; entra[n] = ec; n++; }
        }
    }
    return t;
}

// color de lo que se ve en el reflejo: albedo del triangulo por la luz que tiene precalculada
vec3 colorReflejado(vec3 o, vec3 R, float t, int k) {
    if (k < 0) return colorNiebla;
    vec4 a = texelFetch(bvhTris, 3 * k), b = texelFetch(bvhTris, 3 * k + 1), c = texelFetch(bvhTris, 3 * k + 2);
    vec3 alb = vec3(abs(a.w), b.w, c.w);
    // la luz de ese triangulo ya viene calculada (con sus rayos de sombra) desde la CPU
    vec3 luz = vec3(ambiente) + factorNormal * texelFetch(luzTris, 2 * k).rgb
             + factorEmergencia * texelFetch(luzTris, 2 * k + 1).rgb;
    return alb * luz;
}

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
    if (soloProfundidad) { fragColor = vec4(0.0); return; }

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
    // boca abierta: elipse oscura sobre los labios, con la fila de dientes arriba; sigue la forma de cada visema
    if (bocaAbre > 0.02 && boca.w > 0.0) {
        vec3 q = posReposo - boca.xyz;
        float alto = 0.0035 + 0.0125 * bocaAbre;
        vec2 e = vec2(q.x / (boca.w * 0.82), (q.y + alto * 0.55) / alto);
        if (dot(e, e) < 1.0 && abs(q.z) < 0.035)
            base = e.y > 0.38 ? vec3(0.62, 0.58, 0.52) : vec3(0.035, 0.008, 0.008);
        else if (dot(e, e) < 1.7 && abs(q.z) < 0.035)
            base *= vec3(0.92, 0.62, 0.62);           // el borde de los labios
    }
    if (material.usaRugosidad) {
        float r = tri ? muestraTriplanar(texRugosidad, w).r : texture(texRugosidad, uv).r;
        ks *= (1.0 - r) * 2.0;
    }
    if (material.usaNormal) N = tri ? normalTriplanar(N, w) : normalConMapa(N);

    // ambiente hemisferico: algo mas de luz desde arriba que desde abajo
    vec3 c = ambiente * base * mix(vec3(0.55, 0.52, 0.5), vec3(1.0), N.y * 0.5 + 0.5);

    // Sombra trazada solo para las 4 luces que mas llegan a este punto: asi la luz de un ambiente ya no
    // atraviesa los muros hacia el de al lado. Se eligen con variables sueltas y no con un arreglo de 32,
    // porque un arreglo grande no cabe en los registros de la GPU y el shader se vuelve 4 veces mas lento.
    int m0 = -1, m1 = -1, m2 = -1, m3 = -1;
    float p0 = 1e-4, p1 = 1e-4, p2 = 1e-4, p3 = 1e-4;
    if (trazado && sombrasTrazadas > 0)
        for (int i = 0; i < numLuces; i++) {
            if (luces[i].tipo == 0) continue;
            vec3 h = luces[i].posicion - posMundo;
            float d = length(h);
            float w = dot(luces[i].color, vec3(0.3, 0.6, 0.1)) * max(dot(N, h / d), 0.0)
                    / (luces[i].kc + luces[i].kl * d + luces[i].kq * d * d);
            if (w <= p3) continue;
            if (w > p0) { m3 = m2; p3 = p2; m2 = m1; p2 = p1; m1 = m0; p1 = p0; m0 = i; p0 = w; }
            else if (w > p1) { m3 = m2; p3 = p2; m2 = m1; p2 = p1; m1 = i; p1 = w; }
            else if (w > p2) { m3 = m2; p3 = p2; m2 = i; p2 = w; }
            else { m3 = i; p3 = w; }
        }
    // Un solo recorrido de la BVH en todo el shader: las vueltas 0 a 3 son rayos de sombra hacia esas luces
    // y la 4 es el rayo de reflejo. Cada llamada a trazar() copia el recorrido entero en el programa de la
    // GPU, y con varias copias se acaban los registros (medido: de 4 a mas de 20 cuadros por segundo).
    int tapadas = 0;          // bit r encendido = la luz r-esima no llega
    float tRef = 0.0;
    int triRef = -1;
    vec3 R = reflect(-V, N);
    float F = material.reflejo + (1.0 - material.reflejo) * pow(1.0 - max(dot(N, V), 0.0), 5.0);
    if (material.reflejo < 0.5) F *= 0.7;   // terrazo: no es un espejo
    // casi de frente o a mas de 30 m el reflejo no se nota: no se traza
    // el reflejo se traza solo en la pasada a media resolucion (piso y espejo)
    bool conReflejo = pasadaReflejo && trazado && material.reflejo > 0.0 && F > 0.03 && length(posCamara - posMundo) < 30.0;
    vec3 o = posMundo + N * 0.02;
    for (int r = 0; r < 5; r++) {
        int m = r == 0 ? m0 : (r == 1 ? m1 : (r == 2 ? m2 : m3));
        if (r < 4 && (m < 0 || r >= sombrasTrazadas || pasadaReflejo)) continue;
        if (r == 4 && !conReflejo) break;
        vec3 h = r < 4 ? luces[m].posicion - posMundo : R;
        float d = r < 4 ? length(h) : 12.0;
        int k;
        float t = trazar(o, r < 4 ? h / d : R, r < 4 ? d - 0.05 : d, r < 4, k);
        if (r < 4) { if (t < d - 0.05) tapadas |= 1 << r; }
        else { tRef = t; triRef = k; }
    }
    if (pasadaReflejo) {
        fragColor = vec4(conReflejo ? colorReflejado(o, R, tRef, triRef) : vec3(0.0), 1.0);
        return;
    }

    for (int i = 0; i < numLuces; i++) {
        vec3 aporte = blinnPhong(luces[i], N, V, base, ks);
        if (i == luzConSombra) aporte *= sombra(N, normalize(-luces[i].direccion));
        // con rayos solo cuentan las luces cuya sombra se trazo: una luz sin trazar se colaria por los muros
        // y, al entrar o salir del grupo de las mas fuertes, dejaria bordes marcados en las paredes
        if (trazado && luces[i].tipo != 0) {
            if (sombrasTrazadas == 0) {
                aporte *= luzVisible(i, posMundo + N * 0.45);   // 0.45: el punto queda del lado del ambiente
            } else {
                int r = i == m0 ? 0 : (i == m1 ? 1 : (i == m2 ? 2 : (i == m3 ? 3 : 9)));
                if (r >= sombrasTrazadas || (tapadas & (1 << r)) != 0) aporte = vec3(0.0);
            }
        }
        c += aporte;
    }

    // reflejo trazado (piso pulido, espejo, vidrio); Fresnel de Schlick: F = F0 + (1 - F0)(1 - cos)^5
    if (trazado && material.reflejo > 0.0 && F > 0.03) {
        // reflejo de la pasada a media resolucion; a = cuanto de los 4 pixeles vecinos era superficie que refleja
        vec4 r = texture(texReflejo, gl_FragCoord.xy / pantalla);
        if (r.a > 0.01) c = mix(c, r.rgb / r.a, F);
    }

    // lo que esta fuera del edificio (patio, fachada y costados) recibe la luz del cielo, que el apagon no quita
    bool alAire = posMundo.z > 3.56 || abs(posMundo.x) > 12.13 || posMundo.z < -57.12
               || (posMundo.x < -8.75 && posMundo.z > 0.09)
               || (posMundo.x > -2.1 && posMundo.x < 3.22 && posMundo.z > 0.11 && posMundo.y > -0.2)
               || (posMundo.x > 3.22 && posMundo.z > 0.12);
    if (alAire)
        c += base * vec3(0.46, 0.48, 0.51) * (0.65 + 0.35 * max(N.y, 0.0)) * (factorNormal < 0.5 ? 1.25 : 0.75);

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

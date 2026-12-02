#ifndef TRAZADORAYOS_H
#define TRAZADORAYOS_H

#include "Objeto.h"
#include "Shader.h"
#include "Luz.h"
#include <algorithm>
#include <thread>

// BVH (jerarquia de volumenes envolventes) con los triangulos fijos del pabellon en coordenadas de mundo.
// Se sube a la GPU en dos texturas de datos (samplerBuffer) para que el shader lance rayos:
// cada pixel recorre el arbol probando cajas (losas) y solo prueba los triangulos de las hojas que toca.
class BVH {
private:
    struct Tri {
        glm::vec3 a, b, c, centro, color;
        bool sombra;   // muros: tapan las luces; el resto solo se ve en los reflejos
    };
    struct Nodo {
        glm::vec3 mn, mx;
        int der, primero, cuenta;   // hoja si cuenta > 0; si no, el hijo izquierdo es el nodo siguiente
    };

    vector<Tri> tris;
    vector<Nodo> nodos;
    GLuint bufNodos, bufTris, texNodos, texTris, texVis, bufLuz, texLuz;

    // losas en la CPU: true si el rayo entra a la caja antes de tMax
    static bool rayoCaja(glm::vec3 o, glm::vec3 inv, glm::vec3 mn, glm::vec3 mx, float tMax) {
        float tEntra = 0.0f, tSale = tMax;
        for (int k = 0; k < 3; k++) {
            float t0 = (mn[k] - o[k]) * inv[k], t1 = (mx[k] - o[k]) * inv[k];
            if (t0 > t1) swap(t0, t1);
            tEntra = max(tEntra, t0);
            tSale = min(tSale, t1);
            if (tEntra > tSale) return false;
        }
        return true;
    }

    // Moller-Trumbore, igual que en el shader y en el selector
    static float rayoTriangulo(glm::vec3 o, glm::vec3 d, const Tri& t) {
        glm::vec3 e1 = t.b - t.a, e2 = t.c - t.a, p = glm::cross(d, e2);
        float det = glm::dot(e1, p);
        if (fabs(det) < 1e-9f) return -1.0f;
        float inv = 1.0f / det;
        glm::vec3 s = o - t.a;
        float u = glm::dot(s, p) * inv;
        if (u < 0.0f || u > 1.0f) return -1.0f;
        glm::vec3 q = glm::cross(s, e1);
        float v = glm::dot(d, q) * inv;
        if (v < 0.0f || u + v > 1.0f) return -1.0f;
        return glm::dot(e2, q) * inv;
    }

    // rayo de sombra en la CPU: algun muro entre o y o + d*tMax
    bool tapa(glm::vec3 o, glm::vec3 d, float tMax) const {
        glm::vec3 inv;
        for (int k = 0; k < 3; k++) inv[k] = fabs(d[k]) > 1e-12f ? 1.0f / d[k] : 1e30f;
        int pila[64], n = 0;
        pila[n++] = 0;
        while (n > 0) {
            int i = pila[--n];
            const Nodo& nd = nodos[i];
            if (!rayoCaja(o, inv, nd.mn, nd.mx, tMax)) continue;
            if (nd.cuenta > 0) {
                for (int k = nd.primero; k < nd.primero + nd.cuenta; k++) {
                    if (!tris[k].sombra) continue;
                    float t = rayoTriangulo(o, d, tris[k]);
                    if (t > 0.001f && t < tMax) return true;
                }
            } else if (n < 62) {
                pila[n++] = nd.der;
                pila[n++] = i + 1;
            }
        }
        return false;
    }

    // division por la mediana de los centroides en el eje mas largo
    int armar(int ini, int fin) {
        int i = nodos.size();
        nodos.push_back(Nodo());
        glm::vec3 mn(1e9f), mx(-1e9f), cmn(1e9f), cmx(-1e9f);
        for (int k = ini; k < fin; k++) {
            mn = glm::min(mn, glm::min(tris[k].a, glm::min(tris[k].b, tris[k].c)));
            mx = glm::max(mx, glm::max(tris[k].a, glm::max(tris[k].b, tris[k].c)));
            cmn = glm::min(cmn, tris[k].centro);
            cmx = glm::max(cmx, tris[k].centro);
        }
        nodos[i].mn = mn;
        nodos[i].mx = mx;
        if (fin - ini <= 4) {
            nodos[i].primero = ini;
            nodos[i].cuenta = fin - ini;
            nodos[i].der = -1;
            return i;
        }
        glm::vec3 ext = cmx - cmn;
        int eje = ext.x > ext.y ? (ext.x > ext.z ? 0 : 2) : (ext.y > ext.z ? 1 : 2);
        int mitad = (ini + fin) / 2;
        nth_element(tris.begin() + ini, tris.begin() + mitad, tris.begin() + fin,
                    [eje](const Tri& p, const Tri& q) { return p.centro[eje] < q.centro[eje]; });
        armar(ini, mitad);
        int d = armar(mitad, fin);
        nodos[i].der = d;
        nodos[i].cuenta = 0;
        return i;
    }

    // Los muros, el piso y la losa son triangulos de muchos metros: su caja se cruza con casi todo
    // y el arbol pierde sentido. Se parten por el punto medio del lado mas largo hasta 2.5 m.
    void agregar(glm::vec3 a, glm::vec3 b, glm::vec3 c, glm::vec3 col, bool sombra, int nivel) {
        float lab = glm::length(b - a), lbc = glm::length(c - b), lca = glm::length(a - c);
        float mayor = max(lab, max(lbc, lca));
        if (mayor > 2.5f && nivel < 12) {
            if (mayor == lab) {
                glm::vec3 m = (a + b) * 0.5f;
                agregar(a, m, c, col, sombra, nivel + 1);
                agregar(m, b, c, col, sombra, nivel + 1);
            } else if (mayor == lbc) {
                glm::vec3 m = (b + c) * 0.5f;
                agregar(a, b, m, col, sombra, nivel + 1);
                agregar(a, m, c, col, sombra, nivel + 1);
            } else {
                glm::vec3 m = (c + a) * 0.5f;
                agregar(a, b, m, col, sombra, nivel + 1);
                agregar(m, b, c, col, sombra, nivel + 1);
            }
            return;
        }
        Tri t;
        t.a = a;
        t.b = b;
        t.c = c;
        t.centro = (a + b + c) / 3.0f;
        t.color = col;
        t.sombra = sombra;
        tris.push_back(t);
    }

    void llenar(GLuint& buf, GLuint& tex, const vector<glm::vec4>& datos) {
        if (!buf) {
            glGenBuffers(1, &buf);
            glGenTextures(1, &tex);
        }
        glBindBuffer(GL_TEXTURE_BUFFER, buf);
        glBufferData(GL_TEXTURE_BUFFER, datos.size() * sizeof(glm::vec4), datos.data(), GL_STATIC_DRAW);
        glBindTexture(GL_TEXTURE_BUFFER, tex);
        glTexBuffer(GL_TEXTURE_BUFFER, GL_RGBA32F, buf);
        glBindBuffer(GL_TEXTURE_BUFFER, 0);
    }

public:
    BVH() { bufNodos = bufTris = texNodos = texTris = texVis = bufLuz = texLuz = 0; }

    // volumen de visibilidad: grilla de puntos y, en cada punto, que fraccion llega de cada luz (0 o 1)
    glm::vec3 visMin, visTam;
    int visLuces;

    // Ray tracing precalculado: desde el centro de cada celda se lanza un rayo de sombra hacia cada luz.
    // Las luces y los muros no se mueven, asi que basta hacerlo una vez (o al mover algo con el gizmo).
    // Queda en una textura 3D con filtro trilineal: el shader lee la visibilidad de las 32 luces casi gratis.
    // Las luces van una al lado de la otra en X: la franja de la luz i ocupa [i*nx, (i+1)*nx).
    void calcularVisibilidad(const vector<glm::vec3>& luces, const vector<bool>& puntual,
                             glm::vec3 mn, glm::vec3 mx, float paso) {
        int nl = min((int)luces.size(), 32);
        int nx = (int)ceil((mx.x - mn.x) / paso), ny = (int)ceil((mx.y - mn.y) / paso), nz = (int)ceil((mx.z - mn.z) / paso);
        vector<unsigned char> datos((size_t)nx * nl * ny * nz);
        int hilos = max(1u, std::thread::hardware_concurrency());
        auto trabajar = [&](int h) {
            for (int z = h; z < nz; z += hilos)
                for (int y = 0; y < ny; y++)
                    for (int x = 0; x < nx; x++) {
                        glm::vec3 c = mn + (glm::vec3(x, y, z) + 0.5f) * paso;
                        for (int l = 0; l < nl; l++) {
                            bool ve = true;
                            if (puntual[l]) {
                                glm::vec3 h3 = luces[l] - c;
                                float d = glm::length(h3);
                                ve = d < 0.06f || !tapa(c, h3 / d, d - 0.05f);
                            }
                            datos[((size_t)z * ny + y) * nx * nl + (size_t)l * nx + x] = ve ? 255 : 0;
                        }
                    }
        };
        vector<std::thread> grupo;
        for (int h = 0; h < hilos; h++) grupo.push_back(std::thread(trabajar, h));
        for (std::thread& t : grupo) t.join();

        if (!texVis) glGenTextures(1, &texVis);
        glBindTexture(GL_TEXTURE_3D, texVis);
        glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
        glTexImage3D(GL_TEXTURE_3D, 0, GL_R8, nx * nl, ny, nz, 0, GL_RED, GL_UNSIGNED_BYTE, datos.data());
        glTexParameteri(GL_TEXTURE_3D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_3D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_3D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_3D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_3D, GL_TEXTURE_WRAP_R, GL_CLAMP_TO_EDGE);
        glPixelStorei(GL_UNPACK_ALIGNMENT, 4);
        visMin = mn;
        visTam = glm::vec3(nx, ny, nz) * paso;
        visLuces = nl;
        cout << "Visibilidad: " << nx << "x" << ny << "x" << nz << " celdas de " << paso << " m, " << nl << " luces, "
             << (long long)nx * ny * nz * nl << " rayos en " << hilos << " hilos" << endl;
    }

    int numTriangulos() { return tris.size(); }

    // se vuelve a armar si un objeto se mueve con el gizmo o se pone una barrera
    void construir(vector<Objeto*>& objetos) {
        tris.clear();
        nodos.clear();
        for (Objeto* o : objetos) {
            // los vidrios dejan pasar la luz y las luminarias son la fuente
            if (!o->visible || o->material->transparente() || o->material->emisivo > 0.0f) continue;
            if (o->material->nombre.compare(0, 5, "Hojas") == 0) continue;     // follaje calado
            glm::mat4 M = o->getModelo();
            // con textura el color del material es blanco: para el rebote se usa un gris medio
            glm::vec3 col = o->material->texColor ? o->material->color * 0.6f : o->material->color;
            if (o->material->colorMedio.r >= 0) col = o->material->colorMedio;
            // Cada ambiente se ilumina con una sola luz puntual: la sombra dura de una puerta, un marco o una
            // columna no existe con los fluorescentes repartidos del techo real (esas las da el mapa de sombras
            // de la luz cenital, suavizado con PCF). Los rayos de sombra solo chocan con lo que separa ambientes.
            const string& m = o->material->nombre;
            bool sombra = m == "Pared" || m == "Zocalo" || m == "Panel" || m == "Tabique" || m == "Mayolica" || m == "Ladrillo";
            const vector<unsigned int>& idx = o->malla->indices;
            for (size_t k = 0; k + 2 < idx.size(); k += 3)
                agregar(glm::vec3(M * glm::vec4(o->malla->posiciones[idx[k]], 1.0f)),
                        glm::vec3(M * glm::vec4(o->malla->posiciones[idx[k + 1]], 1.0f)),
                        glm::vec3(M * glm::vec4(o->malla->posiciones[idx[k + 2]], 1.0f)), col, sombra, 0);
        }
        if (tris.empty()) return;
        armar(0, tris.size());

        // nodo: (min, hoja ? primero : derecho) y (max, cuenta); triangulo: (v0, r) (e1, g) (e2, b);
        // r negativo marca un triangulo que no tapa la luz
        vector<glm::vec4> n(nodos.size() * 2), t(tris.size() * 3);
        for (size_t i = 0; i < nodos.size(); i++) {
            n[2 * i] = glm::vec4(nodos[i].mn, (float)(nodos[i].cuenta > 0 ? nodos[i].primero : nodos[i].der));
            n[2 * i + 1] = glm::vec4(nodos[i].mx, (float)nodos[i].cuenta);
        }
        for (size_t k = 0; k < tris.size(); k++) {
            t[3 * k] = glm::vec4(tris[k].a, tris[k].sombra ? tris[k].color.r : -tris[k].color.r - 0.001f);
            t[3 * k + 1] = glm::vec4(tris[k].b - tris[k].a, tris[k].color.g);
            t[3 * k + 2] = glm::vec4(tris[k].c - tris[k].a, tris[k].color.b);
        }
        llenar(bufNodos, texNodos, n);
        llenar(bufTris, texTris, t);
        cout << "BVH: " << tris.size() << " triangulos, " << nodos.size() << " nodos" << endl;
    }

    // Luz que recibe cada triangulo en su centro, con rayo de sombra hacia cada luz: lo que se ve en un
    // reflejo ya viene iluminado y el shader no recorre las 30 luces por pixel. Dos partes por triangulo:
    // luces normales (se apagan en el apagon) y de emergencia (con intensidad 1; el shader aplica el parpadeo).
    void iluminarTriangulos(vector<Luz*>& luces) {
        vector<glm::vec4> datos(tris.size() * 2);
        int hilos = max(1u, std::thread::hardware_concurrency());
        auto trabajar = [&](int h) {
            for (size_t k = h; k < tris.size(); k += hilos) {
                const Tri& t = tris[k];
                glm::vec3 n = glm::normalize(glm::cross(t.b - t.a, t.c - t.a));
                glm::vec3 p = t.centro + n * 0.05f;
                glm::vec3 normal(0.0f), emergencia(0.0f);
                for (Luz* l : luces) {
                    if (!l->controlable) continue;   // el fuego se mueve: no entra
                    LuzPuntual* lp = dynamic_cast<LuzPuntual*>(l);
                    if (!lp) {
                        LuzDireccional* ld = dynamic_cast<LuzDireccional*>(l);
                        if (ld) normal += l->color * l->intensidad * max(glm::dot(n, -ld->direccion), 0.0f);
                        continue;
                    }
                    glm::vec3 h3 = lp->posicion - p;
                    float d = glm::length(h3);
                    float dif = glm::dot(n, h3 / d);
                    if (dif <= 0.0f || tapa(p, h3 / d, d - 0.05f)) continue;
                    float aten = 1.0f / (lp->kc + lp->kl * d + lp->kq * d * d);
                    if (l->deEmergencia) emergencia += l->color * dif * aten;
                    else normal += l->color * l->intensidad * dif * aten;
                }
                datos[2 * k] = glm::vec4(normal, 0.0f);
                datos[2 * k + 1] = glm::vec4(emergencia, 0.0f);
            }
        };
        vector<std::thread> grupo;
        for (int h = 0; h < hilos; h++) grupo.push_back(std::thread(trabajar, h));
        for (std::thread& t : grupo) t.join();
        llenar(bufLuz, texLuz, datos);
    }

    void enlazar() {
        glActiveTexture(GL_TEXTURE6);
        glBindTexture(GL_TEXTURE_BUFFER, texNodos);
        glActiveTexture(GL_TEXTURE7);
        glBindTexture(GL_TEXTURE_BUFFER, texTris);
        glActiveTexture(GL_TEXTURE8);
        glBindTexture(GL_TEXTURE_3D, texVis);
        glActiveTexture(GL_TEXTURE9);
        glBindTexture(GL_TEXTURE_BUFFER, texLuz);
        glActiveTexture(GL_TEXTURE0);
    }

    void liberar() {
        if (!bufNodos) return;
        glDeleteBuffers(1, &bufNodos);
        glDeleteBuffers(1, &bufTris);
        glDeleteTextures(1, &texNodos);
        glDeleteTextures(1, &texTris);
        if (texVis) glDeleteTextures(1, &texVis);
        if (bufLuz) {
            glDeleteBuffers(1, &bufLuz);
            glDeleteTextures(1, &texLuz);
        }
        bufNodos = bufTris = texNodos = texTris = texVis = bufLuz = texLuz = 0;
    }
};

#endif

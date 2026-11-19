#ifndef TRAZADORAYOS_H
#define TRAZADORAYOS_H

#include "Objeto.h"
#include "Shader.h"
#include <algorithm>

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
    GLuint bufNodos, bufTris, texNodos, texTris;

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
    BVH() { bufNodos = bufTris = texNodos = texTris = 0; }

    int numTriangulos() { return tris.size(); }

    // se vuelve a armar si un objeto se mueve con el gizmo o se pone una barrera
    void construir(vector<Objeto*>& objetos) {
        tris.clear();
        nodos.clear();
        for (Objeto* o : objetos) {
            // los vidrios dejan pasar la luz y las luminarias son la fuente
            if (!o->visible || o->material->transparente() || o->material->emisivo > 0.0f) continue;
            glm::mat4 M = o->getModelo();
            // con textura el color del material es blanco: para el rebote se usa un gris medio
            glm::vec3 col = o->material->texColor ? o->material->color * 0.6f : o->material->color;
            // Cada ambiente se ilumina con una sola luz puntual: la sombra dura de una puerta, un marco o una
            // columna no existe con los fluorescentes repartidos del techo real (esas las da el mapa de sombras
            // de la luz cenital, suavizado con PCF). Los rayos de sombra solo chocan con lo que separa ambientes.
            const string& m = o->material->nombre;
            bool sombra = m == "Pared" || m == "Zocalo" || m == "Panel" || m == "Tabique";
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

    void enlazar() {
        glActiveTexture(GL_TEXTURE6);
        glBindTexture(GL_TEXTURE_BUFFER, texNodos);
        glActiveTexture(GL_TEXTURE7);
        glBindTexture(GL_TEXTURE_BUFFER, texTris);
        glActiveTexture(GL_TEXTURE0);
    }

    void liberar() {
        if (!bufNodos) return;
        glDeleteBuffers(1, &bufNodos);
        glDeleteBuffers(1, &bufTris);
        glDeleteTextures(1, &texNodos);
        glDeleteTextures(1, &texTris);
        bufNodos = bufTris = texNodos = texTris = 0;
    }
};

#endif

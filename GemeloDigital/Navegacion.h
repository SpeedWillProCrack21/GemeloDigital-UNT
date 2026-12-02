#ifndef NAVEGACION_H
#define NAVEGACION_H

#include "Objeto.h"
#include <vector>
#include <queue>
#include <cmath>
#include <algorithm>

// Grilla sobre la planta del edificio. Cada celda es un nodo del grafo,
// conectada con sus 8 vecinas (sin cortar esquinas de paredes).
// Dos capas: lo fijo (paredes, muebles) y lo dinamico (fuego, escombros, carrito).
class Navegacion {
private:
    float x0, z0;
    vector<char> fijo, dinamico, suelo;
    vector<float> costoExtra;

    int id(int i, int j) { return j * nx + i; }

    struct Nodo {
        float f;
        int celda;
        bool operator<(const Nodo& o) const { return f > o.f; }   // cola de minimos
    };

    float heuristica(int a, int b) {
        // octil: diagonales cuestan raiz(2)
        float dx = fabs(float(a % nx - b % nx)), dz = fabs(float(a / nx - b / nx));
        return tam * ((dx + dz) + (1.41421f - 2.0f) * min(dx, dz));
    }

    // Recorre el triangulo con puntos cada media celda (coordenadas baricentricas).
    // Lo que queda a la altura del cuerpo bloquea; lo que esta al ras es piso.
    void rasterizar(glm::vec3 a, glm::vec3 b, glm::vec3 c, vector<char>& bloqueo) {
        float yMin = min(a.y, min(b.y, c.y)), yMax = max(a.y, max(b.y, c.y));
        if (yMax < -0.3f) return;   // pisos de abajo de la escalera
        bool esPiso = yMax < Y_PISO;
        if (!esPiso && (yMin > Y_CUERPO || yMax < Y_PISO)) return;

        float lado = max(glm::length(b - a), max(glm::length(c - a), glm::length(c - b)));
        int n = (int)ceil(lado / (tam * 0.5f));
        if (n < 1) n = 1;
        for (int i = 0; i <= n; i++)
            for (int j = 0; j <= n - i; j++) {
                float u = (float)i / n, v = (float)j / n;
                glm::vec3 p = a + (b - a) * u + (c - a) * v;
                int k = celda(p);
                if (k < 0) continue;
                if (esPiso) suelo[k] = 1;
                else if (p.y > Y_PISO && p.y < Y_CUERPO) bloqueo[k] = 1;
            }
    }

public:
    const float Y_PISO = 0.45f;     // por debajo se considera piso (hay pisos elevados y marcos)
    const float Y_CUERPO = 1.7f;

    float tam;
    int nx, nz;
    int version;           // sube cada vez que cambia el mapa: los agentes recalculan
    int nodosExpandidos;   // del ultimo A*, para el informe

    Navegacion() {
        x0 = z0 = 0;
        tam = 0.3f;
        nx = nz = 0;
        version = 0;
        nodosExpandidos = 0;
    }

    int total() { return nx * nz; }
    glm::vec2 origen() { return glm::vec2(x0, z0); }
    bool dentro(int i, int j) { return i >= 0 && j >= 0 && i < nx && j < nz; }

    glm::vec3 centro(int c) { return glm::vec3(x0 + (c % nx + 0.5f) * tam, 0, z0 + (c / nx + 0.5f) * tam); }

    int celda(glm::vec3 p) {
        int i = (int)floor((p.x - x0) / tam), j = (int)floor((p.z - z0) / tam);
        if (!dentro(i, j)) return -1;
        return id(i, j);
    }

    bool libre(int c) { return c >= 0 && !fijo[c] && !dinamico[c]; }
    bool libre(glm::vec3 p) { return libre(celda(p)); }
    bool esFijo(int c) { return fijo[c]; }
    bool esDinamico(int c) { return dinamico[c]; }
    bool haySuelo(int c) { return suelo[c]; }
    float costo(int c) { return costoExtra[c]; }

    // El mapa sale de la geometria: se recorren los triangulos de cada objeto ya
    // transformados a mundo. Luego se engorda lo bloqueado segun el radio del agente.
    void construir(vector<Objeto*>& objetos, glm::vec3 limMin, glm::vec3 limMax, float radio) {
        x0 = limMin.x - 1.0f;
        z0 = limMin.z - 1.0f;
        nx = (int)ceil((limMax.x - limMin.x + 2.0f) / tam);
        nz = (int)ceil((limMax.z - limMin.z + 2.0f) / tam);

        vector<char> bloqueo(nx * nz, 0);
        suelo.assign(nx * nz, 0);
        dinamico.assign(nx * nz, 0);
        costoExtra.assign(nx * nz, 0);

        for (Objeto* o : objetos) {
            if (!o->obstaculo || !o->visible) continue;
            glm::vec3 mn, mx;
            o->cajaMundo(mn, mx);
            if (mn.y > Y_CUERPO) continue;

            glm::mat4 M = o->getModelo();
            vector<glm::vec3> w(o->malla->posiciones.size());
            for (size_t i = 0; i < w.size(); i++) w[i] = glm::vec3(M * glm::vec4(o->malla->posiciones[i], 1.0f));
            const vector<unsigned int>& idx = o->malla->indices;
            for (size_t i = 0; i + 2 < idx.size(); i += 3)
                rasterizar(w[idx[i]], w[idx[i + 1]], w[idx[i + 2]], bloqueo);
        }

        int r = (int)ceil(radio / tam - 0.5f);
        fijo.assign(nx * nz, 0);
        for (int j = 0; j < nz; j++)
            for (int i = 0; i < nx; i++) {
                bool b = !suelo[id(i, j)];
                for (int dj = -r; dj <= r && !b; dj++)
                    for (int di = -r; di <= r && !b; di++)
                        if (dentro(i + di, j + dj) && bloqueo[id(i + di, j + dj)]) b = true;
                fijo[id(i, j)] = b;
            }
        version++;
    }

    // deja libres solo las celdas a las que se llega caminando desde p
    void conservarAlcanzable(glm::vec3 p) {
        int ini = libreCercana(p);
        if (ini < 0) return;
        vector<char> visto(nx * nz, 0);
        vector<int> pila(1, ini);
        visto[ini] = 1;
        while (!pila.empty()) {
            int u = pila.back();
            pila.pop_back();
            int ui = u % nx, uj = u / nx;
            int d[4][2] = { {1,0}, {-1,0}, {0,1}, {0,-1} };
            for (int k = 0; k < 4; k++) {
                int vi = ui + d[k][0], vj = uj + d[k][1];
                if (!dentro(vi, vj)) continue;
                int v = id(vi, vj);
                if (visto[v] || fijo[v]) continue;
                visto[v] = 1;
                pila.push_back(v);
            }
        }
        for (int c = 0; c < nx * nz; c++) if (!visto[c]) fijo[c] = 1;
    }

    void limpiarDinamico() {
        fill(dinamico.begin(), dinamico.end(), 0);
        fill(costoExtra.begin(), costoExtra.end(), 0.0f);
    }

    void bloquearCirculo(glm::vec3 c, float r) {
        for (int k = 0; k < nx * nz; k++) {
            glm::vec3 p = centro(k);
            if (glm::length(glm::vec2(p.x - c.x, p.z - c.z)) < r) dinamico[k] = 1;
        }
    }

    void bloquearCaja(glm::vec3 mn, glm::vec3 mx) {
        for (int k = 0; k < nx * nz; k++) {
            glm::vec3 p = centro(k);
            if (p.x > mn.x && p.x < mx.x && p.z > mn.z && p.z < mx.z) dinamico[k] = 1;
        }
    }

    // zona de riesgo: cuesta mas pasar cerca (humo, calor)
    void agregarCosto(glm::vec3 c, float r, float valor) {
        for (int k = 0; k < nx * nz; k++) {
            glm::vec3 p = centro(k);
            float d = glm::length(glm::vec2(p.x - c.x, p.z - c.z));
            if (d < r) costoExtra[k] += valor * (1.0f - d / r);
        }
    }

    void cambio() { version++; }

    // si el punto cae en celda bloqueada, busca la libre mas cercana
    int libreCercana(glm::vec3 p) {
        int c = celda(p);
        if (libre(c)) return c;
        int mejor = -1;
        float dMin = 1e9f;
        for (int k = 0; k < nx * nz; k++) {
            if (!libre(k)) continue;
            float d = glm::length(centro(k) - glm::vec3(p.x, 0, p.z));
            if (d < dMin) { dMin = d; mejor = k; }
        }
        return mejor;
    }

    // A*: g = costo acumulado, h = octil, f = g + h
    // costo de pasar a una vecina = distancia * (1 + costoExtra)
    vector<glm::vec3> buscar(glm::vec3 desde, glm::vec3 hasta, float* costoTotal = NULL) {
        vector<glm::vec3> ruta;
        nodosExpandidos = 0;
        int ini = libreCercana(desde), fin = libreCercana(hasta);
        if (ini < 0 || fin < 0) return ruta;

        vector<float> g(nx * nz, 1e9f);
        vector<int> padre(nx * nz, -1);
        vector<char> cerrado(nx * nz, 0);
        priority_queue<Nodo> abiertos;

        g[ini] = 0;
        abiertos.push({ heuristica(ini, fin), ini });

        while (!abiertos.empty()) {
            int u = abiertos.top().celda;
            abiertos.pop();
            if (cerrado[u]) continue;
            cerrado[u] = 1;
            nodosExpandidos++;
            if (u == fin) break;

            int ui = u % nx, uj = u / nx;
            for (int dj = -1; dj <= 1; dj++)
                for (int di = -1; di <= 1; di++) {
                    if (di == 0 && dj == 0) continue;
                    int vi = ui + di, vj = uj + dj;
                    if (!dentro(vi, vj)) continue;
                    int v = id(vi, vj);
                    if (!libre(v) || cerrado[v]) continue;
                    if (di != 0 && dj != 0 && (!libre(id(ui + di, uj)) || !libre(id(ui, uj + dj)))) continue;

                    float paso = (di != 0 && dj != 0) ? tam * 1.41421f : tam;
                    float ng = g[u] + paso * (1.0f + costoExtra[v]);
                    if (ng < g[v]) {
                        g[v] = ng;
                        padre[v] = u;
                        abiertos.push({ ng + heuristica(v, fin), v });
                    }
                }
        }

        if (padre[fin] < 0 && fin != ini) return ruta;   // no hay camino

        for (int c = fin; c != -1; c = padre[c]) ruta.push_back(centro(c));
        reverse(ruta.begin(), ruta.end());
        if (costoTotal) *costoTotal = g[fin];
        return suavizar(ruta);
    }

    // true si se puede ir en linea recta de a hasta b sin tocar nada ni entrar a zona de riesgo
    bool visible(glm::vec3 a, glm::vec3 b) {
        float d = glm::length(b - a);
        int n = (int)ceil(d / (tam * 0.5f));
        float tope = max(costo(celda(a)), costo(celda(b))) + 0.1f;
        for (int i = 1; i < n; i++) {
            glm::vec3 p = a + (b - a) * ((float)i / n);
            int c = celda(p);
            if (!libre(c) || costoExtra[c] > tope) return false;
            // margen a los lados para no rozar esquinas
            glm::vec3 lado = glm::normalize(glm::vec3(-(b - a).z, 0, (b - a).x)) * (tam * 0.6f);
            if (!libre(p + lado) || !libre(p - lado)) return false;
        }
        return true;
    }

    // La ruta de la grilla va en zigzag de celda en celda. Se quitan los puntos
    // intermedios siempre que el tramo directo este despejado.
    vector<glm::vec3> suavizar(const vector<glm::vec3>& r) {
        if (r.size() < 3) return r;
        vector<glm::vec3> s(1, r[0]);
        size_t i = 0;
        while (i < r.size() - 1) {
            size_t j = min(r.size() - 1, i + 40);
            while (j > i + 1 && !visible(r[i], r[j])) j--;
            s.push_back(r[j]);
            i = j;
        }
        return s;
    }

    static float longitud(const vector<glm::vec3>& r) {
        float L = 0;
        for (size_t i = 1; i < r.size(); i++) L += glm::length(r[i] - r[i - 1]);
        return L;
    }
};

#endif

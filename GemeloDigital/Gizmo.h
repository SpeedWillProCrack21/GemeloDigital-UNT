#ifndef GIZMO_H
#define GIZMO_H

#include "Objeto.h"
#include "Lineas.h"
#include <iomanip>

enum ModoGizmo { TRASLADAR, ROTAR, ESCALAR };

class Gizmo {
private:
    void imprimir(string nombre, const glm::mat4& m) {
        cout << nombre << " =" << endl;
        for (int f = 0; f < 4; f++) {
            cout << "  [";
            for (int c = 0; c < 4; c++) cout << setw(8) << m[c][f];
            cout << " ]" << endl;
        }
    }

public:
    ModoGizmo modo;
    int eje;   // 0 x, 1 y, 2 z

    Gizmo() {
        modo = TRASLADAR;
        eje = 0;
    }

    string nombreModo() {
        const char* n[] = { "traslacion", "rotacion", "escala" };
        return n[modo];
    }

    void aplicar(Objeto* o, float signo) {
        const char* ejes = "XYZ";
        glm::vec3 e(0);
        e[eje] = 1;
        glm::mat4 cambio(1.0f);

        cout << fixed << setprecision(3);
        if (modo == TRASLADAR) {
            float d = 0.25f * signo;
            o->posicion[eje] += d;
            cambio = glm::translate(glm::mat4(1.0f), e * d);
            cout << "\nT(" << ejes[eje] << ", " << d << " m): suma " << d << " a la columna 4" << endl;
        } else if (modo == ROTAR) {
            float g = 15.0f * signo;
            o->rotacion[eje] += g;
            cambio = glm::rotate(glm::mat4(1.0f), glm::radians(g), e);
            cout << "\nR" << ejes[eje] << "(" << g << " grados): cos=" << cos(glm::radians(g)) << " sen=" << sin(glm::radians(g)) << endl;
        } else {
            float f = signo > 0 ? 1.1f : 1.0f / 1.1f;
            o->escala[eje] *= f;
            cambio[eje][eje] = f;
            cout << "\nS(" << ejes[eje] << ", factor " << f << ")" << endl;
        }
        imprimir("matriz aplicada", cambio);
        imprimir("M nueva = T*Ry*Rx*Rz*S", o->getModelo());
    }

    void dibujar(Lineas& lin, Objeto* o) {
        glm::vec3 c = o->posicion;
        glm::mat4 M = o->getModelo();
        for (int k = 0; k < 3; k++) {
            glm::vec3 col(0.25f);
            col[k] = (k == eje) ? 1.0f : 0.6f;
            // en rotacion se dibujan los ejes locales del objeto
            glm::vec3 dir(0);
            dir[k] = 1;
            if (modo == ROTAR) dir = glm::normalize(glm::vec3(M * glm::vec4(dir, 0)));
            lin.linea(c, c + dir * 1.5f, col);
        }
    }

    // normales de cada vertice transformadas con la inversa transpuesta
    void dibujarNormales(Lineas& lin, Objeto* o) {
        glm::mat4 M = o->getModelo();
        glm::mat3 N = glm::mat3(glm::transpose(glm::inverse(M)));
        // en mallas grandes solo los primeros 3000 vertices
        for (size_t i = 0; i < o->malla->posiciones.size() && i < 3000; i++) {
            glm::vec3 p = glm::vec3(M * glm::vec4(o->malla->posiciones[i], 1));
            glm::vec3 n = glm::normalize(N * o->malla->normales[i]);
            lin.linea(p, p + n * 0.15f, glm::vec3(0.2f, 0.9f, 1.0f));
        }
        // tangente de cada triangulo (magenta): la direccion en la que crece la coordenada u de la textura.
        // De e1 = du1*T + dv1*B y e2 = du2*T + dv2*B se despeja T = (e1*dv2 - e2*dv1) / (du1*dv2 - du2*dv1)
        const Malla* m = o->malla;
        for (size_t i = 0; i + 2 < m->indices.size() && i < 3000; i += 3) {
            unsigned int a = m->indices[i], b = m->indices[i + 1], d = m->indices[i + 2];
            glm::vec3 e1 = m->posiciones[b] - m->posiciones[a], e2 = m->posiciones[d] - m->posiciones[a];
            glm::vec2 t1 = m->uvs[b] - m->uvs[a], t2 = m->uvs[d] - m->uvs[a];
            float det = t1.x * t2.y - t2.x * t1.y;
            if (fabs(det) < 1e-8f) continue;
            glm::vec3 T = glm::normalize(glm::mat3(M) * ((e1 * t2.y - e2 * t1.y) / det));
            glm::vec3 centro = glm::vec3(M * glm::vec4((m->posiciones[a] + m->posiciones[b] + m->posiciones[d]) / 3.0f, 1));
            lin.linea(centro, centro + T * 0.2f, glm::vec3(1.0f, 0.2f, 0.9f));
        }
    }
};

#endif

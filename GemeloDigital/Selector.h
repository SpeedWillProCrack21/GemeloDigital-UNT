#ifndef SELECTOR_H
#define SELECTOR_H

#include "Malla.h"
#include <glm/gtc/matrix_transform.hpp>
#include <iostream>
#include <iomanip>
using namespace std;

struct Rayo {
    glm::vec3 origen;
    glm::vec3 dir;
};

struct Impacto {
    bool hay;
    float t;
    int triangulo;
    glm::vec3 punto;
    int indice;    // posicion en la lista que se probo
};

class Selector {
public:
    Rayo ultimoRayo;
    bool hayRayo;

    Selector() { hayRayo = false; }

    // ventana -> NDC -> clip -> (P*V)^-1 -> mundo
    Rayo desdeClic(double xv, double yv, int ancho, int alto, const glm::mat4& V, const glm::mat4& P, bool mostrar) {
        // y de la ventana crece hacia abajo, en NDC hacia arriba
        float xn = 2.0f * xv / ancho - 1.0f;
        float yn = 1.0f - 2.0f * yv / alto;

        glm::mat4 inv = glm::inverse(P * V);
        glm::vec4 cerca = inv * glm::vec4(xn, yn, -1.0f, 1.0f);
        glm::vec4 lejos = inv * glm::vec4(xn, yn, 1.0f, 1.0f);
        cerca /= cerca.w;
        lejos /= lejos.w;

        Rayo r;
        r.origen = glm::vec3(cerca);
        r.dir = glm::normalize(glm::vec3(lejos - cerca));

        if (mostrar) {
            cout << fixed << setprecision(3);
            cout << "\n--- Ray casting ---" << endl;
            cout << "ventana (" << xv << ", " << yv << ")  ->  NDC (" << xn << ", " << yn << ")" << endl;
            cout << "plano cercano en mundo: (" << cerca.x << ", " << cerca.y << ", " << cerca.z << ")" << endl;
            cout << "plano lejano  en mundo: (" << lejos.x << ", " << lejos.y << ", " << lejos.z << ")" << endl;
            cout << "rayo: o + t*d,  d = (" << r.dir.x << ", " << r.dir.y << ", " << r.dir.z << ")" << endl;
        }
        ultimoRayo = r;
        hayRayo = true;
        return r;
    }

    // Moller-Trumbore: resuelve o + t d = (1-u-v) a + u b + v c
    bool triangulo(const Rayo& r, glm::vec3 a, glm::vec3 b, glm::vec3 c, float& t) {
        glm::vec3 e1 = b - a, e2 = c - a;
        glm::vec3 p = glm::cross(r.dir, e2);
        float det = glm::dot(e1, p);
        if (fabs(det) < 1e-7f) return false;   // rayo paralelo al triangulo

        float invDet = 1.0f / det;
        glm::vec3 s = r.origen - a;
        float u = glm::dot(s, p) * invDet;
        if (u < 0 || u > 1) return false;

        glm::vec3 q = glm::cross(s, e1);
        float v = glm::dot(r.dir, q) * invDet;
        if (v < 0 || u + v > 1) return false;

        t = glm::dot(e2, q) * invDet;
        return t > 1e-4f;
    }

    // Prueba rapida contra la caja envolvente (metodo de las losas): se cortan los
    // intervalos de t en que el rayo esta entre cada par de planos. Descarta casi
    // todos los objetos sin tocar sus triangulos.
    bool caja(const Rayo& r, glm::vec3 mn, glm::vec3 mx, float tMax) {
        float t0 = 0, t1 = tMax;
        for (int k = 0; k < 3; k++) {
            float inv = 1.0f / r.dir[k];
            float a = (mn[k] - r.origen[k]) * inv, b = (mx[k] - r.origen[k]) * inv;
            if (a > b) swap(a, b);
            t0 = max(t0, a);
            t1 = min(t1, b);
            if (t0 > t1) return false;
        }
        return true;
    }

    // el rayo se lleva al espacio local con M^-1 (asi la malla no se transforma)
    // yCorte: se ignora lo que esta mas arriba (cuando se mira sin techo)
    bool probarMalla(const Rayo& rMundo, const glm::mat4& M, Malla* malla, float& tMin, int& tri, float yCorte = 1e9f) {
        glm::mat4 Minv = glm::inverse(M);
        Rayo r;
        r.origen = glm::vec3(Minv * glm::vec4(rMundo.origen, 1.0f));
        r.dir = glm::vec3(Minv * glm::vec4(rMundo.dir, 0.0f));   // sin normalizar: t vale igual en mundo

        bool golpe = false;
        for (size_t i = 0; i + 2 < malla->indices.size(); i += 3) {
            float t;
            glm::vec3 a = malla->posiciones[malla->indices[i]];
            glm::vec3 b = malla->posiciones[malla->indices[i + 1]];
            glm::vec3 c = malla->posiciones[malla->indices[i + 2]];
            if (triangulo(r, a, b, c, t) && t < tMin && rMundo.origen.y + rMundo.dir.y * t <= yCorte) {
                tMin = t;
                tri = i / 3;
                golpe = true;
            }
        }
        return golpe;
    }
};

#endif

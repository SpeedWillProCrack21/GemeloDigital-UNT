#ifndef PARTICULAS_H
#define PARTICULAS_H

#include "Shader.h"
#include <vector>
#include <algorithm>
#include <cstdlib>

enum TipoParticula { FUEGO = 0, HUMO = 1, POLVO = 2 };

struct Particula {
    glm::vec3 pos, vel;
    float vida, vidaMax;
    float tam, giro, semilla;
    int tipo;
};

// Particulas simuladas en CPU y dibujadas con instancing: un solo cuadrado que
// la tarjeta repite por cada particula, siempre de cara a la camara (billboard).
class Particulas {
private:
    GLuint vao, vboCuadro, vboInst;
    vector<Particula> lista;
    vector<float> datos;        // por instancia: x y z tam | edad giro semilla tipo
    float techo;

    float azar() { return rand() / (float)RAND_MAX; }
    float azar(float a, float b) { return a + (b - a) * azar(); }

    void agregar(int tipo, glm::vec3 p, glm::vec3 v, float vida, float tam) {
        if (lista.size() >= MAXIMO) return;
        Particula q = { p, v, 0, vida, tam, azar(0, 6.28f), azar(), tipo };
        lista.push_back(q);
    }

public:
    const size_t MAXIMO = 4000;

    void iniciar(float alturaTecho) {
        techo = alturaTecho;
        float cuadro[] = { -0.5f, -0.5f, 0.5f, -0.5f, -0.5f, 0.5f, 0.5f, 0.5f };
        glGenVertexArrays(1, &vao);
        glGenBuffers(1, &vboCuadro);
        glGenBuffers(1, &vboInst);
        glBindVertexArray(vao);

        glBindBuffer(GL_ARRAY_BUFFER, vboCuadro);
        glBufferData(GL_ARRAY_BUFFER, sizeof(cuadro), cuadro, GL_STATIC_DRAW);
        glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 0, (void*)0);
        glEnableVertexAttribArray(0);

        glBindBuffer(GL_ARRAY_BUFFER, vboInst);
        glVertexAttribPointer(1, 4, GL_FLOAT, GL_FALSE, 8 * sizeof(float), (void*)0);
        glEnableVertexAttribArray(1);
        glVertexAttribPointer(2, 4, GL_FLOAT, GL_FALSE, 8 * sizeof(float), (void*)(4 * sizeof(float)));
        glEnableVertexAttribArray(2);
        // divisor 1: estos atributos avanzan una vez por instancia, no por vertice
        glVertexAttribDivisor(1, 1);
        glVertexAttribDivisor(2, 1);
        glBindVertexArray(0);
    }

    void liberar() {
        glDeleteVertexArrays(1, &vao);
        glDeleteBuffers(1, &vboCuadro);
        glDeleteBuffers(1, &vboInst);
    }

    void limpiar() { lista.clear(); }
    int cantidad() { return lista.size(); }

    // cantidad proporcional al area que arde
    void emitirFuego(glm::vec3 centro, float radio, float dt) {
        float porSeg = 60.0f * radio * radio + 40.0f;
        int n = (int)(porSeg * dt + azar());
        for (int i = 0; i < n; i++) {
            float a = azar(0, 6.28f), r = radio * sqrt(azar());
            glm::vec3 p = centro + glm::vec3(cos(a) * r, 0.05f, sin(a) * r);
            agregar(FUEGO, p, glm::vec3(azar(-0.15f, 0.15f), azar(1.0f, 2.2f), azar(-0.15f, 0.15f)), azar(0.5f, 1.1f), azar(0.5f, 0.9f));
        }
        n = (int)((10.0f * radio + 6.0f) * dt + azar());
        for (int i = 0; i < n; i++) {
            float a = azar(0, 6.28f), r = radio * sqrt(azar());
            glm::vec3 p = centro + glm::vec3(cos(a) * r, azar(0.8f, 1.4f), sin(a) * r);
            agregar(HUMO, p, glm::vec3(azar(-0.2f, 0.2f), azar(0.7f, 1.2f), azar(-0.2f, 0.2f)), azar(5.0f, 9.0f), azar(0.8f, 1.3f));
        }
    }

    void emitirPolvo(glm::vec3 centro, float radio, int n) {
        for (int i = 0; i < n; i++) {
            glm::vec3 p = centro + glm::vec3(azar(-radio, radio), azar(0.2f, techo), azar(-radio, radio));
            agregar(POLVO, p, glm::vec3(azar(-0.3f, 0.3f), azar(-0.5f, 0.1f), azar(-0.3f, 0.3f)), azar(2.5f, 5.0f), azar(0.6f, 1.2f));
        }
    }

    void actualizar(float dt) {
        for (size_t i = 0; i < lista.size();) {
            Particula& p = lista[i];
            p.vida += dt;
            if (p.vida >= p.vidaMax) {
                lista[i] = lista.back();
                lista.pop_back();
                continue;
            }
            if (p.tipo == FUEGO) {
                p.vel.y += 1.5f * dt;                 // el aire caliente acelera hacia arriba
                p.tam *= 1.0f - 0.5f * dt;
            } else if (p.tipo == HUMO) {
                p.tam += 0.35f * dt;
                // al llegar al techo deja de subir y se reparte hacia los lados
                if (p.pos.y > techo - 0.35f) {
                    p.vel.y *= 1.0f - 6.0f * dt;
                    p.vel.x += (p.semilla - 0.5f) * 1.2f * dt;
                    p.vel.z += (fmod(p.semilla * 7.0f, 1.0f) - 0.5f) * 1.2f * dt;
                }
            } else {
                p.vel.y -= 0.3f * dt;
                p.tam += 0.2f * dt;
            }
            p.pos += p.vel * dt;
            if (p.pos.y > techo) p.pos.y = techo;
            if (p.pos.y < 0.05f) { p.pos.y = 0.05f; p.vel.y = 0; }
            p.giro += (p.semilla - 0.5f) * dt;
            i++;
        }
    }

    void dibujar(Shader& sh, const glm::mat4& V, const glm::mat4& P, glm::vec3 camara, float tiempo, float luzAmbiente) {
        if (lista.empty()) return;

        // el humo usa transparencia normal: hay que dibujar primero lo mas lejano
        sort(lista.begin(), lista.end(), [&](const Particula& a, const Particula& b) {
            glm::vec3 da = a.pos - camara, db = b.pos - camara;
            return glm::dot(da, da) > glm::dot(db, db);
        });

        sh.usar();
        sh.setMat4("vista", V);
        sh.setMat4("proyeccion", P);
        sh.setFloat("tiempo", tiempo);
        sh.setFloat("luzAmbiente", luzAmbiente);

        glBindVertexArray(vao);
        glEnable(GL_BLEND);
        glDepthMask(GL_FALSE);     // se comparan con la profundidad pero no la escriben

        for (int pasada = 0; pasada < 2; pasada++) {
            datos.clear();
            for (Particula& p : lista) {
                bool fuego = p.tipo == FUEGO;
                if ((pasada == 1) != fuego) continue;
                float d[8] = { p.pos.x, p.pos.y, p.pos.z, p.tam, p.vida / p.vidaMax, p.giro, p.semilla, (float)p.tipo };
                datos.insert(datos.end(), d, d + 8);
            }
            if (datos.empty()) continue;
            // humo: mezcla alfa; fuego: aditiva (la luz se suma)
            if (pasada == 0) glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
            else glBlendFunc(GL_SRC_ALPHA, GL_ONE);
            glBindBuffer(GL_ARRAY_BUFFER, vboInst);
            glBufferData(GL_ARRAY_BUFFER, datos.size() * sizeof(float), datos.data(), GL_STREAM_DRAW);
            glDrawArraysInstanced(GL_TRIANGLE_STRIP, 0, 4, datos.size() / 8);
        }

        glDepthMask(GL_TRUE);
        glDisable(GL_BLEND);
        glBindVertexArray(0);
    }
};

#endif

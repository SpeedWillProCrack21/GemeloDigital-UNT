#ifndef LINEAS_H
#define LINEAS_H

#include <glad/gl.h>
#include <glm/glm.hpp>
#include <vector>
using namespace std;

// Lineas de depuracion: rutas, rayo, frustum, normales, gizmo.
// Se llenan cada cuadro y se dibujan de una vez.
class Lineas {
private:
    GLuint vao, vbo;
    vector<float> datos;   // x y z r g b

public:
    void iniciar() {
        glGenVertexArrays(1, &vao);
        glGenBuffers(1, &vbo);
        glBindVertexArray(vao);
        glBindBuffer(GL_ARRAY_BUFFER, vbo);
        glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, 6 * sizeof(float), (void*)0);
        glEnableVertexAttribArray(0);
        glVertexAttribPointer(1, 3, GL_FLOAT, GL_FALSE, 6 * sizeof(float), (void*)(3 * sizeof(float)));
        glEnableVertexAttribArray(1);
        glBindVertexArray(0);
    }

    void liberar() {
        glDeleteVertexArrays(1, &vao);
        glDeleteBuffers(1, &vbo);
    }

    void limpiar() { datos.clear(); }

    void linea(glm::vec3 a, glm::vec3 b, glm::vec3 c) {
        float v[12] = { a.x, a.y, a.z, c.r, c.g, c.b, b.x, b.y, b.z, c.r, c.g, c.b };
        datos.insert(datos.end(), v, v + 12);
    }

    void cuadrado(glm::vec3 centro, float lado, glm::vec3 c) {
        float h = lado / 2;
        glm::vec3 p1 = centro + glm::vec3(-h, 0, -h), p2 = centro + glm::vec3(h, 0, -h);
        glm::vec3 p3 = centro + glm::vec3(h, 0, h), p4 = centro + glm::vec3(-h, 0, h);
        linea(p1, p2, c); linea(p2, p3, c); linea(p3, p4, c); linea(p4, p1, c);
    }

    void circulo(glm::vec3 centro, float r, glm::vec3 c) {
        const int N = 32;
        for (int i = 0; i < N; i++) {
            float a1 = 6.2832f * i / N, a2 = 6.2832f * (i + 1) / N;
            linea(centro + r * glm::vec3(cos(a1), 0, sin(a1)), centro + r * glm::vec3(cos(a2), 0, sin(a2)), c);
        }
    }

    void dibujar() {
        if (datos.empty()) return;
        glBindVertexArray(vao);
        glBindBuffer(GL_ARRAY_BUFFER, vbo);
        glBufferData(GL_ARRAY_BUFFER, datos.size() * sizeof(float), datos.data(), GL_DYNAMIC_DRAW);
        glDrawArrays(GL_LINES, 0, datos.size() / 6);
        glBindVertexArray(0);
    }
};

#endif

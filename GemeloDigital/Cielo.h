#ifndef CIELO_H
#define CIELO_H

#include "Shader.h"

// Cielo nublado de Trujillo: un triangulo que cubre la pantalla y, por cada pixel, la direccion en la que se
// mira (con la inversa de proyeccion * vista sin traslacion). Se dibuja primero y no escribe profundidad.
class Cielo {
private:
    Shader shader;
    GLuint vao;

public:
    Cielo() { vao = 0; }

    bool iniciar() {
        glGenVertexArrays(1, &vao);
        return shader.cargar("shaders/cielo.vert", "shaders/cielo.frag");
    }

    void dibujar(const glm::mat4& vista, const glm::mat4& proyeccion, float luz) {
        glm::mat4 sinTraslado = glm::mat4(glm::mat3(vista));
        shader.usar();
        shader.setMat4("inversa", glm::inverse(proyeccion * sinTraslado));
        shader.setFloat("luz", luz);
        glDisable(GL_DEPTH_TEST);
        glBindVertexArray(vao);
        glDrawArrays(GL_TRIANGLES, 0, 3);
        glBindVertexArray(0);
        glEnable(GL_DEPTH_TEST);
    }

    void liberar() {
        if (vao) glDeleteVertexArrays(1, &vao);
        vao = 0;
    }
};

#endif

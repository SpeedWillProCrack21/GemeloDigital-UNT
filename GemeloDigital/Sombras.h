#ifndef SOMBRAS_H
#define SOMBRAS_H

#include "Shader.h"
#include <glm/gtc/matrix_transform.hpp>

// Shadow mapping: se dibuja la escena desde la luz guardando solo la profundidad;
// luego cada fragmento compara su profundidad vista desde la luz con la guardada.
class Sombras {
private:
    GLuint fbo, textura;
    int tam;

public:
    glm::mat4 matrizLuz;

    void iniciar(int tam = 4096) {
        this->tam = tam;
        glGenTextures(1, &textura);
        glBindTexture(GL_TEXTURE_2D, textura);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_DEPTH_COMPONENT24, tam, tam, 0, GL_DEPTH_COMPONENT, GL_FLOAT, NULL);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_BORDER);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_BORDER);
        float borde[] = { 1, 1, 1, 1 };
        glTexParameterfv(GL_TEXTURE_2D, GL_TEXTURE_BORDER_COLOR, borde);
        // la comparacion la hace la tarjeta al muestrear (sampler2DShadow)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_COMPARE_MODE, GL_COMPARE_REF_TO_TEXTURE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_COMPARE_FUNC, GL_LEQUAL);

        glGenFramebuffers(1, &fbo);
        glBindFramebuffer(GL_FRAMEBUFFER, fbo);
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_TEXTURE_2D, textura, 0);
        glDrawBuffer(GL_NONE);
        glReadBuffer(GL_NONE);
        if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE)
            cout << "El framebuffer de sombras no esta completo" << endl;
        glBindFramebuffer(GL_FRAMEBUFFER, 0);
    }

    void liberar() {
        glDeleteFramebuffers(1, &fbo);
        glDeleteTextures(1, &textura);
    }

    // La luz direccional usa proyeccion ortografica. El volumen se ajusta a la
    // caja de la escena pasando sus 8 esquinas al espacio de la luz.
    void ajustar(glm::vec3 direccion, glm::vec3 mn, glm::vec3 mx) {
        glm::vec3 centro = (mn + mx) * 0.5f;
        glm::vec3 d = glm::normalize(direccion);
        glm::vec3 arriba = fabs(d.y) > 0.99f ? glm::vec3(0, 0, -1) : glm::vec3(0, 1, 0);
        glm::mat4 V = glm::lookAt(centro - d * 100.0f, centro, arriba);

        glm::vec3 a(1e9f), b(-1e9f);
        for (int i = 0; i < 8; i++) {
            glm::vec3 c((i & 1) ? mx.x : mn.x, (i & 2) ? mx.y : mn.y, (i & 4) ? mx.z : mn.z);
            glm::vec3 p = glm::vec3(V * glm::vec4(c, 1.0f));
            a = glm::min(a, p);
            b = glm::max(b, p);
        }
        glm::mat4 P = glm::ortho(a.x, b.x, a.y, b.y, -b.z - 1.0f, -a.z + 1.0f);
        matrizLuz = P * V;
    }

    void empezar(Shader& sh, float corteY) {
        glViewport(0, 0, tam, tam);
        glBindFramebuffer(GL_FRAMEBUFFER, fbo);
        glClear(GL_DEPTH_BUFFER_BIT);
        sh.usar();
        sh.setMat4("matrizLuz", matrizLuz);
        sh.setInt("conHuesos", 0);
        sh.setFloat("corteY", corteY);
    }

    void terminar(int ancho, int alto) {
        glBindFramebuffer(GL_FRAMEBUFFER, 0);
        glViewport(0, 0, ancho, alto);
    }

    void enlazar(Shader& sh) {
        glActiveTexture(GL_TEXTURE4);
        glBindTexture(GL_TEXTURE_2D, textura);
        sh.setInt("mapaSombra", 4);
        sh.setMat4("matrizLuz", matrizLuz);
    }
};

#endif

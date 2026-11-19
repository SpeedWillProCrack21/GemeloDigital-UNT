#ifndef OBJETO_H
#define OBJETO_H

#include "Malla.h"
#include "Material.h"
#include <glm/gtc/matrix_transform.hpp>

class Objeto {
private:
    // matrices y caja guardadas: solo se recalculan si el objeto se movio (gizmo) o cambio su base
    glm::vec3 cPos, cRot, cEsc;
    glm::mat4 cBase, cM;
    glm::mat3 cN;
    glm::vec3 cMin, cMax;
    bool hayCache;

    void actualizar() {
        if (hayCache && cPos == posicion && cRot == rotacion && cEsc == escala && cBase == base) return;
        glm::mat4 M(1.0f);
        M = glm::translate(M, posicion);
        M = glm::rotate(M, glm::radians(rotacion.y), glm::vec3(0, 1, 0));
        M = glm::rotate(M, glm::radians(rotacion.x), glm::vec3(1, 0, 0));
        M = glm::rotate(M, glm::radians(rotacion.z), glm::vec3(0, 0, 1));
        M = glm::scale(M, escala);
        cM = M * base;
        cN = glm::mat3(glm::transpose(glm::inverse(cM)));
        cMin = glm::vec3(1e9f);
        cMax = glm::vec3(-1e9f);
        for (int i = 0; i < 8; i++) {
            glm::vec3 c((i & 1) ? malla->cajaMax.x : malla->cajaMin.x,
                        (i & 2) ? malla->cajaMax.y : malla->cajaMin.y,
                        (i & 4) ? malla->cajaMax.z : malla->cajaMin.z);
            glm::vec3 p = glm::vec3(cM * glm::vec4(c, 1.0f));
            cMin = glm::min(cMin, p);
            cMax = glm::max(cMax, p);
        }
        cPos = posicion;
        cRot = rotacion;
        cEsc = escala;
        cBase = base;
        hayCache = true;
    }

public:
    string nombre;
    Malla* malla;
    Material* material;
    glm::vec3 posicion;
    glm::vec3 rotacion;   // grados en x, y, z
    glm::vec3 escala;
    glm::mat4 base;       // transformacion que trae del archivo (jerarquia de nodos ya acumulada)
    bool visible;
    bool obstaculo;       // cuenta para la navegacion
    bool techo;           // se oculta al mirar desde arriba y no proyecta sombra

    Objeto(string nombre, Malla* malla, Material* material, glm::vec3 pos, glm::vec3 esc) {
        this->nombre = nombre;
        this->malla = malla;
        this->material = material;
        posicion = pos;
        escala = esc;
        rotacion = glm::vec3(0.0f);
        base = glm::mat4(1.0f);
        visible = true;
        obstaculo = true;
        techo = false;
        hayCache = false;
    }

    // M = T * Ry * Rx * Rz * S * base
    glm::mat4 getModelo() {
        actualizar();
        return cM;
    }

    // caja envolvente alineada a los ejes, en mundo (a partir de las 8 esquinas de la caja local)
    void cajaMundo(glm::vec3& mn, glm::vec3& mx) {
        actualizar();
        mn = cMin;
        mx = cMax;
    }

    void dibujar(Shader& sh, bool conMaterial = true) {
        if (!visible) return;
        actualizar();
        sh.setMat4("modelo", cM);
        if (conMaterial) {
            sh.setMat3("matNormal", cN);
            material->aplicar(sh);
        }
        malla->dibujar();
    }
};

#endif

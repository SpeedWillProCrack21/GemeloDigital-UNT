#ifndef MATERIAL_H
#define MATERIAL_H

#include "Shader.h"

class Material {
public:
    string nombre;
    glm::vec3 color;
    float brillo;        // exponente de Blinn-Phong
    float especular;     // cuanto brilla (0 mate, 1 pulido)
    float emisivo;
    GLuint texColor, texNormal, texRugosidad, texEmisiva;
    GLuint texPiso;      // solo con triplanar: textura para las caras que miran hacia arriba
    float triplanar;     // metros que cubre la textura; 0 = usa las UV de la malla
    float opacidad;      // 1 opaco; menos de 1 va en la pasada transparente (vidrios)
    float reflejo;       // F0 de Fresnel: cuanto refleja mirando de frente (0 = no se traza reflejo)
    glm::vec3 colorMedio;   // color aproximado de la textura, para los reflejos (negativo: no se sabe)

    Material(string nombre = "", glm::vec3 color = glm::vec3(0.8f)) {
        this->nombre = nombre;
        this->color = color;
        brillo = 24.0f;
        especular = 0.25f;
        emisivo = 0.0f;
        texColor = texNormal = texRugosidad = texEmisiva = texPiso = 0;
        triplanar = 0.0f;
        opacidad = 1.0f;
        reflejo = 0.0f;
        colorMedio = glm::vec3(-1.0f);
    }

    bool transparente() { return opacidad < 0.999f; }

    void enlazar(GLenum unidad, GLuint tex) {
        glActiveTexture(unidad);
        glBindTexture(GL_TEXTURE_2D, tex);
    }

    void aplicar(Shader& sh) {
        sh.setVec3("material.color", color);
        sh.setFloat("material.brillo", brillo);
        sh.setFloat("material.especular", especular);
        sh.setFloat("material.emisivo", emisivo);
        sh.setFloat("material.triplanar", triplanar);
        sh.setFloat("material.opacidad", opacidad);
        sh.setFloat("material.reflejo", reflejo);
        sh.setInt("material.usaColor", texColor != 0);
        sh.setInt("material.usaNormal", texNormal != 0);
        sh.setInt("material.usaRugosidad", texRugosidad != 0);
        sh.setInt("material.usaEmisiva", texEmisiva != 0);
        enlazar(GL_TEXTURE0, texColor);
        enlazar(GL_TEXTURE1, texNormal);
        enlazar(GL_TEXTURE2, texRugosidad);
        enlazar(GL_TEXTURE3, texEmisiva);
        sh.setInt("material.usaPiso", texPiso != 0);
        enlazar(GL_TEXTURE5, texPiso);
    }
};

#endif

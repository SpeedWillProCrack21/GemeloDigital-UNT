#ifndef MALLA_H
#define MALLA_H

#include <glad/gl.h>
#include <glm/glm.hpp>
#include <vector>
using namespace std;

struct Vertice {
    glm::vec3 pos;
    glm::vec3 normal;
    glm::vec2 uv;
};

// hasta 4 huesos por vertice (solo en mallas con esqueleto)
struct PesoHueso {
    int hueso[4];
    float peso[4];
};

class Malla {
private:
    GLuint vao, vbo, ebo, vboHuesos;
    int numIndices;

public:
    // copia en CPU para ray casting, inspeccion y navegacion
    vector<glm::vec3> posiciones;
    vector<glm::vec3> normales;
    vector<glm::vec2> uvs;
    vector<unsigned int> indices;
    glm::vec3 cajaMin, cajaMax;   // caja envolvente en coordenadas locales

    Malla(const vector<Vertice>& vertices, const vector<unsigned int>& indices, const vector<PesoHueso>* pesos = NULL) {
        numIndices = indices.size();
        this->indices = indices;
        cajaMin = glm::vec3(1e9f);
        cajaMax = glm::vec3(-1e9f);
        for (const Vertice& v : vertices) {
            posiciones.push_back(v.pos);
            normales.push_back(v.normal);
            uvs.push_back(v.uv);
            cajaMin = glm::min(cajaMin, v.pos);
            cajaMax = glm::max(cajaMax, v.pos);
        }

        glGenVertexArrays(1, &vao);
        glGenBuffers(1, &vbo);
        glGenBuffers(1, &ebo);
        vboHuesos = 0;

        glBindVertexArray(vao);
        glBindBuffer(GL_ARRAY_BUFFER, vbo);
        glBufferData(GL_ARRAY_BUFFER, vertices.size() * sizeof(Vertice), vertices.data(), GL_STATIC_DRAW);
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, ebo);
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, indices.size() * sizeof(unsigned int), indices.data(), GL_STATIC_DRAW);

        glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, sizeof(Vertice), (void*)0);
        glEnableVertexAttribArray(0);
        glVertexAttribPointer(1, 3, GL_FLOAT, GL_FALSE, sizeof(Vertice), (void*)offsetof(Vertice, normal));
        glEnableVertexAttribArray(1);
        glVertexAttribPointer(2, 2, GL_FLOAT, GL_FALSE, sizeof(Vertice), (void*)offsetof(Vertice, uv));
        glEnableVertexAttribArray(2);

        if (pesos) {
            glGenBuffers(1, &vboHuesos);
            glBindBuffer(GL_ARRAY_BUFFER, vboHuesos);
            glBufferData(GL_ARRAY_BUFFER, pesos->size() * sizeof(PesoHueso), pesos->data(), GL_STATIC_DRAW);
            // los indices de hueso son enteros: glVertexAttribIPointer
            glVertexAttribIPointer(3, 4, GL_INT, sizeof(PesoHueso), (void*)0);
            glEnableVertexAttribArray(3);
            glVertexAttribPointer(4, 4, GL_FLOAT, GL_FALSE, sizeof(PesoHueso), (void*)offsetof(PesoHueso, peso));
            glEnableVertexAttribArray(4);
        }
        glBindVertexArray(0);
    }

    ~Malla() {
        glDeleteVertexArrays(1, &vao);
        glDeleteBuffers(1, &vbo);
        glDeleteBuffers(1, &ebo);
        if (vboHuesos) glDeleteBuffers(1, &vboHuesos);
    }

    int numTriangulos() { return numIndices / 3; }

    void dibujar() {
        glBindVertexArray(vao);
        glDrawElements(GL_TRIANGLES, numIndices, GL_UNSIGNED_INT, 0);
        glBindVertexArray(0);
    }

    // cubo de lado 1 centrado en el origen, 4 vertices por cara para que cada cara tenga su normal
    static Malla* crearCubo() {
        float n[6][3] = { {0,0,1}, {0,0,-1}, {1,0,0}, {-1,0,0}, {0,1,0}, {0,-1,0} };
        float c[6][4][3] = {
            { {-.5f,-.5f, .5f}, { .5f,-.5f, .5f}, { .5f, .5f, .5f}, {-.5f, .5f, .5f} },
            { { .5f,-.5f,-.5f}, {-.5f,-.5f,-.5f}, {-.5f, .5f,-.5f}, { .5f, .5f,-.5f} },
            { { .5f,-.5f, .5f}, { .5f,-.5f,-.5f}, { .5f, .5f,-.5f}, { .5f, .5f, .5f} },
            { {-.5f,-.5f,-.5f}, {-.5f,-.5f, .5f}, {-.5f, .5f, .5f}, {-.5f, .5f,-.5f} },
            { {-.5f, .5f, .5f}, { .5f, .5f, .5f}, { .5f, .5f,-.5f}, {-.5f, .5f,-.5f} },
            { {-.5f,-.5f,-.5f}, { .5f,-.5f,-.5f}, { .5f,-.5f, .5f}, {-.5f,-.5f, .5f} }
        };
        float uv[4][2] = { {0,0}, {1,0}, {1,1}, {0,1} };

        vector<Vertice> v;
        vector<unsigned int> idx;
        for (int cara = 0; cara < 6; cara++) {
            for (int k = 0; k < 4; k++) {
                Vertice ve;
                ve.pos = glm::vec3(c[cara][k][0], c[cara][k][1], c[cara][k][2]);
                ve.normal = glm::vec3(n[cara][0], n[cara][1], n[cara][2]);
                ve.uv = glm::vec2(uv[k][0], uv[k][1]);
                v.push_back(ve);
            }
            unsigned int b = cara * 4;
            idx.push_back(b); idx.push_back(b + 1); idx.push_back(b + 2);
            idx.push_back(b); idx.push_back(b + 2); idx.push_back(b + 3);
        }
        return new Malla(v, idx);
    }
};

#endif

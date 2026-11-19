#ifndef INSPECTOR_VERTICES_H
#define INSPECTOR_VERTICES_H

#include "Objeto.h"
#include "Camara.h"
#include <iomanip>

class InspectorVertices {
private:
    // glm guarda por columnas: m[col][fila]
    void imprimirMatriz(string nombre, const glm::mat4& m) {
        cout << nombre << " =" << endl;
        for (int f = 0; f < 4; f++) {
            cout << "  [";
            for (int c = 0; c < 4; c++)
                cout << setw(9) << m[c][f];
            cout << " ]" << endl;
        }
    }

    void imprimirVec(string nombre, const glm::vec4& v) {
        cout << setw(10) << left << nombre << right << "("
             << setw(8) << v.x << ", " << setw(8) << v.y << ", "
             << setw(8) << v.z << ", " << setw(8) << v.w << ")" << endl;
    }

public:
    void inspeccionar(Objeto* obj, glm::vec3 local, Camara* cam, int ancho, int alto) {
        glm::mat4 M = obj->getModelo();
        glm::mat4 V = cam->getVista();
        glm::mat4 P = cam->getProyeccion((float)ancho / alto);

        glm::vec4 pLocal(local, 1.0f);
        glm::vec4 pMundo = M * pLocal;
        glm::vec4 pVista = V * pMundo;
        glm::vec4 pClip = P * pVista;
        glm::vec4 pNdc = pClip / pClip.w;

        // viewport: x_v = (x_ndc + 1) * ancho/2,  y_v = (y_ndc + 1) * alto/2,  z_v = (z_ndc + 1)/2
        glm::vec4 pVentana((pNdc.x + 1) * ancho / 2.0f, (pNdc.y + 1) * alto / 2.0f, (pNdc.z + 1) / 2.0f, 1.0f);

        bool dentro = fabs(pNdc.x) <= 1 && fabs(pNdc.y) <= 1 && fabs(pNdc.z) <= 1;

        cout << fixed << setprecision(3);
        cout << "\n===== Inspector: " << obj->nombre << " (" << obj->material->nombre << ")" << " | camara " << cam->nombre
             << (cam->ortografica ? " (orto)" : " (persp)") << " =====" << endl;
        imprimirMatriz("M", M);
        imprimirMatriz("V", V);
        imprimirMatriz("P", P);
        imprimirVec("local", pLocal);
        imprimirVec("mundo", pMundo);
        imprimirVec("vista", pVista);
        imprimirVec("clip", pClip);
        imprimirVec("NDC", pNdc);
        imprimirVec("ventana", pVentana);
        cout << "Clipping: " << (dentro ? "dentro del volumen de vista" : "RECORTADO") << endl;
    }
};

#endif

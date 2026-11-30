#ifndef CAMPUS_H
#define CAMPUS_H

#include "Modelo.h"
#include "Camara.h"
#include "Luz.h"
#include <fstream>
#include <sstream>

// Exterior de la Ciudad Universitaria (escena 3), generado con herramientas/generar_campus.py. Se dibuja aparte
// del pabellon: tiene solo la luz del sol y no entra en la navegacion ni en el ray tracing.
class Campus {
private:
    Modelo modelo;
    vector<Objeto*> objetos;
    LuzDireccional sol;

public:
    glm::vec3 ojo, mira;     // punto de vista inicial, frente a la facultad

    Campus() : sol(glm::vec3(-0.45f, -0.75f, -0.5f), glm::vec3(1.0f, 0.95f, 0.84f), 1.0f) {
        ojo = glm::vec3(0, 40, 120);
        mira = glm::vec3(0);
    }

    bool cargar() {
        if (!modelo.cargar("recursos/campus/campus.glb", glm::mat4(1.0f), objetos, 1e9f)) return false;
        ifstream f("recursos/campus/campus_datos.txt");
        string linea, tipo;
        while (getline(f, linea)) {
            istringstream ss(linea);
            ss >> tipo;
            if (tipo == "camara") ss >> ojo.x >> ojo.y >> ojo.z >> mira.x >> mira.y >> mira.z;
        }
        for (Objeto* o : objetos) o->material->especular = 0.03f;
        cout << "Campus: " << objetos.size() << " mallas, " << modelo.triangulos << " triangulos (F8 para verlo)" << endl;
        return true;
    }

    CamaraLibre* crearCamara() {
        glm::vec3 d = glm::normalize(mira - ojo);
        CamaraLibre* c = new CamaraLibre(ojo, glm::degrees(atan2(d.x, -d.z)));
        c->configurar(glm::degrees(asin(d.y)), 35.0f, 1.0f, 3000.0f);
        c->nombre = "Campus";
        return c;
    }

    void dibujar(Shader& sh, Camara* cam, float aspecto) {
        glClearColor(0.62f, 0.74f, 0.85f, 1.0f);     // cielo
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        sh.usar();
        sh.setMat4("vista", cam->getVista());
        sh.setMat4("proyeccion", cam->getProyeccion(aspecto));
        sh.setVec3("posCamara", cam->getPosicion());
        sh.setFloat("niebla", 0.0f);
        sh.setFloat("corteY", 1e9f);
        sh.setFloat("ambiente", 0.45f);
        sh.setInt("conHuesos", 0);
        sh.setInt("trazado", 0);
        sh.setInt("sombrasTrazadas", 0);
        sh.setInt("soloProfundidad", 0);
        sh.setInt("pasadaReflejo", 0);
        sh.setInt("luzConSombra", -1);
        sh.setInt("numLuces", 1);
        sol.enviar(sh, 0);
        for (Objeto* o : objetos) o->dibujar(sh);
    }

    void liberar() {
        for (Objeto* o : objetos) {
            delete o->malla;
            delete o;
        }
        objetos.clear();
    }
};

#endif

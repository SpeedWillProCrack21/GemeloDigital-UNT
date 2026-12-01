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

    bool cargar(const string& archivo = "recursos/campus/campus.glb") {
        if (!modelo.cargar(archivo, glm::mat4(1.0f), objetos, 1e9f)) return false;
        ifstream f("recursos/campus/campus_datos.txt");
        string linea, tipo;
        while (getline(f, linea)) {
            istringstream ss(linea);
            ss >> tipo;
            if (tipo == "camara") ss >> ojo.x >> ojo.y >> ojo.z >> mira.x >> mira.y >> mira.z;
        }
        for (Objeto* o : objetos) o->material->especular = 0.03f;
        // las superficies del campus usan las mismas texturas sacadas de las fotos (o hechas a su tono)
        struct Acabado { const char *material, *textura; float metros; };
        const Acabado acabados[] = { { "Ladrillo", "ladrillo", 1.2f }, { "Campus", "tierra", 5.0f }, { "Tierra", "tierra", 7.0f },
                                     { "Cesped", "pasto", 7.0f }, { "Camino", "concreto", 3.0f }, { "Losa", "concreto", 5.0f } };
        for (const Acabado& a : acabados) {
            Material* m = modelo.buscarMaterial(a.material);
            if (!m) continue;
            m->texColor = Textura::cargar(string("recursos/texturas/") + a.textura + "_diff.jpg", true);
            string n = a.material;
            m->color = glm::vec3(n == "Losa" ? 0.45f : n == "Campus" || n == "Tierra" ? 0.6f : n == "Camino" ? 0.72f : 0.85f);
            m->triplanar = a.metros;
        }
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

    // se dibuja sobre el cielo ya pintado; la vista llega de fuera (puede traer el temblor del sismo)
    void dibujar(Shader& sh, Camara* cam, const glm::mat4& vista, const glm::mat4& proyeccion) {
        sh.usar();
        sh.setMat4("vista", vista);
        sh.setMat4("proyeccion", proyeccion);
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

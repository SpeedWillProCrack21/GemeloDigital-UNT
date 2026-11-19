#ifndef ESCENA_H
#define ESCENA_H

#include "Modelo.h"
#include "Luz.h"
#include <vector>
#include <cmath>

class Escena {
private:
    Malla* cubo;
    Modelo edificio;
    vector<Material*> propios;
    Material* matBarrera;
    float tiempo;

    Material* crearMaterial(string base, float metros) {
        Material* m = new Material(base);
        m->color = glm::vec3(1.0f);
        m->texColor = Textura::cargar("recursos/texturas/" + base + "_diff.jpg", true);
        m->texNormal = Textura::cargar("recursos/texturas/" + base + "_nor.jpg", false);
        m->texRugosidad = Textura::cargar("recursos/texturas/" + base + "_rough.jpg", false);
        m->triplanar = metros;
        propios.push_back(m);
        return m;
    }

    LuzPuntual* lampara(float x, float z, float inten) {
        LuzPuntual* l = new LuzPuntual(glm::vec3(x, 2.3f, z), glm::vec3(1.0f, 0.96f, 0.9f), inten);
        luces.push_back(l);
        return l;
    }

    void emergencia(float x, float z) {
        LuzPuntual* l = new LuzPuntual(glm::vec3(x, 2.2f, z), glm::vec3(1.0f, 0.12f, 0.06f), 1.5f);
        l->deEmergencia = true;
        l->encendida = false;
        luces.push_back(l);
    }

public:
    const float ALTURA_TECHO = 2.05f;

    vector<Objeto*> objetos;
    vector<Luz*> luces;
    LuzDireccional* cenital;      // luz general desde arriba, la que proyecta sombras
    glm::vec3 limMin, limMax;
    bool apagon;

    Escena() {
        cubo = NULL;
        apagon = false;
        tiempo = 0;
    }

    Malla* getCubo() { return cubo; }

    bool construir() {
        cubo = Malla::crearCubo();

        // el modelo viene al doble de tamanio: 0.5 lo deja en metros
        glm::mat4 raiz = glm::scale(glm::mat4(1.0f), glm::vec3(0.5f));
        if (!edificio.cargar("recursos/edificio/scene.gltf", raiz, objetos, ALTURA_TECHO)) return false;
        cout << "Edificio: " << objetos.size() << " piezas, " << edificio.triangulos << " triangulos" << endl;

        limMin = glm::vec3(1e9f);
        limMax = glm::vec3(-1e9f);
        for (Objeto* o : objetos) {
            glm::vec3 mn, mx;
            o->cajaMundo(mn, mx);
            limMin = glm::min(limMin, mn);
            limMax = glm::max(limMax, mx);
        }

        // texturas de Poly Haven por proyeccion triplanar donde el modelo venia en gris liso
        Material* baldosa = crearMaterial("floor_tiles_06", 2.0f);
        Material* pared = crearMaterial("beige_wall_001", 3.0f);
        pared->texPiso = baldosa->texColor;     // en el pasillo, piso de baldosas y paredes tarrajeadas
        pared->color = glm::vec3(0.8f);
        Material* concreto = crearMaterial("concrete_floor_03", 3.0f);
        for (Objeto* o : objetos) {
            bool pasillo = o->nombre.find("Cube") == 0 || o->nombre.find("Cylinder") == 0;
            if (pasillo && (o->material->nombre == "Material.013" || o->material->nombre == "Material.231")) o->material = pared;
            else if (o->nombre.find("Estructura_suelo") == 0) o->material = concreto;
        }

        matBarrera = new Material("barrera", glm::vec3(0.8f, 0.2f, 0.15f));
        propios.push_back(matBarrera);

        cenital = new LuzDireccional(glm::vec3(0.22f, -1.0f, 0.14f), glm::vec3(1.0f, 0.97f, 0.92f), 0.55f);
        luces.push_back(cenital);

        // luminarias (x, z) en metros: laboratorios, pasillos, sala y aula
        float lam[][2] = { {-52, 0.5f}, {-44, 0.5f}, {-37.8f, 5}, {-34, 8.3f}, {-26, 8.3f}, {-18, 8.3f}, {-10, 8.3f},
                           {-3.9f, 7}, {-12.3f, 14}, {-8, 19.1f}, {-34, 17}, {-29, 22}, {-2.5f, 0}, {3, 0}, {-6, 27}, {-6, 31} };
        for (auto& l : lam) lampara(l[0], l[1], 0.45f);

        float eme[][2] = { {-53.5f, 0.8f}, {-37.8f, 8.3f}, {-12.3f, 8.3f}, {-36, 24.5f}, {-8, 31.5f} };
        for (auto& e : eme) emergencia(e[0], e[1]);
        return true;
    }

    // obstaculo que pone el usuario (bloquear ruta)
    Objeto* agregarBarrera(glm::vec3 p) {
        objetos.push_back(new Objeto("barrera", cubo, matBarrera, glm::vec3(p.x, 0.6f, p.z), glm::vec3(1.2f)));
        return objetos.back();
    }

    void agregarLampara(float x, float z, float inten = 1.0f) { lampara(x, z, inten); }
    void agregarEmergencia(float x, float z) { emergencia(x, z); }
    Material* material(const string& n) { return edificio.buscarMaterial(n); }
    vector<Material*>& materialesEdificio() { return edificio.getMateriales(); }
    Material* nuevoMaterial(string base, float metros) { return crearMaterial(base, metros); }

    void alternarApagon() {
        apagon = !apagon;
        for (Luz* l : luces) {
            if (!l->controlable) continue;
            l->encendida = l->deEmergencia ? apagon : !apagon;
        }
        cout << (apagon ? "APAGON: luces de emergencia activas" : "Luces normales") << endl;
    }

    void actualizar(float dt) {
        tiempo += dt;
        // parpadeo de las de emergencia (1 Hz)
        if (apagon)
            for (Luz* l : luces)
                if (l->deEmergencia) l->intensidad = (fmod(tiempo, 1.0f) < 0.5f) ? 1.6f : 0.7f;
    }

    void enviarLuces(Shader& sh) {
        sh.setFloat("ambiente", apagon ? 0.02f : 0.2f);
        int n = min((int)luces.size(), 24);
        sh.setInt("numLuces", n);
        sh.setInt("luzConSombra", 0);
        for (int i = 0; i < n; i++) luces[i]->enviar(sh, i);
    }

    void dibujar(Shader& sh, bool sinTecho, Objeto* seleccionado) {
        for (Objeto* o : objetos) {
            if (sinTecho && o->techo) continue;
            if (o == seleccionado) sh.setFloat("resalte", 1.0f);
            o->dibujar(sh);
            if (o == seleccionado) sh.setFloat("resalte", 0.0f);
        }
    }

    void dibujarSombra(Shader& sh) {
        for (Objeto* o : objetos)
            if (!o->techo) o->dibujar(sh, false);
    }

    void liberar() {
        for (Objeto* o : objetos) {
            if (o->malla != cubo) delete o->malla;
            delete o;
        }
        for (Luz* l : luces) delete l;
        for (Material* m : propios) delete m;
        objetos.clear();
        luces.clear();
        delete cubo;
        cubo = NULL;
    }
};

#endif

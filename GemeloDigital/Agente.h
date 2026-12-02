#ifndef AGENTE_H
#define AGENTE_H

#include "Navegacion.h"
#include "ModeloAnimado.h"
#include <glm/gtc/matrix_transform.hpp>
#include <string>

// BAJANDO: va por la escalera hacia la zona segura; EVACUADO: ya esta en ella
enum Estado { EXPLORAR, ADVERTIR, EVACUAR, AUXILIAR, ESPERAR, EVACUADO, ATRAPADO, BAJANDO };

class Agente {
public:
    int id;
    string nombre;
    glm::vec3 pos, vel, rumbo;
    Estado estado;
    float tEstado;

    vector<glm::vec3> ruta;
    size_t iRuta;
    int versionRuta;
    int salida;              // indice de la salida elegida

    float velMax;            // m/s caminando
    float prisa;             // 1 normal; en emergencia corre
    float acelMax;           // m/s^2
    bool girando;            // dando la vuelta en el sitio
    Animador* anim;
    int avatar;              // cual de los integrantes escaneados lo representa
    float radio;
    bool herido, brigadista;
    Agente* lider;           // a quien sigue un herido
    Agente* asistido;        // a quien va a ayudar el brigadista

    bool manual;             // orden directa del usuario
    glm::vec3 destinoManual;

    vector<glm::vec3> camino;   // recorrido en 3D: escalera, puerta y lugar en la zona segura
    size_t iCamino;
    float tBloqueado;           // tiempo detenido en la fila
    float tTropiezo, caida;     // cuanto camina antes de tropezar; avance de la caida (0 a 1)
    float tAyuda;               // segundos agachado levantando a un caido
    bool detenido;              // orden del usuario: quieto hasta nueva orden
    Agente* sigue;              // orden del usuario: acompanar a esta persona
    glm::vec3 marca;            // para detectar atascos: donde estaba hace un rato
    float tMarca, paso;         // reloj de la marca y segundos que le queda el paso cedido
    glm::vec3 destinoLibre = glm::vec3(0, -1000, 0);    // a donde camina para salir de entre los muebles
    bool enSilla;               // en clase, hasta que empieza la emergencia

    // metricas
    float distancia;
    int colisiones;
    float tEvacuado;
    float tEspera;

    Agente(int id, glm::vec3 p) {
        this->id = id;
        nombre = "Agente " + to_string(id);
        pos = p;
        vel = glm::vec3(0);
        rumbo = glm::vec3(0, 0, -1);
        estado = EXPLORAR;
        tEstado = 0;
        iRuta = 0;
        versionRuta = -1;
        salida = -1;
        velMax = 1.3f;
        prisa = 1.0f;
        acelMax = 3.0f;
        girando = false;
        anim = NULL;
        avatar = 0;
        radio = 0.25f;
        herido = brigadista = false;
        lider = asistido = NULL;
        manual = false;
        iCamino = 0;
        tBloqueado = 0;
        enSilla = false;
        tTropiezo = caida = tAyuda = tMarca = paso = 0;
        detenido = false;
        sigue = NULL;
        marca = p;
        distancia = 0;
        colisiones = 0;
        tEvacuado = -1;
        tEspera = 0;
    }

    void cambiarEstado(Estado e) {
        if (e == estado) return;
        estado = e;
        tEstado = 0;
    }

    const char* nombreEstado() {
        const char* n[] = { "explorar", "advertir", "evacuar", "auxiliar", "esperar", "en zona segura", "atrapado", "bajando" };
        return n[estado];
    }

    glm::vec3 colorEstado() {
        if (herido && !lider) return glm::vec3(0.9f, 0.1f, 0.6f);
        switch (estado) {
            case EXPLORAR: return glm::vec3(0.2f, 0.7f, 0.3f);
            case ADVERTIR: return glm::vec3(1.0f, 0.85f, 0.1f);
            case EVACUAR:  return glm::vec3(0.1f, 0.5f, 1.0f);
            case AUXILIAR: return glm::vec3(1.0f, 1.0f, 1.0f);
            case ESPERAR:  return glm::vec3(1.0f, 0.5f, 0.0f);
            case ATRAPADO: return glm::vec3(0.9f, 0.0f, 0.0f);
            case BAJANDO:  return glm::vec3(0.2f, 0.8f, 0.9f);
            default:       return glm::vec3(0.4f);
        }
    }

    void ponerRuta(const vector<glm::vec3>& r, int version) {
        ruta = r;
        iRuta = r.size() > 1 ? 1 : 0;
        versionRuta = version;
    }

    // true cuando ya llego al final de la ruta
    bool llego() {
        if (ruta.empty()) return true;
        while (iRuta < ruta.size() && glm::length(ruta[iRuta] - glm::vec3(pos.x, 0, pos.z)) < 0.4f)
            iRuta++;
        return iRuta >= ruta.size();
    }

    glm::vec3 siguientePunto() {
        if (iRuta < ruta.size()) return ruta[iRuta];
        return pos;
    }

    // velocidad deseada hacia el objetivo + separacion de vecinos,
    // con la aceleracion limitada: |dv| <= acelMax * dt
    void mover(float dt, glm::vec3 objetivo, float factorVel, vector<Agente*>& otros, Navegacion& nav) {
        glm::vec3 hacia = objetivo - pos;
        hacia.y = 0;
        float d = glm::length(hacia);

        // si el destino queda a la espalda, primero gira en el sitio (180 grados por segundo)
        girando = false;
        if (d > 0.5f && glm::length(vel) < 0.4f && glm::dot(hacia / d, rumbo) < -0.3f) {
            float ang = atan2(rumbo.x, rumbo.z), obj = atan2(hacia.x, hacia.z);
            float dif = atan2(sin(obj - ang), cos(obj - ang));
            ang += (dif > 0 ? 1.0f : -1.0f) * min(fabs(dif), 3.1416f * dt);
            rumbo = glm::vec3(sin(ang), 0, cos(ang));
            girando = true;
            vel = glm::vec3(0);
            return;
        }

        glm::vec3 deseada(0);
        if (d > 0.05f) {
            float v = velMax * factorVel * prisa;
            if (d < 0.6f && iRuta + 1 >= ruta.size()) v *= d / 0.6f;   // frena solo en el ultimo punto
            deseada = hacia / d * v;
        }

        for (Agente* o : otros) {
            if (o == this || o->fueraDelPiso()) continue;
            // a un caido no se le pisa: se rodea todo su cuerpo (va desde su posicion hacia atras)
            if (o->tendido() && o->lider == NULL && !herido) {
                glm::vec3 eje = o->rumbo * -1.5f, rel = pos - o->pos;
                float t = glm::clamp(glm::dot(rel, eje) / glm::dot(eje, eje), 0.0f, 1.0f);
                glm::vec3 lejos = rel - eje * t;
                lejos.y = 0;
                float dc = glm::length(lejos);
                if (dc > 0.001f && dc < 1.0f && o != asistido) deseada += lejos / dc * (1.0f - dc) * 4.0f;
                continue;
            }
            glm::vec3 sep = pos - o->pos;
            sep.y = 0;
            float ds = glm::length(sep);
            if (ds > 0.001f && ds < 0.9f)
                deseada += sep / ds * (0.9f - ds) * 1.5f;
        }

        glm::vec3 dv = deseada - vel;
        float maxDv = acelMax * dt;
        if (glm::length(dv) > maxDv) dv = glm::normalize(dv) * maxDv;
        vel += dv;

        // si choca con pared, intenta deslizarse por un solo eje
        glm::vec3 nueva = pos + vel * dt;
        // si ya esta en celda bloqueada (le llego el fuego) se le deja salir
        if (!nav.libre(nueva) && nav.libre(pos)) {
            glm::vec3 soloX = pos + glm::vec3(vel.x * dt, 0, 0);
            glm::vec3 soloZ = pos + glm::vec3(0, 0, vel.z * dt);
            if (nav.libre(soloX)) { nueva = soloX; vel.z = 0; }
            else if (nav.libre(soloZ)) { nueva = soloZ; vel.x = 0; }
            else { nueva = pos; vel = glm::vec3(0); }
        }

        distancia += glm::length(nueva - pos);
        pos = nueva;
        // el cuerpo gira hacia donde camina, sin saltos
        if (glm::length(vel) > 0.15f) {
            glm::vec3 r = glm::mix(rumbo, glm::normalize(vel), min(1.0f, 10.0f * dt));
            if (glm::length(r) > 0.01f) rumbo = glm::normalize(r);
        }
    }

    // ya dejo el tercer piso (baja o esta a salvo): no cuenta en la grilla de navegacion
    bool fueraDelPiso() { return estado == EVACUADO || estado == BAJANDO; }

    bool tendido() { return herido && !lider && !enSilla; }

    // el modelo de Mixamo mira hacia +z; escala lleva su altura a 1.75 m
    glm::mat4 getModelo(float escala) {
        // sentado, la cadera baja a la altura del asiento
        glm::mat4 M = glm::translate(glm::mat4(1.0f), pos - glm::vec3(0, anim ? 0.39f * anim->sentado + 0.40f * anim->agachado : 0.0f, 0));
        M = glm::rotate(M, atan2(rumbo.x, rumbo.z), glm::vec3(0, 1, 0));
        if (caida > 0.001f && !enSilla) {      // cae y se levanta de a pocos
            M = glm::translate(M, glm::vec3(0, 0.18f * caida, -0.8f * caida));
            M = glm::rotate(M, glm::radians(-90.0f * caida * caida), glm::vec3(1, 0, 0));
        }
        return glm::scale(M, glm::vec3(escala));
    }

    // caja que envuelve al agente: se usa para seleccionarlo con el rayo
    glm::mat4 getCaja() {
        glm::mat4 M = glm::translate(glm::mat4(1.0f), pos + glm::vec3(0, tendido() ? 0.2f : 0.88f, 0));
        M = glm::rotate(M, atan2(rumbo.x, rumbo.z), glm::vec3(0, 1, 0));
        if (tendido()) return glm::scale(M, glm::vec3(0.5f, 0.4f, 1.75f));
        return glm::scale(M, glm::vec3(0.5f, 1.75f, 0.35f));
    }
};

#endif

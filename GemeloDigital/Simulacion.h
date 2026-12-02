#ifndef SIMULACION_H
#define SIMULACION_H

#include "Escena.h"
#include "Agente.h"
#include "Avatar.h"
#include "Escenario.h"
#include "Metricas.h"
#include <set>
#include <random>

struct OpcionRuta {
    int salida;
    vector<glm::vec3> ruta;
    float longitud, costo;
    int nodos;
    bool alcanzable;
};

class Simulacion {
private:
    Escena& escena;
    vector<Avatar*> avatares;        // el primero es el brigadista
    mt19937 rng;
    set<pair<int, int>> enContacto;
    vector<float> densidad;   // personas por celda de 1 m x 1 m
    int dnx, dnz;
    int lugaresDados;         // lugares ya repartidos en las zonas seguras
    vector<Agente*> fila;     // turno de salida: el orden de llegada es el orden de bajada (FIFO)

    int turno(Agente* a) {
        for (size_t k = 0; k < fila.size(); k++) if (fila[k] == a) return k;
        return -1;
    }

    // punto a s metros de la escalera medido a lo largo de la fila: descanso, mampara y centro del pasillo.
    // lado = -1 o 1: columna izquierda o derecha
    glm::vec3 puntoFila(float s, int lado) {
        // el vano se cruza recto y se dobla recien pasadas las hojas abiertas (llegan hasta z = 0.95)
        const glm::vec3 camino[] = { salidas[0], glm::vec3(-1.1f, 0, 1.9f), glm::vec3(0, 0, 1.5f), glm::vec3(0, 0, -40.0f) };
        for (int i = 0; i < 3; i++) {
            glm::vec3 d = camino[i + 1] - camino[i];
            float largo = glm::length(d);
            if (s <= largo || i == 2) {
                glm::vec3 t = d / largo;
                return camino[i] + t * s + glm::vec3(-t.z, 0, t.x) * (0.32f * lado);
            }
            s -= largo;
        }
        return camino[3];
    }

    glm::vec3 sitioFila(int k) { return puntoFila(0.5f + 0.8f * (k / 2), (k % 2) ? 1 : -1); }

    // el carril de la fila hasta la distancia s esta limpio de fuego, escombros y obstaculos
    bool carrilLibre(float s, int lado) {
        for (float u = 1.6f; u <= s; u += 0.3f) {
            int k = nav.celda(puntoFila(u, lado));
            if (k >= 0 && nav.esDinamico(k)) return false;
        }
        return true;
    }

    // se forma quien ya llego al pasillo cerca del final de la cola
    void formarFila() {
        for (size_t k = 0; k < fila.size();)
            if (fila[k]->estado != EVACUAR || fila[k]->herido
                || !carrilLibre(0.5f + 0.8f * (k / 2), (k % 2) ? 1 : -1)) {         // si se corta, vuelve a su ruta A*
                fila[k]->ruta.clear();
                fila.erase(fila.begin() + k);
            }
            else k++;
        for (Agente* a : agentes) {
            if (a->estado != EVACUAR || a->herido || a->enSilla || turno(a) >= 0) continue;
            float cola = sitioFila(fila.size()).z;
            int n = fila.size();
            if (fabs(a->pos.x) < 2.8f && a->pos.z < 3.5f && a->pos.z > min(cola, 0.0f) - 3.0f
                && carrilLibre(0.5f + 0.8f * (n / 2), (n % 2) ? 1 : -1)) fila.push_back(a);
        }
    }

    // la boca de la escalera esta libre cuando el ultimo que bajo ya avanzo
    bool escaleraLibre() {
        if (escena.bajada.empty()) return true;
        for (Agente* o : agentes)
            if (o->estado == BAJANDO && o->pos.y > -0.5f
                && glm::length(glm::vec2(o->pos.x - escena.bajada[0].x, o->pos.z - escena.bajada[0].z)) < 0.55f) return false;
        return true;
    }

    // avanza en su puesto: sin empujones, porque cada uno tiene un sitio propio
    void hacerFila(Agente* a, float dt, float factor) {
        int k = turno(a);
        glm::vec3 sitio = sitioFila(k);
        // para cruzar la mampara se pasa por el vano de la puerta
        // la columna de cada uno cruza el vano sin cambiar de carril: derecha del que camina hacia afuera
        if (a->pos.z < -0.25f && sitio.z > 1.2f) sitio = glm::vec3((k % 2) ? 0.32f : -0.32f, 0, 1.45f);
        else if (a->pos.z > 1.5f && fabs(a->pos.x) > 0.4f && sitio.z < 1.2f) sitio = glm::vec3(0, 0, 1.45f);
        glm::vec3 hacia(sitio.x - a->pos.x, 0, sitio.z - a->pos.z);
        float d = glm::length(hacia);
        glm::vec3 deseada(0);
        if (d > 0.08f) deseada = hacia / d * min(1.25f * max(factor, 0.5f), d * 2.5f);
        glm::vec3 dv = deseada - a->vel;
        float maxDv = a->acelMax * dt;
        if (glm::length(dv) > maxDv) dv = glm::normalize(dv) * maxDv;
        a->vel += dv;
        glm::vec3 nueva = a->pos + a->vel * dt;
        a->distancia += glm::length(nueva - a->pos);
        a->pos = nueva;
        // en la cola todos miran hacia adelante
        glm::vec3 mira = glm::length(a->vel) > 0.25f ? glm::normalize(a->vel) : glm::normalize(puntoFila(max(0.0f, 0.72f * (k / 2) - 0.4f), 0) - a->pos + glm::vec3(0, 0, 0.001f));
        glm::vec3 r = glm::mix(a->rumbo, mira, min(1.0f, 6.0f * dt));
        if (glm::length(r) > 0.01f) a->rumbo = glm::normalize(r);
        // salen los dos primeros, de a uno
        if (k < 2 && d < 0.45f && escaleraLibre()) {
            fila.erase(fila.begin() + k);
            llegarSalida(a);
        }
    }

    glm::vec3 puntoAleatorio() {
        uniform_int_distribution<int> r(0, nav.total() - 1);
        for (int k = 0; k < 5000; k++) {
            int c = r(rng);
            if (nav.libre(c) && escena.interior(nav.centro(c))) return nav.centro(c);
        }
        return salidas[0];
    }

    void aplicarDinamico() {
        nav.limpiarDinamico();
        if (escenario) escenario->aplicar(nav);
        nav.cambio();
    }

    int idxDensidad(glm::vec3 p) {
        int i = (int)floor(p.x - nav.origen().x), j = (int)floor(p.z - nav.origen().y);
        if (i < 0 || j < 0 || i >= dnx || j >= dnz) return -1;
        return j * dnx + i;
    }

    void calcularDensidad() {
        densidad.assign(dnx * dnz, 0);
        for (Agente* a : agentes) {
            if (a->fueraDelPiso()) continue;
            int k = idxDensidad(a->pos);
            if (k >= 0) densidad[k] += 1;
        }
        for (float d : densidad) met.densidadMax = max(met.densidadMax, d);
    }

    bool planEvacuacion(Agente* a) {
        vector<OpcionRuta> ops = compararRutas(a->pos);
        int mejor = -1;
        for (size_t i = 0; i < ops.size(); i++)
            if (ops[i].alcanzable && (mejor < 0 || ops[i].costo < ops[mejor].costo)) mejor = i;

        met.replanificaciones++;
        if (mejor < 0) {
            a->ruta.clear();
            a->versionRuta = nav.version;
            return false;
        }
        a->ponerRuta(ops[mejor].ruta, nav.version);
        a->salida = mejor;
        return true;
    }

    Agente* heridoSinAyuda(glm::vec3 desde) {
        Agente* m = NULL;
        float dMin = 1e9f;
        for (Agente* h : agentes) {
            if (!h->herido || h->lider || h->fueraDelPiso()) continue;
            bool yaAsignado = false;
            for (Agente* b : agentes) if (b->asistido == h) yaAsignado = true;
            float d = glm::length(h->pos - desde);
            if (!yaAsignado && d < dMin) { dMin = d; m = h; }
        }
        return m;
    }

    void llegarSalida(Agente* a) {
        // quien venia ayudando baja junto con la persona que levanto
        for (Agente* h : agentes)
            if (h->lider == a && !h->fueraDelPiso()) {
                h->salida = a->salida;
                llegarSalida(h);
            }
        if (a->brigadista) {
            // si queda otro herido, el brigadista vuelve por el
            a->asistido = heridoSinAyuda(a->pos);
            if (a->asistido) {
                a->cambiarEstado(AUXILIAR);
                a->ruta.clear();
                met.evento(tEscenario, a->nombre + " vuelve por " + a->asistido->nombre);
                return;
            }
        }
        empezarBajada(a);
    }

    // lugares repartidos en espiral dentro de cada zona (angulo aureo), alternando zonas
    glm::vec3 lugarSeguro(int k) {
        const glm::vec4& z = escena.zonasSeguras[k % escena.zonasSeguras.size()];
        int j = k / escena.zonasSeguras.size();
        float r = min(z.w, 0.64f * sqrt(j + 0.5f)), ang = j * 2.39996f;
        return glm::vec3(z.x + r * cos(ang), z.y, z.z + r * sin(ang));
    }

    void empezarBajada(Agente* a) {
        a->tEvacuado = tEscenario;
        if (escena.bajada.empty() || escena.zonasSeguras.empty()) {
            a->cambiarEstado(EVACUADO);
            return;
        }
        a->cambiarEstado(BAJANDO);
        a->ruta.clear();
        a->camino = escena.bajada;
        glm::vec3 lugar = lugarSeguro(lugaresDados++);
        a->camino.push_back(lugar);
        a->iCamino = 0;
        met.evento(tEscenario, a->nombre + " baja por la escalera (" + nombresSalidas[a->salida] + ")");
    }

    // recorrido en 3D: avanza en planta hacia el siguiente punto y la altura sigue la pendiente del tramo.
    // Colisiones: no atraviesa al de adelante (hace fila) y no se sale del ancho de la escalera.
    void bajar(Agente* a, float dt) {
        if (a->iCamino >= a->camino.size()) {
            a->cambiarEstado(EVACUADO);
            a->tEvacuado = tEscenario;
            a->vel = glm::vec3(0);
            a->rumbo = glm::vec3(0, 0, -1);        // quedan mirando al edificio
            met.evento(tEscenario, a->nombre + " llego a la zona segura");
            return;
        }
        bool ultimo = a->iCamino + 1 == a->camino.size();
        glm::vec3 destino = a->camino[a->iCamino];
        glm::vec3 desde = a->iCamino > 0 ? a->camino[a->iCamino - 1] : a->pos;
        glm::vec3 tramo(destino.x - desde.x, 0, destino.z - desde.z);
        glm::vec3 lado(0);
        // el primer punto no tiene tramo anterior: sin carril, todos van a el
        if (!ultimo && a->iCamino > 0 && glm::length(tramo) > 0.05f) {
            glm::vec3 t = glm::normalize(tramo);
            lado = glm::vec3(-t.z, 0, t.x);         // cada uno va por su derecha o su izquierda: dos filas
            destino += lado * ((a->id % 2) ? 0.27f : -0.27f);
        }
        glm::vec3 hacia(destino.x - a->pos.x, 0, destino.z - a->pos.z);
        float dist = glm::length(hacia);
        // un punto tambien vale si ya se paso de largo (alguien lo pudo empujar)
        bool paso_ya = !ultimo && a->iCamino > 0 && glm::length(tramo) > 0.05f
                       && glm::dot(glm::vec3(a->pos.x - a->camino[a->iCamino].x, 0, a->pos.z - a->camino[a->iCamino].z), tramo) >= 0;
        if (paso_ya || dist < (ultimo ? 0.12f : a->iCamino == 0 ? 0.55f : 0.3f)) {
            if (paso_ya) a->pos.y = a->camino[a->iCamino].y;
            a->iCamino++;
            return;
        }
        glm::vec3 dir = hacia / dist;
        bool escalones = fabs(destino.y - desde.y) > 0.3f;
        float rapidez = a->herido ? 0.8f : (escalones ? 1.25f : 1.8f);

        float frena = 1.0f;
        for (Agente* o : agentes) {
            if (o == a || o->estado != BAJANDO || fabs(o->pos.y - a->pos.y) > 0.9f) continue;
            glm::vec3 s(o->pos.x - a->pos.x, 0, o->pos.z - a->pos.z);
            float l = glm::length(s);
            if (l > 0.75f || l < 1e-3f || glm::dot(s / l, dir) < 0.5f) continue;
            // si los dos se tienen enfrente, pasa primero el de menor numero
            if (glm::dot(-s / l, o->rumbo) > 0.5f && a->id < o->id) continue;
            if (o->iCamino < a->iCamino) continue;     // no se le cede el paso a quien viene mas atras
            frena = min(frena, glm::clamp((l - 0.48f) / 0.27f, 0.0f, 1.0f));
        }
        if (a->tBloqueado > 3.0f) frena = max(frena, 0.35f);     // no quedarse trabado para siempre
        a->tBloqueado = frena < 0.15f ? a->tBloqueado + dt : max(0.0f, a->tBloqueado - dt * 0.5f);

        glm::vec3 deseada = dir * rapidez * frena;
        glm::vec3 dv = deseada - glm::vec3(a->vel.x, 0, a->vel.z);
        float maxDv = 6.0f * dt;
        if (glm::length(dv) > maxDv) dv = glm::normalize(dv) * maxDv;
        a->vel = glm::vec3(a->vel.x, 0, a->vel.z) + dv;
        float paso = min(glm::length(a->vel) * dt, dist);
        glm::vec3 mov = glm::length(a->vel) > 1e-4f ? glm::normalize(a->vel) * paso : glm::vec3(0);
        a->pos.x += mov.x;
        a->pos.z += mov.z;
        a->pos.y += (destino.y - a->pos.y) * min(1.0f, paso / max(dist, 1e-3f));
        a->distancia += paso;
        if (glm::length(a->vel) > 0.15f) {
            glm::vec3 r = glm::mix(a->rumbo, glm::normalize(a->vel), min(1.0f, 10.0f * dt));
            if (glm::length(r) > 0.01f) a->rumbo = glm::normalize(r);
        }
    }

    // en la escalera nadie atraviesa la pared ni la baranda: a lo mucho 0.45 m del eje del tramo
    void encajonar(Agente* a) {
        if (a->iCamino == 0 || a->iCamino >= a->camino.size()) return;
        glm::vec3 p0 = a->camino[a->iCamino - 1], p1 = a->camino[a->iCamino];
        if (fabs(p1.y - p0.y) < 0.3f) return;
        glm::vec3 t(p1.x - p0.x, 0, p1.z - p0.z);
        if (glm::length(t) < 0.05f) return;
        t = glm::normalize(t);
        glm::vec3 lado(-t.z, 0, t.x);
        float fuera = glm::dot(glm::vec3(a->pos.x - p0.x, 0, a->pos.z - p0.z), lado);
        if (fabs(fuera) > 0.45f) a->pos -= lado * (fuera - (fuera > 0 ? 0.45f : -0.45f));
    }

    // cuerpos solidos fuera del piso: los que se enciman se empujan (tambien contra quien ya esta parado)
    void separarAbajo() {
        for (int vuelta = 0; vuelta < 3; vuelta++) {
            for (size_t i = 0; i < agentes.size(); i++)
                for (size_t j = i + 1; j < agentes.size(); j++) {
                    Agente *a = agentes[i], *b = agentes[j];
                    if (!a->fueraDelPiso() || !b->fueraDelPiso() || fabs(a->pos.y - b->pos.y) > 0.9f) continue;
                    glm::vec3 s(b->pos.x - a->pos.x, 0, b->pos.z - a->pos.z);
                    float l = glm::length(s), minimo = a->radio + b->radio - 0.02f;
                    if (l >= minimo) continue;
                    glm::vec3 n = l > 1e-3f ? s / l : glm::vec3(1, 0, 0);
                    // quien camina cede mas que quien ya esta parado en la zona
                    float ka = a->estado == BAJANDO ? (b->estado == BAJANDO ? 0.5f : 1.0f) : (b->estado == BAJANDO ? 0.0f : 0.5f);
                    a->pos -= n * (minimo - l) * ka;
                    b->pos += n * (minimo - l) * (1.0f - ka);
                }
            for (Agente* a : agentes) if (a->estado == BAJANDO) encajonar(a);
        }
    }

    void actualizarHerido(Agente* h, float dt, float factor) {
        if (!h->lider) return;   // no puede moverse solo
        Agente* l = h->lider;
        if (l->fueraDelPiso()) {
            h->salida = l->salida;
            if (glm::length(h->pos - salidas[l->salida]) < 1.5f) { llegarSalida(h); return; }
            h->mover(dt, salidas[l->salida], factor, agentes, nav);
            return;
        }
        if (glm::length(h->pos - l->pos) > 0.9f) h->mover(dt, l->pos - l->rumbo * 0.7f, factor, agentes, nav);
        else h->mover(dt, h->pos, factor, agentes, nav);
        h->estado = EVACUAR;
    }

    void actualizarAgente(Agente* a, float dt) {
        a->tEstado += dt;
        if (a->estado == EVACUADO) return;
        if (a->estado == BAJANDO) { bajar(a, dt); return; }
        if (a->enSilla) {
            if (!escenario) return;                         // en clase, quietos en su sitio
            if (a->tEstado < 0.6f + (a->id % 6) * 0.35f) return;     // cada uno tarda distinto en reaccionar
            a->enSilla = false;                             // se levanta
            a->tEstado = 0;
        }
        // recien parado: sale de entre las carpetas hacia el pasillo libre mas cercano
        // primero se pone de pie y se asusta un momento; despues sale caminando de entre las carpetas
        if (a->estado == ADVERTIR && !nav.libre(a->pos)) {
            if (a->anim && a->anim->sentado > 0.15f) { a->vel = glm::vec3(0); a->tEstado = 0; return; }
            if (salirAPie(a, dt, 0.9f)) { if (a->tEstado > 0.5f) a->tEstado = 0.5f; return; }
        }

        float factor = escenario ? escenario->factorVelocidad(a->pos) : 1.0f;
        int k = idxDensidad(a->pos);
        // velocidad baja con la densidad (simplificacion lineal, tope en ~5 pers/m2)
        if (k >= 0) factor *= max(0.2f, 1.0f - (densidad[k] - 1) / 5.0f);

        // en emergencia se corre; quien lleva a un herido va mas lento
        bool acompania = false;
        for (Agente* h : agentes) if (h->lider == a && !h->fueraDelPiso()) acompania = true;
        a->prisa = (escenario && a->estado != EXPLORAR) ? (acompania || a->herido ? 1.2f : 1.9f) : 1.0f;

        // tropiezo: solo quien ya va caminando hacia la salida
        if (a->tTropiezo > 0 && a->estado == EVACUAR && glm::length(a->vel) > 0.6f && nav.libre(a->pos)) {
            a->tTropiezo -= dt;
            if (a->tTropiezo <= 0) {
                a->herido = true;
                a->nombre += " (herido)";
                a->vel = glm::vec3(0);
                a->ruta.clear();
                met.evento(tEscenario, a->nombre + " se tropezo y cayo");
                pedirAyuda(a);
            }
        }
        // el brigadista vuelve si alguien se cae mientras evacuan
        if (a->brigadista && a->estado == EVACUAR && !a->asistido) {
            bool lleva = false;
            for (Agente* h : agentes) if (h->lider == a && !h->fueraDelPiso()) lleva = true;
            if (!lleva && (a->asistido = heridoSinAyuda(a->pos))) {
                a->cambiarEstado(AUXILIAR);
                a->ruta.clear();
                met.evento(tEscenario, a->nombre + " va a auxiliar a " + a->asistido->nombre);
            }
        }
        // ordenes del usuario: quedarse quieto o acompanar a alguien
        if (a->detenido) {
            a->mover(dt, a->pos, factor, agentes, nav);
            return;
        }
        if (a->sigue) {
            Agente* s = a->sigue;
            if (s->fueraDelPiso()) {                    // ya salio: ahora evacua quien acompanaba
                a->sigue = NULL;
                a->ruta.clear();
                a->cambiarEstado(escenario ? EVACUAR : EXPLORAR);
            } else {
                if (a->versionRuta != nav.version || a->tEstado > 1.0f) {
                    a->ponerRuta(nav.buscar(a->pos, s->pos), nav.version);
                    a->tEstado = 0;
                }
                bool cerca = a->llego() || glm::length(a->pos - s->pos) < 1.2f;
                a->mover(dt, cerca ? a->pos : a->siguientePunto(), factor, agentes, nav);
                return;
            }
        }
        if (a->herido) {
            bool atendido = a->lider != NULL;
            for (Agente* o : agentes) if (o->asistido == a && o->tAyuda > 1.2f) atendido = true;
            if (!atendido) a->caida = min(1.0f, a->caida + dt / 0.7f);
            actualizarHerido(a, dt, factor);
            return;
        }

        switch (a->estado) {
        case EXPLORAR:
            if (a->manual) {
                if (a->versionRuta != nav.version)
                    a->ponerRuta(nav.buscar(a->pos, a->destinoManual), nav.version);
                if (a->llego()) {
                    a->manual = false;
                    met.evento(tSim, a->nombre + " llego a su destino");
                    a->ruta.clear();
                }
            } else if (a->llego() || a->tEstado > 15) {
                a->ponerRuta(nav.buscar(a->pos, puntoAleatorio()), nav.version);
                a->tEstado = 0;
            }
            break;

        case ADVERTIR:
            // tiempo de reaccion distinto por persona
            if (a->tEstado > 0.8f + (a->id % 5) * 0.3f) {
                if (a->brigadista && (a->asistido = heridoSinAyuda(a->pos))) {
                    a->cambiarEstado(AUXILIAR);
                    met.evento(tEscenario, a->nombre + " va a auxiliar a " + a->asistido->nombre);
                } else {
                    a->cambiarEstado(EVACUAR);
                }
            }
            a->mover(dt, a->pos, factor, agentes, nav);
            return;

        case AUXILIAR:
            if (!a->asistido) { a->cambiarEstado(EVACUAR); break; }
            if (a->versionRuta != nav.version || a->tEstado > 2.0f) {
                a->ponerRuta(nav.buscar(a->pos, a->asistido->pos), nav.version);
                a->tEstado = 0;
            }
            a->llego();
            if (a->asistido->lider || a->asistido->fueraDelPiso()) {     // ya lo ayudo otro
                a->asistido = NULL;
                a->tAyuda = 0;
                a->cambiarEstado(EVACUAR);
                break;
            }
            if (glm::length(a->pos - a->asistido->pos) < 1.0f) {
                // se agacha junto a el y lo levanta durante un par de segundos
                glm::vec3 hacia = a->asistido->pos - a->pos;
                if (glm::length(hacia) > 0.05f) a->rumbo = glm::normalize(hacia);
                a->vel = glm::vec3(0);
                a->tAyuda += dt;
                if (a->tAyuda > 1.2f) a->asistido->caida = max(0.0f, a->asistido->caida - dt / 1.2f);
                if (a->tAyuda < 2.6f) return;
                a->tAyuda = 0;
                a->asistido->lider = a;
                a->asistido->caida = 0;
                met.evento(tEscenario, a->nombre + " recogio a " + a->asistido->nombre);
                a->asistido = NULL;
                a->cambiarEstado(EVACUAR);
                a->ruta.clear();
            }
            break;

        case EVACUAR:
            if (turno(a) >= 0) { hacerFila(a, dt, factor); return; }
            if (a->ruta.empty() || a->versionRuta != nav.version) {
                if (!planEvacuacion(a)) {
                    a->cambiarEstado(ESPERAR);
                    met.evento(tEscenario, a->nombre + " sin ruta disponible, espera");
                    break;
                }
            }
            if (a->llego()) {
                if (glm::length(a->pos - salidas[a->salida]) < 1.4f) { fila.push_back(a); return; }   // ya esta en la boca
                a->ruta.clear();
            }
            break;

        case ESPERAR:
        case ATRAPADO:
            a->tEspera += dt;
            if (fmod(a->tEstado, 2.0f) < dt) {
                if (planEvacuacion(a)) {
                    a->cambiarEstado(EVACUAR);
                    met.evento(tEscenario, a->nombre + " encontro ruta");
                    break;
                }
            }
            if (a->estado == ESPERAR && a->tEstado > 15) {
                a->cambiarEstado(ATRAPADO);
                met.evento(tEscenario, a->nombre + " ATRAPADO (15 s sin ruta)");
            }
            a->mover(dt, a->pos, factor, agentes, nav);
            return;

        default: break;
        }
        // atasco en un vano angosto (varios empujandose a la vez): al trabado se le cede el paso un momento
        if (a->estado == EVACUAR) {
            a->tMarca += dt;
            if (a->tMarca > 3.0f) {
                if (glm::length(a->pos - a->marca) < 0.35f) {
                    a->paso = 1.5f;
                    a->ruta.clear();                    // y recalcula la ruta desde donde esta
                    a->versionRuta = -1;
                }
                a->marca = a->pos;
                a->tMarca = 0;
            }
        }
        if (a->paso > 0) {
            a->paso -= dt;
            if (a->ruta.empty()) { if (!planEvacuacion(a)) return; }
            vector<Agente*> nadie;                      // sin empujones; las paredes siguen siendo solidas
            a->llego();
            a->mover(dt, a->siguientePunto(), max(factor, 0.6f), nadie, nav);
            return;
        }
        a->mover(dt, a->siguientePunto(), factor, agentes, nav);
    }

    // el ambiente mas pequeno que contiene el punto (NULL: pasillo o descanso)
    Zona* ambienteDe(glm::vec3 p) {
        Zona* mejor = NULL;
        float menor = 1e9f;
        for (Zona& z : escena.zonas) {
            float area = (z.mx.x - z.mn.x) * (z.mx.z - z.mn.z);
            if (z.contiene(p) && area < menor) { menor = area; mejor = &z; }
        }
        return mejor;
    }

    // celda libre mas cercana SIN cruzar una pared: del mismo ambiente en el que esta la persona
    glm::vec3 libreEnSuAmbiente(glm::vec3 p) {
        Zona* z = ambienteDe(p);
        int mejor = -1;
        float dMin = 1e9f;
        for (int k = 0; k < nav.total(); k++) {
            if (!nav.libre(k)) continue;
            glm::vec3 q = nav.centro(k);
            if (z ? (q.x < z->mn.x + 0.1f || q.x > z->mx.x - 0.1f || q.z < z->mn.z + 0.1f || q.z > z->mx.z - 0.1f) : fabs(q.x) > 2.9f) continue;
            float d = glm::length(q - glm::vec3(p.x, 0, p.z));
            if (d < dMin) { dMin = d; mejor = k; }
        }
        return mejor >= 0 && dMin < 4.0f ? nav.centro(mejor) : p;
    }

    // camina (con su animacion, sin deslizarse) hasta quedar en suelo libre de su mismo ambiente
    bool salirAPie(Agente* a, float dt, float rapidez) {
        if (a->destinoLibre.y < -100.0f || !nav.libre(a->destinoLibre)) a->destinoLibre = libreEnSuAmbiente(a->pos);
        glm::vec3 d = a->destinoLibre - a->pos;
        d.y = 0;
        float l = glm::length(d);
        if (l < 0.03f) { a->vel = glm::vec3(0); return false; }
        glm::vec3 t = d / l;
        a->pos += t * min(l, rapidez * dt);
        a->vel = t * rapidez;
        glm::vec3 r = glm::mix(a->rumbo, t, min(1.0f, 8.0f * dt));
        if (glm::length(r) > 0.01f) a->rumbo = glm::normalize(r);
        return true;
    }

    // nadie queda metido en una pared o un mueble: vuelve a la celda libre mas cercana
    void noPisarCaidos() {
        for (Agente* h : agentes) {
            if (!h->herido || h->lider || h->enSilla || h->fueraDelPiso()) continue;
            for (Agente* a : agentes) {
                if (a == h || a->herido || a->enSilla || a->fueraDelPiso() || a->asistido == h) continue;
                glm::vec3 eje = h->rumbo * -1.5f, rel = a->pos - h->pos;
                float t = glm::clamp(glm::dot(rel, eje) / glm::dot(eje, eje), 0.0f, 1.0f);
                glm::vec3 lejos = rel - eje * t;
                lejos.y = 0;
                float d = glm::length(lejos);
                if (d > 0.001f && d < 0.55f) {
                    glm::vec3 p = a->pos + lejos / d * (0.55f - d);
                    if (nav.libre(p) || turno(a) >= 0) a->pos = p;
                }
            }
        }
    }

    // el companero que este mas cerca se detiene a levantar al que se cayo
    void pedirAyuda(Agente* h) {
        Agente* mejor = NULL;
        float dMin = 12.0f;
        for (Agente* a : agentes) {
            if (a == h || a->herido || a->asistido || a->enSilla || a->estado != EVACUAR) continue;
            bool ocupado = false;
            for (Agente* o : agentes) if (o->lider == a && !o->fueraDelPiso()) ocupado = true;
            float d = glm::length(a->pos - h->pos);
            if (!ocupado && d > 0.3f && d < dMin) { dMin = d; mejor = a; }
        }
        if (!mejor) return;
        mejor->asistido = h;
        mejor->cambiarEstado(AUXILIAR);
        mejor->ruta.clear();
        met.evento(tEscenario, mejor->nombre + " va a ayudar a " + h->nombre);
    }

    void sacarDeParedes(float dt) {
        for (Agente* a : agentes) {
            if (a->enSilla || a->fueraDelPiso() || nav.libre(a->pos) || turno(a) >= 0) continue;    // la fila ya tiene su recorrido
            if (!a->tendido() && a->estado != ADVERTIR) salirAPie(a, dt, 1.0f);
        }
    }

    void resolverColisiones() {
        separarAbajo();
        for (size_t i = 0; i < agentes.size(); i++)
            for (size_t j = i + 1; j < agentes.size(); j++) {
                Agente *a = agentes[i], *b = agentes[j];
                if (a->fueraDelPiso() || b->fueraDelPiso()) continue;
                if (turno(a) >= 0 && turno(b) >= 0) continue;
                if (a->paso > 0 || b->paso > 0) continue;
                glm::vec3 d = b->pos - a->pos;
                d.y = 0;
                float L = glm::length(d), minD = a->radio + b->radio;
                pair<int, int> par(a->id, b->id);
                if (L < minD && L > 1e-4f) {
                    // se separan la mitad cada uno, sin meterse en pared
                    glm::vec3 emp = d / L * (minD - L) * 0.5f;
                    bool cedeA = nav.libre(a->pos - emp), cedeB = nav.libre(b->pos + emp);
                    if (cedeA) a->pos -= emp * (cedeB ? 1.0f : 2.0f);       // si el otro esta contra la pared,
                    if (cedeB) b->pos += emp * (cedeA ? 1.0f : 2.0f);       // cede todo el que tiene sitio
                    if (!enContacto.count(par)) {
                        enContacto.insert(par);
                        a->colisiones++;
                        b->colisiones++;
                        met.colisiones++;
                    }
                } else {
                    enContacto.erase(par);
                }
            }
    }

public:
    Navegacion nav;
    vector<Agente*> agentes;
    Escenario* escenario;
    Metricas met;
    vector<glm::vec3> salidas;
    vector<string> nombresSalidas;
    Agente* seleccionado;
    float tSim, tEscenario;
    bool pausa;

    vector<glm::vec3> puntosDePaso;      // donde el sismo puede dejar escombros
    glm::vec3 pasilloIni, pasilloFin, pasoTrabado;

    Simulacion(Escena& e) : escena(e) {
        dnx = dnz = 1;
        lugaresDados = 0;
        escenario = NULL;
        seleccionado = NULL;
        tSim = tEscenario = 0;
        pausa = false;
        rng.seed(42);
    }

    // los avatares ya tienen la altura real de cada integrante: se dibujan a escala 1
    void ponerAvatares(const vector<Avatar*>& v) { avatares = v; }

    Escenario* crearIncendio(glm::vec3 p) { return new Incendio(p); }
    Escenario* crearSismo(int semilla) { return new Sismo(puntosDePaso, semilla); }
    Escenario* crearEvacuacion() { return new Evacuacion(pasilloIni, pasilloFin, pasoTrabado); }

    void armarMapa() {
        nav.construir(escena.objetos, escena.limMin, escena.limMax, 0.2f);
        nav.conservarAlcanzable(escena.centroPasillo());
        dnx = (int)ceil(nav.nx * nav.tam) + 1;
        dnz = (int)ceil(nav.nz * nav.tam) + 1;
    }

    void iniciar(int n) {
        armarMapa();
        // salidas, puntos del sismo y pasillo del carrito salen de pabellon_datos.txt
        for (auto& s : escena.salidasDatos) {
            salidas.push_back(nav.centro(nav.libreCercana(s.second)));
            nombresSalidas.push_back("salida " + s.first);
        }

        // escombros: delante de las puertas que dan al pasillo y en tramos del pasillo
        glm::vec3 c = escena.centroPasillo();
        for (Puerta& p : escena.puertas)
            if (escena.daAlPasillo(p)) puntosDePaso.push_back(p.pos + glm::normalize(glm::vec3(c.x - p.pos.x, 0, 0)) * 1.2f);
        for (float z = escena.pasilloMax.z - 8.0f; z > escena.pasilloMin.z + 4.0f; z -= 10.0f)
            puntosDePaso.push_back(glm::vec3(c.x, 0, z));

        // el carrito va por un costado del pasillo, mas alla de donde se forma la fila
        pasilloIni = glm::vec3(c.x + 1.7f, 0, escena.pasilloMax.z - 16.0f);
        pasilloFin = glm::vec3(c.x + 1.7f, 0, escena.pasilloMin.z + 8.0f);
        // paso que se traba en la evacuacion: la puerta del aula mas grande
        pasoTrabado = c;
        for (Puerta& p : escena.puertas) if (p.ambiente == "Info_3") pasoTrabado = p.pos;
        reiniciar(n);
    }

    // asientos: cada carpeta o silla de aula y laboratorio (el origen de su malla es el asiento y mira a -z)
    vector<pair<glm::vec3, glm::vec3>> asientos() {
        vector<pair<glm::vec3, glm::vec3>> v;
        for (Objeto* o : escena.objetos) {
            bool silla = o->nombre.compare(0, 8, "Carpeta_") == 0
                         || (o->nombre.compare(0, 6, "Silla_") == 0 && o->nombre.find("Laboratorio") != string::npos
                             && o->nombre.find("Profesor") == string::npos);
            if (!silla) continue;
            glm::mat4 M = o->getModelo();
            glm::vec3 p(M[3]);
            p.y = 0;
            if (!v.empty() && glm::length(v.back().first - p) < 0.2f) continue;     // una pieza por material
            v.push_back(make_pair(p, glm::normalize(glm::vec3(M * glm::vec4(0, 0, -1, 0)))));
        }
        return v;
    }

    void reiniciar(int n) {
        terminarEscenario();
        for (Agente* a : agentes) { delete a->anim; delete a; }
        agentes.clear();
        enContacto.clear();
        fila.clear();
        seleccionado = NULL;
        lugaresDados = 0;
        rng.seed(42);
        for (int i = 0; i < n; i++) {
            Agente* a = new Agente(i, puntoAleatorio());
            uniform_real_distribution<float> v(1.1f, 1.5f), ang(0, 6.28f);
            a->velMax = v(rng);
            float g = ang(rng);
            a->rumbo = glm::vec3(sin(g), 0, cos(g));
            if (!avatares.empty()) {
                a->avatar = i % avatares.size();
                a->anim = new Animador(&avatares[a->avatar]->modelo);
                a->anim->poner(avatares[a->avatar]->reposo, i * 0.37f);
            }
            agentes.push_back(a);
        }
        vector<pair<glm::vec3, glm::vec3>> sitios = asientos();
        for (int i = 0; i < n && (int)sitios.size() >= n; i++) {
            const pair<glm::vec3, glm::vec3>& s = sitios[i * sitios.size() / n];    // repartidos en todas las aulas
            agentes[i]->pos = s.first;
            agentes[i]->rumbo = s.second;
            agentes[i]->enSilla = true;
            if (agentes[i]->anim) agentes[i]->anim->sentado = 1.0f;
        }
        if (n > 0) {
            agentes[0]->brigadista = true;
            agentes[0]->nombre = avatares.empty() ? "Brigadista" : "Brigadista (" + avatares[0]->nombre + ")";
        }
        for (int i = 1; i < 4 && i < n && i < (int)avatares.size(); i++) agentes[i]->nombre = avatares[i]->nombre;
        for (int i = 5; i <= 6 && i < n; i++) agentes[i]->tTropiezo = 1.0f + 1.5f * (i - 4);     // segundos caminando
        met.reiniciar();
        if (escena.apagon) escena.alternarApagon();
        cout << "Simulacion reiniciada con " << n << " agentes" << endl;
    }

    // cuando se mueve o agrega un obstaculo fijo
    void reconstruirMapa() {
        armarMapa();
        aplicarDinamico();
    }

    void iniciarEscenario(Escenario* e) {
        terminarEscenario();
        escenario = e;
        tEscenario = 0;
        fila.clear();
        met.reiniciar();
        if (e->luz()) escena.luces.push_back(e->luz());
        if (e->cortaLuz() && !escena.apagon) escena.alternarApagon();
        aplicarDinamico();
        e->mapaCambio = false;

        for (Agente* a : agentes) {
            if (a->herido && a->enSilla) {                  // al herido lo tumba la emergencia
                a->enSilla = false;
                a->pos = libreEnSuAmbiente(a->pos);
            }
            if (a->fueraDelPiso() || a->herido) continue;
            a->manual = false;
            a->detenido = false;
            a->sigue = NULL;
            a->ruta.clear();
            a->cambiarEstado(ADVERTIR);
        }
        met.evento(0, "Inicio " + e->nombre + " [" + e->parametros() + "]");
    }

    void terminarEscenario() {
        if (!escenario) return;
        Luz* l = escenario->luz();
        for (size_t i = 0; i < escena.luces.size(); i++)
            if (escena.luces[i] == l) { escena.luces.erase(escena.luces.begin() + i); break; }
        delete escenario;
        escenario = NULL;
        nav.limpiarDinamico();
        nav.cambio();
    }

    void liberar() {
        terminarEscenario();
        for (Agente* a : agentes) { delete a->anim; delete a; }
        agentes.clear();
    }

    // ruta desde p hacia cada salida (A* con el mapa actual)
    vector<OpcionRuta> compararRutas(glm::vec3 p) {
        vector<OpcionRuta> ops;
        for (size_t s = 0; s < salidas.size(); s++) {
            OpcionRuta o;
            o.salida = s;
            o.costo = 0;
            o.ruta = nav.buscar(p, salidas[s], &o.costo);
            o.nodos = nav.nodosExpandidos;
            o.alcanzable = !o.ruta.empty();
            o.longitud = Navegacion::longitud(o.ruta);
            ops.push_back(o);
        }
        return ops;
    }

    void imprimirComparacion(Agente* a) {
        cout << "\nRutas desde " << a->nombre << " (" << a->pos.x << ", " << a->pos.z << "):" << endl;
        for (OpcionRuta& o : compararRutas(a->pos)) {
            cout << "  " << setw(13) << left << nombresSalidas[o.salida] << right;
            if (!o.alcanzable) cout << "  BLOQUEADA" << endl;
            else cout << "  longitud " << setw(6) << o.longitud << " m   costo " << setw(7) << o.costo
                      << "   nodos A* " << o.nodos << "   ~" << o.longitud / a->velMax << " s" << endl;
        }
    }

    void detener(Agente* a) {
        a->enSilla = false;
        a->manual = false;
        a->sigue = NULL;
        a->asistido = NULL;
        a->ruta.clear();
        a->vel = glm::vec3(0);
        a->detenido = true;
        a->cambiarEstado(EXPLORAR);
    }

    void seguir(Agente* a, Agente* objetivo) {
        detener(a);
        a->detenido = false;
        a->sigue = objetivo;
        a->tEstado = 2.0f;             // calcula la ruta de inmediato
        met.evento(tSim, a->nombre + " acompana a " + objetivo->nombre);
    }

    void moverAgente(Agente* a, glm::vec3 destino) {
        a->detenido = false;
        a->sigue = NULL;
        a->manual = true;
        a->enSilla = false;
        a->destinoManual = destino;
        a->cambiarEstado(EXPLORAR);
        a->ponerRuta(nav.buscar(a->pos, destino), nav.version);
        met.evento(tSim, a->nombre + " -> (" + to_string(destino.x).substr(0, 5) + ", " + to_string(destino.z).substr(0, 5) + ")");
    }

    Agente* masLejanoDeSalida() {
        Agente* m = NULL;
        float peor = -1;
        for (Agente* a : agentes) {
            if (a->fueraDelPiso()) continue;
            float mejor = 1e9f;
            for (OpcionRuta& o : compararRutas(a->pos)) if (o.alcanzable) mejor = min(mejor, o.longitud);
            if (mejor > peor) { peor = mejor; m = a; }
        }
        return m;
    }

    // atrapados + heridos que nadie ha recogido
    int noPuedenEvacuar() {
        int c = 0;
        for (Agente* a : agentes)
            if (a->estado == ATRAPADO || (a->herido && !a->lider && !a->fueraDelPiso())) c++;
        return c;
    }

    int contar(Estado e) {
        int c = 0;
        for (Agente* a : agentes) if (a->estado == e) c++;
        return c;
    }

    void actualizar(float dt) {
        if (pausa) return;
        tSim += dt;
        if (escenario) {
            tEscenario += dt;
            escenario->actualizar(dt);
            if (escenario->mapaCambio) {
                aplicarDinamico();
                escenario->mapaCambio = false;
            }
        }
        calcularDensidad();
        formarFila();
        for (Agente* h : agentes) {
            if (!h->herido || h->lider || h->enSilla || h->fueraDelPiso() || h->caida < 1.0f) continue;
            bool asignado = false;
            for (Agente* o : agentes) if (o->asistido == h) asignado = true;
            if (!asignado) pedirAyuda(h);
        }
        for (Agente* a : agentes) actualizarAgente(a, dt);
        resolverColisiones();
        noPisarCaidos();
        sacarDeParedes(dt);
    }

    void exportarMetricas() {
        string n = escenario ? escenario->nombre : "libre";
        string p = escenario ? escenario->parametros() : "-";
        met.exportar(n, p, tEscenario, agentes, nombresSalidas);
    }

    void resumen() {
        cout << "\n== Estado t=" << tEscenario << " s | " << (escenario ? escenario->nombre : "sin emergencia") << " ==" << endl;
        cout << "en zona segura " << contar(EVACUADO) << ", bajando " << contar(BAJANDO) << ", evacuando " << contar(EVACUAR)
             << ", esperando " << contar(ESPERAR) << ", atrapados " << contar(ATRAPADO)
             << ", no pueden evacuar " << noPuedenEvacuar() << ", colisiones " << met.colisiones << ", densidad max " << met.densidadMax << " pers/m2" << endl;
    }

    // Elige la animacion segun lo que hace el agente y la avanza. El ritmo sale de la
    // velocidad real para que los pies no patinen: ritmo = velocidad / avance del clip.
    void actualizarAnimaciones(float dt) {
        if (avatares.empty()) return;
        for (Agente* a : agentes) {
            Avatar* av = avatares[a->avatar];
            Animador* an = a->anim;
            // la velocidad se filtra y parar o arrancar usa dos umbrales: asi no parpadea entre animaciones
            an->rapidez += (glm::length(a->vel) - an->rapidez) * min(1.0f, 6.0f * dt);
            float v = an->rapidez, ritmo = 1.0f;
            bool andaba = an->clip() == av->caminar;
            Clip* c = av->reposo;
            if (a->tendido()) c = av->reposo;
            else if (a->girando) c = av->giro;
            else if (v > (andaba ? 0.15f : 0.3f)) c = av->caminar;
            else if (a->estado == ADVERTIR || a->estado == ESPERAR || a->estado == ATRAPADO) c = av->reaccion;
            else if (a->estado == EVACUADO && escenario) c = av->reaccion;   // a salvo, pero asustados

            an->poner(c, c == av->reaccion ? a->id * 1.3f : c == av->reposo ? a->id * 0.7f : 0.0f);
            if (c == av->caminar) {
                // de 1.6 a 3.8 m/s se pasa de caminar a correr (en medio queda un trote)
                float objetivo = glm::smoothstep(1.6f, 3.8f, v);
                an->carrera += (objetivo - an->carrera) * min(1.0f, 4.0f * dt);
                ritmo = an->pasoPara(v);
            }
            // se sienta o se levanta de a pocos
            an->sentado += ((a->enSilla ? 1.0f : 0.0f) - an->sentado) * min(1.0f, 3.5f * dt);
            // en cuclillas mientras lo levanta; en el ultimo medio segundo se incorporan los dos
            float cuclillas = a->tAyuda > 0 && a->tAyuda < 2.2f ? 1.0f : 0.0f;
            an->agachado += (cuclillas - an->agachado) * min(1.0f, 4.0f * dt);
            if (a->enSilla) { c = av->reposo; an->poner(c, a->id * 0.7f); }
            an->ritmo = ritmo;
            an->avanzar(dt, pausa ? 0.0f : ritmo);
            a->anim->calcular();
        }
    }

    void dibujarAgentes(Shader& sh, bool conMaterial) {
        sh.setInt("conHuesos", 1);
        for (Agente* a : agentes) {
            glm::mat4 M = a->getModelo(1.0f);
            sh.setMat4("modelo", M);
            sh.setMat4v("huesos", a->anim->paleta);
            if (conMaterial) {
                const ModeloAnimado& m = avatares[a->avatar]->modelo;
                sh.setMat4("geoAModelo", m.geoAModelo);
                sh.setVec4("boca", glm::vec4(m.bocaCentro, m.bocaAncho));
                sh.setFloat("bocaAbre", a->anim->habla.hablando() || a->anim->habla.mandibula > 0.3f
                            ? glm::clamp(a->anim->habla.mandibula / 9.0f, 0.0f, 1.0f) : 0.0f);
            }
            if (conMaterial) {
                sh.setMat3("matNormal", glm::mat3(glm::transpose(glm::inverse(M))));
                sh.setFloat("resalte", a == seleccionado ? 0.6f : 0.0f);
            }
            avatares[a->avatar]->modelo.dibujar(sh, conMaterial);
        }
        sh.setInt("conHuesos", 0);
        if (conMaterial) sh.setFloat("resalte", 0.0f);
    }

    void dibujarSombra(Shader& sh, Malla* cubo) {
        dibujarAgentes(sh, false);
        if (escenario) escenario->dibujarSombra(sh, cubo);
    }

    void dibujar(Shader& sh, Malla* cubo, Lineas& lin, bool verGrilla, bool verRutas, bool verEstados) {
        dibujarAgentes(sh, true);

        Material luzSalida("salida", glm::vec3(0.1f, 1.0f, 0.3f));
        luzSalida.emisivo = 2.0f;
        luzSalida.aplicar(sh);
        for (glm::vec3 s : salidas) {
            glm::mat4 M = glm::scale(glm::translate(glm::mat4(1.0f), s + glm::vec3(0, 1.9f, 0)), glm::vec3(0.5f, 0.15f, 0.5f));
            sh.setMat4("modelo", M);
            cubo->dibujar();
            lin.cuadrado(s + glm::vec3(0, 0.03f, 0), 1.0f, glm::vec3(0, 1, 0.3f));
            lin.cuadrado(s + glm::vec3(0, 0.03f, 0), 0.6f, glm::vec3(0, 1, 0.3f));
        }
        if (escenario) escenario->dibujar(sh, cubo, lin);

        for (Agente* a : agentes) {
            // aro en el piso con el color del estado
            if (verEstados) lin.circulo(a->pos + glm::vec3(0, 0.04f, 0), 0.32f, a->colorEstado());
            if (a == seleccionado) lin.circulo(a->pos + glm::vec3(0, 0.04f, 0), 0.5f, glm::vec3(1, 1, 0));
            if (verRutas && a->iRuta < a->ruta.size()) {
                glm::vec3 c = a->colorEstado() * 0.8f + glm::vec3(0.2f);
                glm::vec3 prev = a->pos + glm::vec3(0, 0.06f, 0);
                for (size_t i = a->iRuta; i < a->ruta.size(); i++) {
                    glm::vec3 p = a->ruta[i] + glm::vec3(0, 0.06f, 0);
                    lin.linea(prev, p, c);
                    prev = p;
                }
            }
        }

        if (verGrilla)
            for (int c = 0; c < nav.total(); c++) {
                if (!nav.haySuelo(c)) continue;
                glm::vec3 p = nav.centro(c) + glm::vec3(0, 0.03f, 0);
                if (nav.esDinamico(c)) lin.cuadrado(p, nav.tam * 0.8f, glm::vec3(1, 0, 0));
                else if (nav.esFijo(c)) lin.cuadrado(p, nav.tam * 0.7f, glm::vec3(0.45f));
                else if (nav.costo(c) > 0.5f) lin.cuadrado(p, nav.tam * 0.5f, glm::vec3(1, 0.6f, 0));
                else lin.cuadrado(p, nav.tam * 0.15f, glm::vec3(0.2f, 0.7f, 0.3f));
            }
    }
};

#endif

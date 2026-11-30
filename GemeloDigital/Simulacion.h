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
            if (a->estado == EVACUADO) continue;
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
            if (!h->herido || h->lider || h->estado == EVACUADO) continue;
            bool yaAsignado = false;
            for (Agente* b : agentes) if (b->asistido == h) yaAsignado = true;
            float d = glm::length(h->pos - desde);
            if (!yaAsignado && d < dMin) { dMin = d; m = h; }
        }
        return m;
    }

    void llegarSalida(Agente* a) {
        if (a->brigadista) {
            // entrega a quien traia y, si queda otro herido, vuelve por el
            for (Agente* h : agentes)
                if (h->lider == a && h->estado != EVACUADO) {
                    h->salida = a->salida;
                    llegarSalida(h);
                }
            a->asistido = heridoSinAyuda(a->pos);
            if (a->asistido) {
                a->cambiarEstado(AUXILIAR);
                a->ruta.clear();
                met.evento(tEscenario, a->nombre + " vuelve por " + a->asistido->nombre);
                return;
            }
        }
        a->cambiarEstado(EVACUADO);
        a->tEvacuado = tEscenario;
        a->vel = glm::vec3(0);
        met.evento(tEscenario, a->nombre + " evacuado por " + nombresSalidas[a->salida]);
    }

    void actualizarHerido(Agente* h, float dt, float factor) {
        if (!h->lider) return;   // no puede moverse solo
        Agente* l = h->lider;
        if (l->estado == EVACUADO) {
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

        float factor = escenario ? escenario->factorVelocidad(a->pos) : 1.0f;
        int k = idxDensidad(a->pos);
        // velocidad baja con la densidad (simplificacion lineal, tope en ~5 pers/m2)
        if (k >= 0) factor *= max(0.2f, 1.0f - (densidad[k] - 1) / 5.0f);

        // en emergencia se corre; quien lleva a un herido va mas lento
        bool acompania = false;
        for (Agente* h : agentes) if (h->lider == a && h->estado != EVACUADO) acompania = true;
        a->prisa = (escenario && a->estado != EXPLORAR) ? (acompania || a->herido ? 1.2f : 1.9f) : 1.0f;

        if (a->herido) { actualizarHerido(a, dt, factor); return; }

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
            if (glm::length(a->pos - a->asistido->pos) < 1.0f) {
                a->asistido->lider = a;
                met.evento(tEscenario, a->nombre + " recogio a " + a->asistido->nombre);
                a->asistido = NULL;
                a->cambiarEstado(EVACUAR);
                a->ruta.clear();
            }
            break;

        case EVACUAR:
            if (a->ruta.empty() || a->versionRuta != nav.version) {
                if (!planEvacuacion(a)) {
                    a->cambiarEstado(ESPERAR);
                    met.evento(tEscenario, a->nombre + " sin ruta disponible, espera");
                    break;
                }
            }
            if (a->llego()) {
                if (glm::length(a->pos - salidas[a->salida]) < 0.9f) { llegarSalida(a); return; }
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
        a->mover(dt, a->siguientePunto(), factor, agentes, nav);
    }

    void resolverColisiones() {
        for (size_t i = 0; i < agentes.size(); i++)
            for (size_t j = i + 1; j < agentes.size(); j++) {
                Agente *a = agentes[i], *b = agentes[j];
                if (a->estado == EVACUADO || b->estado == EVACUADO) continue;
                glm::vec3 d = b->pos - a->pos;
                d.y = 0;
                float L = glm::length(d), minD = a->radio + b->radio;
                pair<int, int> par(a->id, b->id);
                if (L < minD && L > 1e-4f) {
                    // se separan la mitad cada uno, sin meterse en pared
                    glm::vec3 emp = d / L * (minD - L) * 0.5f;
                    if (nav.libre(a->pos - emp)) a->pos -= emp;
                    if (nav.libre(b->pos + emp)) b->pos += emp;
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

        pasilloIni = glm::vec3(c.x, 0, escena.pasilloMax.z - 4.0f);
        pasilloFin = glm::vec3(c.x, 0, escena.pasilloMin.z + 8.0f);
        // paso que se traba en la evacuacion: la puerta del aula mas grande
        pasoTrabado = c;
        for (Puerta& p : escena.puertas) if (p.ambiente == "Info_3") pasoTrabado = p.pos;
        reiniciar(n);
    }

    void reiniciar(int n) {
        terminarEscenario();
        for (Agente* a : agentes) { delete a->anim; delete a; }
        agentes.clear();
        enContacto.clear();
        seleccionado = NULL;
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
        if (n > 0) {
            agentes[0]->brigadista = true;
            agentes[0]->nombre = avatares.empty() ? "Brigadista" : "Brigadista (" + avatares[0]->nombre + ")";
        }
        for (int i = 1; i <= 2 && i < n; i++) { agentes[i]->herido = true; agentes[i]->nombre = "Herido " + to_string(i); }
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
        met.reiniciar();
        if (e->luz()) escena.luces.push_back(e->luz());
        if (e->cortaLuz() && !escena.apagon) escena.alternarApagon();
        aplicarDinamico();
        e->mapaCambio = false;

        for (Agente* a : agentes) {
            if (a->estado == EVACUADO || a->herido) continue;
            a->manual = false;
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

    void moverAgente(Agente* a, glm::vec3 destino) {
        a->manual = true;
        a->destinoManual = destino;
        a->cambiarEstado(EXPLORAR);
        a->ponerRuta(nav.buscar(a->pos, destino), nav.version);
        met.evento(tSim, a->nombre + " -> (" + to_string(destino.x).substr(0, 5) + ", " + to_string(destino.z).substr(0, 5) + ")");
    }

    Agente* masLejanoDeSalida() {
        Agente* m = NULL;
        float peor = -1;
        for (Agente* a : agentes) {
            if (a->estado == EVACUADO) continue;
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
            if (a->estado == ATRAPADO || (a->herido && !a->lider && a->estado != EVACUADO)) c++;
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
        for (Agente* a : agentes) actualizarAgente(a, dt);
        resolverColisiones();
    }

    void exportarMetricas() {
        string n = escenario ? escenario->nombre : "libre";
        string p = escenario ? escenario->parametros() : "-";
        met.exportar(n, p, tEscenario, agentes, nombresSalidas);
    }

    void resumen() {
        cout << "\n== Estado t=" << tEscenario << " s | " << (escenario ? escenario->nombre : "sin emergencia") << " ==" << endl;
        cout << "evacuados " << contar(EVACUADO) << ", evacuando " << contar(EVACUAR)
             << ", esperando " << contar(ESPERAR) << ", atrapados " << contar(ATRAPADO)
             << ", no pueden evacuar " << noPuedenEvacuar() << ", colisiones " << met.colisiones << ", densidad max " << met.densidadMax << " pers/m2" << endl;
    }

    // Elige la animacion segun lo que hace el agente y la avanza. El ritmo sale de la
    // velocidad real para que los pies no patinen: ritmo = velocidad / avance del clip.
    void actualizarAnimaciones(float dt) {
        if (avatares.empty()) return;
        for (Agente* a : agentes) {
            if (a->estado == EVACUADO) continue;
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

            an->poner(c, c == av->reaccion ? a->id * 1.3f : c == av->reposo ? a->id * 0.7f : 0.0f);
            if (c == av->caminar) {
                // de 1.6 a 3.8 m/s se pasa de caminar a correr (en medio queda un trote)
                float objetivo = glm::smoothstep(1.6f, 3.8f, v);
                an->carrera += (objetivo - an->carrera) * min(1.0f, 4.0f * dt);
                ritmo = an->pasoPara(v);
            }
            an->ritmo = ritmo;
            an->avanzar(dt, pausa ? 0.0f : ritmo);
            a->anim->calcular();
        }
    }

    void dibujarAgentes(Shader& sh, bool conMaterial) {
        sh.setInt("conHuesos", 1);
        for (Agente* a : agentes) {
            if (a->estado == EVACUADO) continue;
            glm::mat4 M = a->getModelo(1.0f);
            sh.setMat4("modelo", M);
            sh.setMat4v("huesos", a->anim->paleta);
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
            if (a->estado == EVACUADO) continue;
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

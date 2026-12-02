#ifndef ORDENES_H
#define ORDENES_H

#include "Simulacion.h"
#include <chrono>
#include <fstream>
#include <sstream>

// Ordenes del usuario en lenguaje natural, sin Internet. El flujo es: texto -> intencion y parametros ->
// validacion -> el motor la ejecuta y calcula -> respuesta armada solo con datos del motor (la dice el avatar).
// El texto puede venir del teclado; la voz (STT) o un modelo de lenguaje se conectan en el mismo punto:
// solo tienen que entregar el texto o la intencion, y la validacion de aqui sigue siendo obligatoria.
enum Intencion { NINGUNA, MOVER, DETENER, SEGUIR, INSPECCIONAR, LOCALIZAR, EVACUAR_TODOS, BLOQUEAR, LUCES, ESTADO,
                 COMPARAR, SIMULAR, REPETIR };

struct Orden {
    Intencion intencion;
    string texto;            // la parte de la frase que la produjo, ya normalizada
};

class Ordenes {
private:
    Simulacion& sim;
    Escena& escena;
    string ultima;           // ultima respuesta, para repetirla

    static const char* nombreIntencion(int i) {
        const char* n[] = { "ninguna", "moverse", "detenerse", "seguir", "inspeccionar", "localizar", "evacuar",
                            "bloquear_ruta", "luces", "consultar_estado", "comparar_rutas", "simular", "repetir" };
        return n[i];
    }

    static bool tiene(const string& t, const char* palabras) {      // alguna de las palabras o frases (separadas por |)
        string lista = palabras, p;
        stringstream ss(lista);
        while (getline(ss, p, '|'))
            if ((" " + t + " ").find(" " + p) != string::npos) return true;
        return false;
    }

    static string num(float v) {
        stringstream ss;
        ss << fixed << setprecision(1) << v;
        return ss.str();
    }

    // minusculas, sin tildes (en UTF-8 o en la pagina de Windows) y sin signos
    static string normalizar(const string& s) {
        string r;
        for (size_t i = 0; i < s.size(); i++) {
            unsigned char c = s[i];
            if (c == 0xC3 && i + 1 < s.size()) c = (unsigned char)s[++i] + 0x40;   // UTF-8 -> Latin-1
            char o;
            if (c == 0xE1 || c == 0xC1) o = 'a';
            else if (c == 0xE9 || c == 0xC9) o = 'e';
            else if (c == 0xED || c == 0xCD) o = 'i';
            else if (c == 0xF3 || c == 0xD3) o = 'o';
            else if (c == 0xFA || c == 0xDA || c == 0xFC) o = 'u';
            else if (c == 0xF1 || c == 0xD1) o = 'n';
            else if (c == ',' || c == '.' || c == ';') o = ',';
            else if (c < 128 && (isalnum(c) || c == '_')) o = tolower(c);
            else o = ' ';
            if (o == '_') o = ' ';
            if (o == ',') {                          // la coma queda como palabra aparte: separa ordenes
                if (!r.empty() && r.back() != ' ') r += ' ';
                r += ", ";
                continue;
            }
            if (o == ' ' && (r.empty() || r.back() == ' ')) continue;
            r += o;
        }
        return r;
    }

    static Intencion clasificar(const string& t) {
        if (tiene(t, "repite|repetir|otra vez|que dijiste")) return REPETIR;
        if (tiene(t, "simula|provoca|inicia un|inicia el|hay un incendio|se ha producido|hay un sismo|terremoto")) return SIMULAR;
        if (tiene(t, "detente|detener|alto|quieto|no te muevas|cancela|parate|deja de")) return DETENER;
        if (tiene(t, "compara las rutas|compara rutas|ruta alternativa|rutas alternativas|mejor ruta|otra ruta|que ruta")) return COMPARAR;
        if (tiene(t, "apaga|enciende|prende|activa las luces|activa las de emergencia|activa las luces de emergencia|apagon|luces")) return LUCES;
        if (tiene(t, "acompana|sigue|seguir|persigue|escolta|ve con|ve detras")) return SEGUIR;
        // "verifica si esta bloqueada" es inspeccionar: se mira antes que la orden de bloquear
        if (tiene(t, "verifica|revisa|inspecciona|comprueba|chequea|examina")) return INSPECCIONAR;
        if (tiene(t, "bloquea|bloquear|obstruye|pon una barrera|coloca una barrera|cierra el paso|cierra la")) return BLOQUEAR;
        if (tiene(t, "donde|localiza|ubica|posicion|ubicacion|encuentra a")) return LOCALIZAR;
        if (tiene(t, "estado|cuantos|cuantas|informe|reporte|resumen|situacion|como va|mayor riesgo")) return ESTADO;
        if (tiene(t, "evacua|evacuen|evacuar|desaloja|desalojen|salgan|todos afuera")) return EVACUAR_TODOS;
        if (tiene(t, "ve|vete|anda|camina|dirigete|muevete|corre|avanza|desplazate|entra|regresa|vuelve")) return MOVER;
        return NINGUNA;
    }

    // lugar nombrado en la frase: un ambiente del plano, la escalera o el pasillo. 'aviso' explica lo que se supuso
    bool lugar(const string& t, glm::vec3 desde, glm::vec3& p, string& nombre, string& aviso) {
        if (tiene(t, "escalera|salida|acceso principal|entrada")) { p = sim.salidas[0]; nombre = "la escalera de salida"; return true; }
        for (Zona& z : escena.zonas) {
            string n = normalizar(z.nombre);
            if (tiene(t, n.c_str())) { p = sim.nav.centro(sim.nav.libreCercana(z.centro())); nombre = n; return true; }
        }
        const char* genericos[][2] = { { "laboratorio", "laboratorio" }, { "aula", "info" }, { "salon", "info" }, { "oficina", "profe" } };
        for (auto& g : genericos)
            if (tiene(t, g[0])) {
                float mejor = 1e9f;
                int cuantos = 0;
                for (Zona& z : escena.zonas) {
                    string n = normalizar(z.nombre);
                    if (n.find(g[1]) == string::npos) continue;
                    cuantos++;
                    float d = glm::length(z.centro() - desde);
                    if (d < mejor) { mejor = d; nombre = n; p = sim.nav.centro(sim.nav.libreCercana(z.centro())); }
                }
                if (!cuantos) return false;
                if (cuantos > 1) aviso = "Hay " + to_string(cuantos) + " de ese tipo y no dijiste cual: tomo el mas cercano. ";
                return true;
            }
        if (tiene(t, "fondo")) { p = sim.nav.centro(sim.nav.libreCercana(glm::vec3(0, 0, escena.pasilloMin.z + 7))); nombre = "el fondo del pasillo"; return true; }
        if (tiene(t, "pasillo|corredor")) { p = sim.nav.centro(sim.nav.libreCercana(escena.centroPasillo())); nombre = "el pasillo"; return true; }
        return false;
    }

    string dondeEsta(Agente* a) {
        if (a->estado == EVACUADO) return "la zona segura";
        if (a->estado == BAJANDO) return "la escalera, bajando";
        for (Zona& z : escena.zonas) if (z.contiene(a->pos)) return normalizar(z.nombre);
        return a->pos.z > 0 ? "el descanso de la escalera" : "el pasillo";
    }

    string describirRuta(glm::vec3 desde) {
        stringstream ss;
        for (OpcionRuta& o : sim.compararRutas(desde)) {
            ss << "Ruta por la " << sim.nombresSalidas[o.salida] << ": ";
            if (!o.alcanzable) ss << "bloqueada. ";
            else ss << num(o.longitud) << " metros, costo " << num(o.costo) << ", A* reviso " << o.nodos << " celdas. ";
        }
        return ss.str();
    }

    bool puedeActuar(Agente* a, string& r) {
        if (a->fueraDelPiso()) { r = "No puedo: " + a->nombre + " ya salio del tercer piso."; return false; }
        if (a->herido) { r = "No puedo: " + a->nombre + " esta herido."; return false; }
        return true;
    }

    // los cuatro integrantes son los primeros agentes; 'pos' devuelve donde aparece su nombre en la frase
    int nombrado(const string& t, size_t& pos, int excepto = -1) {
        const char* alias[4][4] = { { "alonso", "alonzo", "", "" }, { "fernando", "fer", "", "" },
                                    { "sanguinetti", "sanguineti", "jean", "jan" }, { "charlie", "charly", "charli", "chary" } };
        string con = " " + t + " ";
        int quien = -1;
        pos = string::npos;
        // el orden de los avatares lo da la simulacion: se busca cada alias en el nombre del agente
        for (int g = 0; g < 4; g++)
            for (int k = 0; k < 4; k++) {
                if (!alias[g][k][0]) continue;
                size_t p = con.find(string(" ") + alias[g][k] + " ");
                if (p == string::npos || p >= pos) continue;
                for (int i = 0; i < 4 && i < (int)sim.agentes.size(); i++)
                    if (i != excepto && normalizar(sim.agentes[i]->nombre).find(alias[g][0]) != string::npos) { quien = i; pos = p; }
            }
        // otras formas en que el reconocimiento escribe "Jean" y "Sanguinetti"
        const char* mas[] = { "yan", "john", "gian", "shan", "yin", "jin", "sanguinety", "sanguinete", "sangineti" };
        for (const char* m : mas) {
            size_t p = con.find(string(" ") + m + " ");
            if (p == string::npos || p >= pos) continue;
            for (int i = 0; i < 4 && i < (int)sim.agentes.size(); i++)
                if (i != excepto && normalizar(sim.agentes[i]->nombre).find("sanguinetti") != string::npos) { quien = i; pos = p; }
        }
        return quien;
    }

    // respuestas sencillas sin Internet para preguntas que no son una orden
    string charlaLocal(const string& t, Agente* yo) {
        string soy = yo->brigadista ? "Alonso, el brigadista" : yo->nombre;
        if (tiene(t, "como te llamas|quien eres|tu nombre|presentate")) return "Soy " + soy + ", del grupo del gemelo digital.";
        if (tiene(t, "como estas|estas bien|tienes miedo|como te sientes"))
            return yo->herido ? "Me cai y estoy herido, necesito ayuda." : (sim.escenario ? "Estoy asustado, pero sigo las rutas de evacuacion." : "Estoy bien, atento a la clase.");
        if (tiene(t, "que haces|que estas haciendo"))
            return yo->enSilla ? "Estoy sentado en clase, tomando apuntes." : "Estoy en " + dondeEsta(yo) + ", en estado " + yo->nombreEstado() + ".";
        if (tiene(t, "hola|buenos dias|buenas")) return "Hola, soy " + soy + ". Dime que necesitas.";
        return "";
    }

    // ejecuta una orden ya validada y devuelve la respuesta. ok = false si se rechaza
    string ejecutar(const Orden& o, Agente* yo, bool& ok) {
        const string& t = o.texto;
        glm::vec3 p;
        string nombre, aviso, r;
        ok = false;
        switch (o.intencion) {
        case MOVER: {
            if (!puedeActuar(yo, r)) return r;
            if (!lugar(t, yo->pos, p, nombre, aviso)) return "Orden ambigua: no se a donde ir. Dime un ambiente, el pasillo o la escalera.";
            vector<glm::vec3> ruta = sim.nav.buscar(yo->pos, p);
            if (ruta.empty()) return aviso + "No puedo ir a " + nombre + ": no hay ruta libre.";
            yo->detenido = false;
            yo->sigue = NULL;
            sim.moverAgente(yo, p);
            ok = true;
            return aviso + "Voy " + (nombre.compare(0, 3, "el ") == 0 ? "al " + nombre.substr(3) : "a " + nombre) + ". La ruta mide " + num(Navegacion::longitud(ruta)) + " metros.";
        }
        case DETENER:
            if (!puedeActuar(yo, r)) return r;
            sim.detener(yo);
            ok = true;
            return "Me detengo y cancelo la orden anterior. Estoy en " + dondeEsta(yo) + ", x " + num(yo->pos.x) + ", z " + num(yo->pos.z) + ".";
        case SEGUIR: {
            if (!puedeActuar(yo, r)) return r;
            Agente* objetivo = NULL;
            if (tiene(t, "mas alejado|mas lejano|mas lejos")) objetivo = sim.masLejanoDeSalida();
            else if (tiene(t, "herido|caido"))
                for (Agente* a : sim.agentes) { if (a->herido && !a->fueraDelPiso()) objetivo = a; }
            else {
                size_t pn;
                int k2 = nombrado(t, pn, yo->id);
                if (k2 >= 0) objetivo = sim.agentes[k2];
                stringstream ss(t);
                string w;
                while (ss >> w)
                    if (isdigit(w[0])) { int k = atoi(w.c_str()); if (k >= 0 && k < (int)sim.agentes.size()) objetivo = sim.agentes[k]; }
            }
            if (!objetivo || objetivo == yo) return "Orden ambigua: dime a quien seguir (un numero de agente, el herido o el mas alejado).";
            if (objetivo->fueraDelPiso()) return objetivo->nombre + " ya salio del tercer piso.";
            sim.seguir(yo, objetivo);
            ok = true;
            return "Acompano a " + objetivo->nombre + ", que esta en " + dondeEsta(objetivo) + ". " + describirRuta(objetivo->pos)
                   + "Se usa la de menor costo, que suma la distancia y la penalizacion por peligro.";
        }
        case INSPECCIONAR: {
            if (!lugar(t, yo->pos, p, nombre, aviso)) return "Orden ambigua: dime que debo revisar.";
            vector<glm::vec3> ruta = sim.nav.buscar(yo->pos, p);
            bool irAlla = puedeActuar(yo, r) && !ruta.empty();
            if (irAlla && !tiene(t, "salida|escalera")) sim.moverAgente(yo, p);
            ok = true;
            return aviso + "Revise " + nombre + ": " + (ruta.empty() ? string("esta bloqueado, no hay ruta libre.")
                   : "esta libre, a " + num(Navegacion::longitud(ruta)) + " metros por la ruta actual.");
        }
        case LOCALIZAR: {
            Agente* a = yo;
            if (tiene(t, "mas alejado|mas lejano|mas lejos")) a = sim.masLejanoDeSalida();
            else if (tiene(t, "herido|caido")) {
                a = NULL;
                for (Agente* h : sim.agentes) if (h->herido && !h->fueraDelPiso()) a = h;
                if (!a) return "No hay ningun herido en el tercer piso.";
            }
            if (!a) return "No queda nadie en el tercer piso.";
            ok = true;
            return a->nombre + " esta en " + dondeEsta(a) + ", en las coordenadas x " + num(a->pos.x) + ", y " + num(a->pos.y)
                   + ", z " + num(a->pos.z) + ".";
        }
        case EVACUAR_TODOS:
            ok = true;
            if (sim.escenario) return "Ya hay una emergencia activa y la evacuacion esta en marcha.";
            sim.iniciarEscenario(sim.crearEvacuacion());
            return "Inicio la evacuacion de " + to_string(sim.agentes.size()) + " personas por la escalera.";
        case BLOQUEAR: {
            if (tiene(t, "salida|escalera|acceso principal"))
                return "Rechazo la orden: es la unica salida. Bloquearla dejaria a todos sin ruta de evacuacion.";
            if (tiene(t, "aqui|ese punto|este punto")) { p = *puntoElegido; nombre = "el punto elegido"; }
            else if (!lugar(t, yo->pos, p, nombre, aviso)) return "Orden ambigua: dime que ruta bloquear.";
            for (Puerta& pu : escena.puertas)                       // un ambiente se bloquea en su puerta
                if (normalizar(pu.ambiente) == nombre) { p = pu.pos; break; }
            alBloquear(p);
            ok = true;
            return aviso + "Puse una barrera en " + nombre + " y recalcule las rutas. " + describirRuta(yo->pos);
        }
        case LUCES: {
            bool quiereApagon = tiene(t, "apaga|apagon") ? true : (tiene(t, "enciende|prende|normales|restaura") ? false : !escena.apagon);
            if (tiene(t, "activa las de emergencia|activa las luces de emergencia|de emergencia")) quiereApagon = true;
            if (quiereApagon != escena.apagon) escena.alternarApagon();
            int normales = 0, emergencia = 0;
            for (Luz* l : escena.luces)
                if (l->encendida) (l->deEmergencia ? emergencia : normales)++;
            ok = true;
            return string(escena.apagon ? "Apague las luces principales y active las de emergencia. " : "Encendi las luces principales. ")
                   + "Quedan " + to_string(normales) + " luces normales y " + to_string(emergencia) + " de emergencia encendidas. La luz ambiental pasa de "
                   + (escena.apagon ? "0.20 a 0.02." : "0.02 a 0.20.");
        }
        case ESTADO: {
            ok = true;
            Agente* lejos = sim.masLejanoDeSalida();
            r = "Emergencia: " + string(sim.escenario ? sim.escenario->nombre : "ninguna") + ", tiempo " + num(sim.tEscenario)
                + " segundos. En zona segura " + to_string(sim.contar(EVACUADO)) + " de " + to_string(sim.agentes.size())
                + ", bajando " + to_string(sim.contar(BAJANDO)) + ", atrapados " + to_string(sim.contar(ATRAPADO))
                + ", no pueden evacuar " + to_string(sim.noPuedenEvacuar()) + ".";
            if (lejos) r += " La persona en mayor riesgo por distancia es " + lejos->nombre + ", en " + dondeEsta(lejos) + ".";
            return r;
        }
        case COMPARAR: {
            Agente* a = yo->fueraDelPiso() ? sim.masLejanoDeSalida() : yo;
            if (!a) return "No queda nadie en el tercer piso.";
            ok = true;
            return "Desde la posicion de " + a->nombre + ". " + describirRuta(a->pos);
        }
        case SIMULAR: {
            ok = true;
            if (tiene(t, "sismo|terremoto|temblor")) { alSimular(1, p); return "Inicio un sismo: caen escombros, se corta la luz y se recalculan las rutas."; }
            if (tiene(t, "incendio|fuego")) {
                if (!lugar(t, yo->pos, p, nombre, aviso)) { p = *puntoElegido; nombre = "el punto elegido"; }
                // el foco se pone a unos metros de la escalera, dentro del pasillo
                if (nombre == "la escalera de salida") p = glm::vec3(0, 0, -5.0f);
                alSimular(0, p);
                return aviso + "Inicio un incendio cerca de " + nombre + ". Ahora mismo no pueden evacuar "
                       + to_string(sim.noPuedenEvacuar()) + " personas; preguntame el estado mas adelante.";
            }
            if (tiene(t, "evacuacion")) { alSimular(2, p); return "Inicio un simulacro de evacuacion."; }
            ok = false;
            return "Orden ambigua: puedo simular un incendio, un sismo o una evacuacion.";
        }
        case REPETIR:
            ok = !ultima.empty();
            return ok ? ultima : "Todavia no he dado ninguna respuesta.";
        default:
            return "No entendi la orden. Puedo moverme, detenerme, seguir, inspeccionar, localizar, evacuar, bloquear una ruta, "
                   "manejar las luces, informar el estado y comparar rutas.";
        }
    }

public:
    // acciones que tocan el dibujo las pone main.cpp (barrera con su ray tracing; escenario con sus particulas)
    void (*alBloquear)(glm::vec3);
    void (*alSimular)(int, glm::vec3);       // 0 incendio, 1 sismo, 2 evacuacion
    const glm::vec3* puntoElegido;           // ultimo clic en el piso

    Ordenes(Simulacion& s, Escena& e) : sim(s), escena(e), alBloquear(NULL), alSimular(NULL), puntoElegido(NULL) {}

    // datos reales de los cuatro, para que Gemini responda preguntas sin inventar
    string fichas() {
        string r;
        for (int i = 0; i < 4 && i < (int)sim.agentes.size(); i++) {
            Agente* a = sim.agentes[i];
            vector<glm::vec3> ruta = a->fueraDelPiso() ? vector<glm::vec3>() : sim.nav.buscar(a->pos, sim.salidas[0]);
            r += a->nombre + ": esta en " + dondeEsta(a) + ", estado " + (a->enSilla ? "sentado en clase" : a->nombreEstado())
                 + (a->herido ? ", herido" : "") + (ruta.empty() ? string("") : ", a " + num(Navegacion::longitud(ruta)) + " metros de la escalera") + ". ";
        }
        r += "En zona segura " + to_string(sim.contar(EVACUADO)) + ", atrapados " + to_string(sim.contar(ATRAPADO)) + ".";
        return r;
    }

    string conNombre(const string& dicho, const string& orden) {
        size_t pn;
        int quien = nombrado(normalizar(dicho), pn);
        if (quien < 0 || pn > 24) return orden;
        return (quien == 0 ? string("Alonso") : sim.agentes[quien]->nombre) + ", " + orden;
    }

    // pregunta libre respondida por Gemini con los datos de las fichas: la dice el personaje nombrado
    string conversar(const string& dicho, const string& respuesta) {
        size_t pn;
        int quien = nombrado(normalizar(dicho), pn);
        if (quien >= 0) sim.seleccionado = sim.agentes[quien];
        Agente* yo = sim.seleccionado ? sim.seleccionado : sim.agentes[0];
        ultima = respuesta;
        cout << "\nUsuario: " << dicho << "\n[intencion: conversar]\n" << yo->nombre << ": " << respuesta << endl;
        return respuesta;
    }

    // divide la frase en ordenes (", y luego ..."), valida y ejecuta cada una y devuelve la respuesta completa
    string atender(const string& dicho) {
        auto inicio = chrono::steady_clock::now();
        string t = normalizar(dicho), parte, palabra;
        vector<Orden> lista;
        vector<string> partes;
        stringstream ss(t);
        while (ss >> palabra) {
            bool corta = palabra == "y" || palabra == "luego" || palabra == "despues" || palabra == ",";
            if (!corta) parte += (parte.empty() ? "" : " ") + palabra;
            if (corta && !parte.empty()) { partes.push_back(parte); parte.clear(); }
        }
        if (!parte.empty()) partes.push_back(parte);
        for (const string& q : partes) {
            Intencion i = clasificar(q);
            if (i != NINGUNA && !lista.empty() && lista.back().intencion == i) lista.back().texto += " " + q;
            else if (i != NINGUNA) lista.push_back({ i, q });
            else if (!lista.empty()) lista.back().texto += " " + q;      // complemento de la orden anterior
        }

        // responde quien sea nombrado; si no se nombra a nadie, el ultimo con quien se hablo (o el brigadista)
        size_t pn;
        int quien = nombrado(t, pn);
        if (quien >= 0 && pn <= 24) sim.seleccionado = sim.agentes[quien];     // el nombre va al comienzo
        Agente* yo = sim.seleccionado ? sim.seleccionado : sim.agentes[0];
        string respuesta, intenciones, resultado;
        if (lista.empty()) lista.push_back({ NINGUNA, t });
        for (const Orden& o : lista) {
            bool ok = false;
            string r = o.intencion == NINGUNA ? charlaLocal(o.texto, yo) : string();
            if (!r.empty()) ok = true;
            else r = ejecutar(o, yo, ok);
            respuesta += (respuesta.empty() ? "" : " ") + r;
            intenciones += string(intenciones.empty() ? "" : "+") + nombreIntencion(o.intencion);
            resultado += ok ? "ejecutada " : "rechazada ";
        }
        if (lista[0].intencion != REPETIR) ultima = respuesta;
        double ms = chrono::duration<double, milli>(chrono::steady_clock::now() - inicio).count();

        cout << "\nUsuario: " << dicho << "\n[intencion: " << intenciones << " | " << resultado << "| " << fixed << setprecision(2)
             << ms << " ms]\n" << yo->nombre << ": " << respuesta << endl;
        // registro que pide el enunciado: transcripcion, intencion, parametros, tiempo y resultado
        bool nuevo = !ifstream("registro_voz.csv").good();
        ofstream reg("registro_voz.csv", ios::app);
        if (nuevo) reg << "t_s,transcripcion,intencion,parametros,ms,resultado,respuesta\n";
        reg << sim.tSim << ",\"" << dicho << "\"," << intenciones << ",\"" << t << "\"," << ms << "," << resultado << ",\"" << respuesta << "\"\n";
        if (yo->anim) yo->anim->habla.decir(respuesta);      // los labios siguen el texto de la respuesta
        return respuesta;
    }
};

#endif

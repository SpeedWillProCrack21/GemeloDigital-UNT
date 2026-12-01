#include <glad/gl.h>
#include <GLFW/glfw3.h>
#include "Shader.h"
#include "Camara.h"
#include "Escena.h"
#include "Sombras.h"
#include "Simulacion.h"
#include "Selector.h"
#include "Gizmo.h"
#include "InspectorVertices.h"
#include "TrazadoRayos.h"
#include "Campus.h"
#include "Cielo.h"
#include "Ordenes.h"
#include "Voz.h"
#include <direct.h>

int ancho = 1280, alto = 720;
const int NUM_AGENTES = 45;

Escena escena;
Campus campus;                     // exterior de la universidad (F8)
Campus entorno;                    // el mismo campus como paisaje alrededor del pabellon
bool hayEntorno = false;
Cielo cielo;
int camPatio = -1;                 // vista a ras de suelo desde el patio (7)
vector<float> fotosPatio;          // --foto-patio s
int camCampus = -1;                // indice de su camara en la lista
int camAntes = 0;                  // camara a la que se vuelve al salir del campus
int camBajada = -1;                // vista de corte de la escalera (6)
vector<float> fotosBajada;         // --foto-bajada s: captura de la vista de corte a los s del escenario
Simulacion sim(escena);
vector<Avatar*> avatares;          // integrantes escaneados; el primero es el brigadista
Sombras sombras;
Particulas particulas;
Lineas lineas;
BVH bvh;

vector<Camara*> camaras;
int camActual = 0;
CamaraSeguimiento* camSeg;
CamaraInspeccion* camIns;

InspectorVertices inspector;
Selector selector;
Gizmo gizmo;
Objeto* objSel = NULL;
glm::vec3 ultimoPunto(0, 0, -20);
Ordenes ordenes(sim, escena);      // interprete de ordenes escritas (despues, tambien de voz)
Voz voz;                           // microfono, Gemini y voz de respuesta
int hablante = 0;                  // agente que responde
bool conLabios = true;             // F11: labios sincronizados con el audio o solo estimados por el texto
bool conVoz = true;
string audioPrueba;                // --voz-wav archivo: usa un audio en vez del microfono
string avisoVoz;                   // lo que se muestra en el titulo
bool escribiendo = false;          // ENTER abre la caja de ordenes en el titulo de la ventana
string textoOrden, ultimaRespuesta;
vector<string> ordenesAuto;        // --orden "texto": se atienden una cada 2 s (pruebas reproducibles)
glm::vec3 golpeRayo;

bool verGrilla = false, verRutas = true, verNormales = false, verFrustum = false, verEstados = true, verSombras = true;
int modoTrazado = 1;      // K: 0 sin rayos, 1 sombras precalculadas + reflejo, 2 sombras por pixel + reflejo
float fpsActual = 0;
GLuint fboReflejo = 0, texReflejo = 0, rboReflejo = 0;   // reflejos a media resolucion
bool arrastrando = false;
bool pedirCaptura = false;
bool verCampusAlInicio = false;    // con --campus: empieza afuera, frente a la facultad
int autoCaptura = -1;     // con --capturas: camara que toca guardar
string escenarioAuto;     // --escenario incendio|sismo|evacuacion: experimento reproducible
float duracionAuto = 0;   // --duracion s: exporta metricas y cierra
double ratonX = 0, ratonY = 0;

// BVH de la geometria fija y volumen de visibilidad de las luces (rayos de sombra precalculados)
void rehacerTrazado() {
    double t0 = glfwGetTime();
    bvh.construir(escena.objetos);
    vector<glm::vec3> pos;
    vector<bool> puntual;
    for (Luz* l : escena.luces) {
        LuzPuntual* p = dynamic_cast<LuzPuntual*>(l);
        pos.push_back(p ? p->posicion : glm::vec3(0));
        puntual.push_back(p != NULL);
    }
    // desde el primer piso, para que las luces de la escalera tengan sus sombras
    glm::vec3 mn(escena.limMin.x, min(escena.limMin.y, -0.6f), escena.limMin.z), mx(escena.limMax.x, escena.ALTURA_TECHO + 0.7f, escena.limMax.z);
    bvh.calcularVisibilidad(pos, puntual, mn, mx, 0.4f);
    bvh.iluminarTriangulos(escena.luces);
    cout << "Ray tracing precalculado en " << glfwGetTime() - t0 << " s" << endl;
}

void ayuda() {
    cout << "\n------------------------------ CONTROLES ------------------------------" << endl;
    cout << " Camaras: 1 libre, 2 orbital, 3 cenital, 4 seguimiento, 5 inspeccion" << endl;
    cout << " P perspectiva/orto | clic der + arrastrar: girar | WASD QE | rueda" << endl;
    cout << " Clic izq: seleccionar (ray casting) | Shift+clic: mover agente ahi" << endl;
    cout << " F1 incendio en el ultimo punto | F2 sismo | F3 evacuacion" << endl;
    cout << " F4 terminar emergencia | F5 reiniciar | F6 exportar metricas" << endl;
    cout << " B barrera en el ultimo punto | C comparar rutas | M estado | ESPACIO pausa" << endl;
    cout << " L apagon | I inspector de vertices | TAB objeto siguiente" << endl;
    cout << " Gizmo: G mover, R rotar, T escalar, X/Y/Z eje, +/- aplicar" << endl;
    cout << " Ver: V grilla, U rutas, N normales, F frustum, O aros de estado, J sombras, K ray tracing" << endl;
    cout << " F7 el agente seleccionado dice una frase de prueba (visemas) | 6 ver la bajada | 7 patio | ENTER escribir una orden | F9 hablar, F10 cancelar, F11 labios | F8 exterior (campus) | F12 guardar captura en capturas/" << endl;
    cout << "----------------------------------------------------------------------" << endl;
}

// se mira sin techo cuando la camara esta por encima de el
bool sinTecho() { return camaras[camActual]->getPosicion().y > escena.ALTURA_TECHO + 0.3f; }

void actualizarTitulo(GLFWwindow* w, float fps) {
    fpsActual = fps;
    Camara* c = camaras[camActual];
    char buf[256];
    snprintf(buf, sizeof(buf), "Gemelo Digital | %s %s | %s t=%.1fs | evacuados %d/%d | atrapados %d | %.0f fps%s%s",
             c->nombre.c_str(), c->ortografica ? "[orto]" : "[persp]",
             sim.escenario ? sim.escenario->nombre.c_str() : "Normal", sim.tEscenario,
             sim.contar(EVACUADO), (int)sim.agentes.size(), sim.contar(ATRAPADO), fps, modoTrazado == 2 ? " | RT calidad" : (modoTrazado == 1 ? " | RT" : ""), sim.pausa ? " | PAUSA" : "");
    glfwSetWindowTitle(w, buf);
}

void seleccionarObjeto(Objeto* o) {
    objSel = o;
    glm::vec3 mn, mx;
    o->cajaMundo(mn, mx);
    camIns->enfocar((mn + mx) * 0.5f, min(glm::length(mx - mn) * 0.5f, 6.0f));
}

void clicIzquierdo(GLFWwindow* w, double x, double y) {
    Camara* cam = camaras[camActual];
    Rayo r = selector.desdeClic(x, y, ancho, alto, cam->getVista(), cam->getProyeccion((float)ancho / alto), true);
    float corte = sinTecho() ? escena.ALTURA_TECHO : 1e9f;

    float tMin = 1e9f;
    int tri = -1, tipo = -1, cual = -1, probados = 0;
    for (size_t i = 0; i < escena.objetos.size(); i++) {
        Objeto* o = escena.objetos[i];
        glm::vec3 mn, mx;
        o->cajaMundo(mn, mx);
        if (!selector.caja(r, mn, mx, tMin)) continue;
        probados++;
        if (selector.probarMalla(r, o->getModelo(), o->malla, tMin, tri, corte)) { tipo = 0; cual = i; }
    }
    for (size_t i = 0; i < sim.agentes.size(); i++) {
        if (sim.agentes[i]->estado == EVACUADO) continue;
        if (selector.probarMalla(r, sim.agentes[i]->getCaja(), escena.getCubo(), tMin, tri)) { tipo = 1; cual = i; }
    }
    cout << "cajas envolventes: " << probados << " de " << escena.objetos.size() << " objetos pasan a prueba de triangulos" << endl;

    if (tipo < 0) {
        cout << "El rayo no toca nada" << endl;
        golpeRayo = r.origen + r.dir * 50.0f;
        return;
    }
    glm::vec3 p = r.origen + r.dir * tMin;
    golpeRayo = p;
    ultimoPunto = glm::vec3(p.x, 0, p.z);
    cout << "t = " << tMin << "  punto = (" << p.x << ", " << p.y << ", " << p.z << ")  triangulo " << tri << endl;

    bool shift = glfwGetKey(w, GLFW_KEY_LEFT_SHIFT) == GLFW_PRESS;
    if (shift && sim.seleccionado) {
        sim.moverAgente(sim.seleccionado, ultimoPunto);
        return;
    }

    if (tipo == 1) {
        Agente* a = sim.agentes[cual];
        sim.seleccionado = a;
        camSeg->seguir(&a->pos, &a->rumbo);
        cout << "Agente: " << a->nombre << " | estado " << a->nombreEstado() << " | recorrido " << a->distancia << " m" << endl;
    } else {
        seleccionarObjeto(escena.objetos[cual]);
        cout << "Objeto: " << objSel->nombre << " (#" << cual << ", material " << objSel->material->nombre << ")" << endl;
    }
}

// textura de color y buffer de profundidad a la mitad del tamano de la ventana
void crearReflejo() {
    if (!fboReflejo) {
        glGenFramebuffers(1, &fboReflejo);
        glGenTextures(1, &texReflejo);
        glGenRenderbuffers(1, &rboReflejo);
    }
    int w = max(1, ancho / 2), h = max(1, alto / 2);
    glBindTexture(GL_TEXTURE_2D, texReflejo);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA16F, w, h, 0, GL_RGBA, GL_FLOAT, NULL);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glBindRenderbuffer(GL_RENDERBUFFER, rboReflejo);
    glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT24, w, h);
    glBindFramebuffer(GL_FRAMEBUFFER, fboReflejo);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, texReflejo, 0);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, rboReflejo);
    glBindFramebuffer(GL_FRAMEBUFFER, 0);
}

void alCambiarTamanio(GLFWwindow* w, int an, int al) {
    if (al == 0) return;
    ancho = an;
    alto = al;
    glViewport(0, 0, an, al);
    crearReflejo();
}

void aplicarGizmo(float signo) {
    if (!objSel) { cout << "Selecciona un objeto con clic" << endl; return; }
    gizmo.aplicar(objSel, signo);
    if (objSel->obstaculo) sim.reconstruirMapa();   // el obstaculo cambio: rutas nuevas
    rehacerTrazado();                               // y los rayos tienen que verlo donde quedo
}

// la camara de inspeccion se pone frente a la cara del que habla, para ver sus labios y gestos
void mirarAlQueHabla(Agente* a) {
    glm::vec3 cara = a->pos + glm::vec3(0, a->enSilla ? 1.12f : 1.5f, 0);
    CamaraInspeccion* ins = (CamaraInspeccion*)camIns;
    ins->enfocar(cara, 0.1f);                         // radio de 1.7 m
    ins->ubicar(glm::degrees(atan2(a->rumbo.x, a->rumbo.z)) + 18.0f, 82.0f);
    for (size_t i = 0; i < camaras.size(); i++)
        if (camaras[i] == camIns) camActual = i;
}

// la orden (escrita o hablada) se valida y ejecuta, y el avatar responde en voz alta
void atenderOrden(const string& texto) {
    hablante = sim.seleccionado ? sim.seleccionado->id : 0;
    ultimaRespuesta = ordenes.atender(texto);
    if (sim.seleccionado) hablante = sim.seleccionado->id;       // pudo nombrar a otro
    mirarAlQueHabla(sim.agentes[hablante]);
    if (!conVoz) return;
    if (sim.agentes[hablante]->anim) sim.agentes[hablante]->anim->habla.callar();      // los labios arrancan con el audio
    voz.decir(ultimaRespuesta);
}

// lo que se le cuenta a Gemini de la escena para que entienda los lugares
string resumenEscena() {
    string r = ordenes.fichas() + " Ambientes: ";
    for (Zona& z : escena.zonas) r += z.nombre + ", ";
    r += "ademas pasillo, fondo y escalera (la unica salida). Personas: " + to_string(sim.agentes.size())
         + ". Emergencia activa: " + (sim.escenario ? sim.escenario->nombre : string("ninguna")) + ".";
    return r;
}

void empezarAEscuchar() {
    voz.escuchar(resumenEscena(), audioPrueba);          // si estaba hablando, se interrumpe
    avisoVoz = "ESCUCHANDO... habla ahora (F10 cancela)";
    cout << "\n[voz] " << avisoVoz << endl;
}

// se llama en cada cuadro: recoge lo que termino el hilo de voz
void atenderVoz() {
    Voz::Resultado r;
    if (!voz.actualizar(r)) return;
    if (r.de == Voz::SINTETIZANDO) {
        if (!r.error.empty()) { cout << "[voz] " << r.error << endl; return; }
        voz.reproducir();
        if (hablante >= (int)sim.agentes.size() || !sim.agentes[hablante]->anim) return;
        Habla& boca = sim.agentes[hablante]->anim->habla;
        boca.decir(ultimaRespuesta);                      // estimacion por letras, sin audio
        float estimada = boca.duracionEstimada();
        if (conLabios) boca.decirConTiempos(r.visemas, r.duracion);
        cout << "[labios] " << (conLabios ? "sincronizados con el audio" : "estimados por el texto") << ": audio " << r.duracion
             << " s, estimacion por texto " << estimada << " s, desfase sin sincronizar " << estimada - r.duracion << " s, "
             << r.visemas.size() << " visemas" << endl;
        return;
    }
    bool nuevo = !ifstream("registro_stt.csv").good();
    ofstream reg("registro_stt.csv", ios::app);
    if (nuevo) reg << "t_s,transcripcion,orden,confianza,ms_turno,ms_ia,ms_fin_habla_a_accion,resultado\n";
    string resultado = "ejecutada";
    double msAccion = 0;
    if (!r.error.empty()) {
        resultado = r.error;
        avisoVoz = "Voz: " + r.error + ". Puedes escribir la orden con ENTER.";
        cout << "[voz] " << avisoVoz << endl;
    } else {
        cout << "\n[voz] Escuche: \"" << r.oido.transcripcion << "\"  ->  orden: \"" << r.oido.orden << "\"  (confianza "
             << r.oido.confianza << ", IA " << (int)r.msIA << " ms)" << endl;
        avisoVoz = "Escuche: " + r.oido.transcripcion;
        if (r.oido.orden.empty() && !r.oido.charla.empty() && r.oido.confianza >= 0.55f) {
            resultado = "conversacion";
            msAccion = chrono::duration<double, milli>(chrono::steady_clock::now() - r.finHabla).count();
            ultimaRespuesta = ordenes.conversar(r.oido.transcripcion, r.oido.charla);
            hablante = sim.seleccionado ? sim.seleccionado->id : 0;
            mirarAlQueHabla(sim.agentes[hablante]);
            if (conVoz) voz.decir(ultimaRespuesta);
        } else if (r.oido.orden.empty() || r.oido.confianza < 0.55f) {
            resultado = "rechazada";
            hablante = sim.seleccionado ? sim.seleccionado->id : 0;
            ultimaRespuesta = "No entendi una orden segura. Por favor, repitela.";
            cout << "[voz] orden rechazada: " << ultimaRespuesta << endl;
            if (conVoz) voz.decir(ultimaRespuesta);
        } else {
            msAccion = chrono::duration<double, milli>(chrono::steady_clock::now() - r.finHabla).count();
            // el nombre que se dijo se conserva aunque Gemini reescriba la orden
            atenderOrden(ordenes.conNombre(r.oido.transcripcion, r.oido.orden));
        }
    }
    reg << sim.tSim << ",\"" << r.oido.transcripcion << "\",\"" << r.oido.orden << "\"," << r.oido.confianza << "," << r.msTurno
        << "," << r.msIA << "," << msAccion << ",\"" << resultado << "\"\n";
}

// acciones de las ordenes que tambien tocan el dibujo
void bloquearPorOrden(glm::vec3 p) {
    escena.agregarBarrera(p);
    sim.reconstruirMapa();          // basta con las rutas: rehacer el ray tracing congelaria el programa
}

void simularPorOrden(int cual, glm::vec3 p) {
    particulas.limpiar();
    if (cual == 0) sim.iniciarEscenario(sim.crearIncendio(p));
    else if (cual == 1) sim.iniciarEscenario(sim.crearSismo(7));
    else sim.iniciarEscenario(sim.crearEvacuacion());
}

// cada letra escrita en la caja de ordenes (llega como codigo Unicode y se guarda en UTF-8)
void alEscribir(GLFWwindow* w, unsigned int c) {
    if (!escribiendo) return;
    if (c < 128) textoOrden += (char)c;
    else if (c < 2048) { textoOrden += (char)(0xC0 | (c >> 6)); textoOrden += (char)(0x80 | (c & 0x3F)); }
    glfwSetWindowTitle(w, ("ORDEN > " + textoOrden + "_   (ENTER envia, ESC cancela)").c_str());
}

void alPresionarTecla(GLFWwindow* w, int tecla, int sc, int accion, int mods) {
    if (accion != GLFW_PRESS && accion != GLFW_REPEAT) return;
    bool soloPress = accion == GLFW_PRESS;

    if (escribiendo) {          // mientras se escribe, las teclas no son atajos
        if (tecla == GLFW_KEY_ESCAPE) escribiendo = false;
        else if (tecla == GLFW_KEY_BACKSPACE && !textoOrden.empty()) {
            while (textoOrden.size() > 1 && (textoOrden.back() & 0xC0) == 0x80) textoOrden.pop_back();
            textoOrden.pop_back();
            glfwSetWindowTitle(w, ("ORDEN > " + textoOrden + "_").c_str());
        } else if (tecla == GLFW_KEY_ENTER || tecla == GLFW_KEY_KP_ENTER) {
            escribiendo = false;
            if (!textoOrden.empty()) atenderOrden(textoOrden);
        }
        return;
    }
    if (soloPress && (tecla == GLFW_KEY_ENTER || tecla == GLFW_KEY_KP_ENTER)) {
        escribiendo = true;
        textoOrden.clear();
        glfwSetWindowTitle(w, "ORDEN > _   (escribe y pulsa ENTER)");
        return;
    }

    switch (tecla) {
        case GLFW_KEY_ESCAPE: glfwSetWindowShouldClose(w, true); break;
        case GLFW_KEY_1: case GLFW_KEY_2: case GLFW_KEY_3: case GLFW_KEY_4: case GLFW_KEY_5:
            camActual = tecla - GLFW_KEY_1;
            break;
        case GLFW_KEY_6: if (camBajada >= 0) camActual = camBajada; break;
        case GLFW_KEY_7: if (camPatio >= 0) camActual = camPatio; break;
        case GLFW_KEY_P: if (soloPress) camaras[camActual]->ortografica = !camaras[camActual]->ortografica; break;
        case GLFW_KEY_L: if (soloPress) escena.alternarApagon(); break;
        case GLFW_KEY_H: ayuda(); break;
        case GLFW_KEY_SPACE: if (soloPress) sim.pausa = !sim.pausa; break;

        case GLFW_KEY_TAB: {
            int i = 0;
            for (size_t k = 0; k < escena.objetos.size(); k++) if (escena.objetos[k] == objSel) i = k;
            seleccionarObjeto(escena.objetos[(i + 1) % escena.objetos.size()]);
            cout << "Objeto: " << objSel->nombre << endl;
            break;
        }
        case GLFW_KEY_I:
            if (objSel) inspector.inspeccionar(objSel, objSel->malla->cajaMax, camaras[camActual], ancho, alto);
            else cout << "Selecciona un objeto primero" << endl;
            break;

        case GLFW_KEY_F1: particulas.limpiar(); sim.iniciarEscenario(sim.crearIncendio(ultimoPunto)); break;
        case GLFW_KEY_F2: particulas.limpiar(); sim.iniciarEscenario(sim.crearSismo((int)glfwGetTime())); break;
        case GLFW_KEY_F3: particulas.limpiar(); sim.iniciarEscenario(sim.crearEvacuacion()); break;
        case GLFW_KEY_F4: sim.terminarEscenario(); if (escena.apagon) escena.alternarApagon(); break;
        case GLFW_KEY_F5: particulas.limpiar(); sim.reiniciar(NUM_AGENTES); break;
        case GLFW_KEY_F6: sim.exportarMetricas(); break;
        case GLFW_KEY_M: sim.resumen(); break;
        case GLFW_KEY_C:
            if (sim.seleccionado) sim.imprimirComparacion(sim.seleccionado);
            else cout << "Selecciona un agente con clic" << endl;
            break;
        case GLFW_KEY_B:
            seleccionarObjeto(escena.agregarBarrera(ultimoPunto));
            sim.reconstruirMapa();
            rehacerTrazado();
            cout << "Barrera en (" << ultimoPunto.x << ", " << ultimoPunto.z << "), rutas recalculadas" << endl;
            break;

        case GLFW_KEY_G: gizmo.modo = TRASLADAR; cout << "Gizmo: " << gizmo.nombreModo() << endl; break;
        case GLFW_KEY_R: gizmo.modo = ROTAR; cout << "Gizmo: " << gizmo.nombreModo() << endl; break;
        case GLFW_KEY_T: gizmo.modo = ESCALAR; cout << "Gizmo: " << gizmo.nombreModo() << endl; break;
        case GLFW_KEY_X: gizmo.eje = 0; break;
        case GLFW_KEY_Y: gizmo.eje = 1; break;
        case GLFW_KEY_Z: gizmo.eje = 2; break;
        case GLFW_KEY_EQUAL: case GLFW_KEY_KP_ADD: aplicarGizmo(1); break;
        case GLFW_KEY_MINUS: case GLFW_KEY_KP_SUBTRACT: aplicarGizmo(-1); break;

        case GLFW_KEY_V: if (soloPress) verGrilla = !verGrilla; break;
        case GLFW_KEY_U: if (soloPress) verRutas = !verRutas; break;
        case GLFW_KEY_N: if (soloPress) verNormales = !verNormales; break;
        case GLFW_KEY_F: if (soloPress) verFrustum = !verFrustum; break;
        case GLFW_KEY_O: if (soloPress) verEstados = !verEstados; break;
        case GLFW_KEY_J: if (soloPress) verSombras = !verSombras; break;
        case GLFW_KEY_K:
            if (soloPress) {
                modoTrazado = (modoTrazado + 1) % 3;
                const char* nombres[3] = { "desactivado", "normal (sombras precalculadas + reflejo)",
                                           "calidad (4 rayos de sombra por pixel + reflejo)" };
                cout << "Ray tracing " << nombres[modoTrazado] << endl;
            }
            break;
        case GLFW_KEY_F12: if (soloPress) pedirCaptura = true; break;
        case GLFW_KEY_F8:
            if (soloPress && camCampus >= 0) {
                if (camActual == camCampus) camActual = camAntes;
                else { camAntes = camActual; camActual = camCampus; }
                cout << (camActual == camCampus ? "Exterior: Ciudad Universitaria (WASD, Q E, clic derecho para girar)" : "Pabellon") << endl;
            }
            break;
        case GLFW_KEY_F9: if (soloPress) empezarAEscuchar(); break;
        case GLFW_KEY_F10:
            if (soloPress) {
                voz.cancelar();
                for (Agente* a : sim.agentes) if (a->anim) a->anim->habla.callar();
                avisoVoz = "";
                cout << "[voz] cancelado" << endl;
            }
            break;
        case GLFW_KEY_F11:
            if (soloPress) {
                conLabios = !conLabios;
                cout << "Labios " << (conLabios ? "sincronizados con el audio" : "sin sincronizar (estimados por el texto)") << endl;
            }
            break;
        case GLFW_KEY_F7:
            if (soloPress && sim.seleccionado && sim.seleccionado->anim) {
                string frase = "Atencion, por favor. Mantengan la calma y bajen por la escalera.";
                sim.seleccionado->anim->habla.decir(frase);
                cout << sim.seleccionado->nombre << ": " << frase << endl;
            }
            break;
    }
}

void alPresionarBoton(GLFWwindow* w, int boton, int accion, int mods) {
    glfwGetCursorPos(w, &ratonX, &ratonY);
    if (boton == GLFW_MOUSE_BUTTON_RIGHT) arrastrando = (accion == GLFW_PRESS);
    if (boton == GLFW_MOUSE_BUTTON_LEFT && accion == GLFW_PRESS) clicIzquierdo(w, ratonX, ratonY);
}

void alMoverRaton(GLFWwindow* w, double x, double y) {
    if (arrastrando) camaras[camActual]->raton(x - ratonX, y - ratonY);
    ratonX = x;
    ratonY = y;
}

void alGirarRueda(GLFWwindow* w, double dx, double dy) {
    camaras[camActual]->rueda(dy);
}

// esquinas del cubo NDC llevadas a mundo con (P*V)^-1
void dibujarFrustum(Camara* c) {
    glm::mat4 inv = glm::inverse(c->getProyeccion((float)ancho / alto) * c->getVista());
    glm::vec3 p[8];
    for (int i = 0; i < 8; i++) {
        glm::vec4 q = inv * glm::vec4((i & 1) ? 1 : -1, (i & 2) ? 1 : -1, (i & 4) ? 1 : -1, 1);
        p[i] = glm::vec3(q) / q.w;
    }
    glm::vec3 cerca(1, 1, 0), lejos(1, 0.2f, 0.2f), lado(0.7f);
    int aristas[12][2] = { {0,1},{1,3},{3,2},{2,0}, {4,5},{5,7},{7,6},{6,4}, {0,4},{1,5},{2,6},{3,7} };
    for (int k = 0; k < 12; k++)
        lineas.linea(p[aristas[k][0]], p[aristas[k][1]], k < 4 ? cerca : (k < 8 ? lejos : lado));
}

// BMP de 24 bits: cabecera de 54 bytes y las filas de abajo hacia arriba, igual que las entrega glReadPixels
void guardarCaptura() {
    static int n = 0;
    _mkdir("capturas");
    string ruta = "capturas/captura_" + to_string(n++) + ".bmp";
    int fila = (ancho * 3 + 3) & ~3;
    vector<unsigned char> px(fila * alto);
    glPixelStorei(GL_PACK_ALIGNMENT, 4);
    glReadPixels(0, 0, ancho, alto, GL_BGR, GL_UNSIGNED_BYTE, px.data());

    unsigned char cab[54] = { 'B', 'M' };
    auto poner = [&](int pos, int v) { for (int k = 0; k < 4; k++) cab[pos + k] = (v >> (8 * k)) & 255; };
    poner(2, 54 + (int)px.size());
    poner(10, 54);
    poner(14, 40);
    poner(18, ancho);
    poner(22, alto);
    cab[26] = 1;
    cab[28] = 24;
    poner(34, (int)px.size());
    ofstream f(ruta, ios::binary);
    f.write((char*)cab, 54);
    f.write((char*)px.data(), px.size());
    cout << "Captura: " << ruta << " (" << (int)fpsActual << " fps, " << ancho << "x" << alto << (modoTrazado == 2 ? ", ray tracing calidad" : (modoTrazado == 1 ? ", ray tracing" : "")) << ")" << endl;
}

// misma curva de tonos y gamma que el shader, para que el fondo coincida con la niebla
glm::vec3 aPantalla(glm::vec3 c) {
    c = glm::clamp((c * (2.51f * c + 0.03f)) / (c * (2.43f * c + 0.59f) + 0.14f), 0.0f, 1.0f);
    return glm::pow(c, glm::vec3(1.0f / 2.2f));
}

bool cargarAvatares() {
    const char* nombres[] = { "Alonso", "Fernando", "Sanguinetti", "Charlie" };
    for (const char* n : nombres) {
        Avatar* a = new Avatar(n);
        if (!a->cargar("recursos/personaje/")) { cout << "No se pudo cargar el avatar " << n << endl; return false; }
        cout << "  " << n << ": " << a->modelo.altura << " m" << endl;
        avatares.push_back(a);
    }
    sim.ponerAvatares(avatares);
    return true;
}

int main(int argc, char** argv) {
    for (int i = 1; i < argc; i++) {
        string a = argv[i];
        if (a == "--capturas") autoCaptura = 0;
        else if (a == "--escenario" && i + 1 < argc) escenarioAuto = argv[++i];
        else if (a == "--duracion" && i + 1 < argc) duracionAuto = atof(argv[++i]);
        else if (a == "--campus") verCampusAlInicio = true;
        else if (a == "--foto-bajada" && i + 1 < argc) fotosBajada.push_back(atof(argv[++i]));
        else if (a == "--voz-wav" && i + 1 < argc) audioPrueba = argv[++i];
        else if (a == "--sin-voz") conVoz = false;
        else if (a == "--orden" && i + 1 < argc) ordenesAuto.push_back(argv[++i]);
        else if (a == "--foto-patio" && i + 1 < argc) fotosPatio.push_back(atof(argv[++i]));
        else if (a == "--sin-trazado") modoTrazado = 0;
        else if (a == "--calidad") modoTrazado = 2;
        else if (a == "--ventana" && i + 1 < argc) sscanf(argv[++i], "%dx%d", &ancho, &alto);
    }
    if (!glfwInit()) {
        cout << "No se pudo iniciar GLFW" << endl;
        return -1;
    }
    glfwWindowHint(GLFW_CONTEXT_VERSION_MAJOR, 3);
    glfwWindowHint(GLFW_CONTEXT_VERSION_MINOR, 3);
    glfwWindowHint(GLFW_OPENGL_PROFILE, GLFW_OPENGL_CORE_PROFILE);
    glfwWindowHint(GLFW_SAMPLES, 4);

    GLFWwindow* ventana = glfwCreateWindow(ancho, alto, "Gemelo Digital - cargando...", NULL, NULL);
    if (!ventana) {
        cout << "No se pudo crear la ventana (se necesita OpenGL 3.3)" << endl;
        glfwTerminate();
        return -1;
    }
    glfwMakeContextCurrent(ventana);
    if (!gladLoadGL(glfwGetProcAddress)) {
        cout << "No se pudo cargar GLAD" << endl;
        return -1;
    }
    cout << "OpenGL " << glGetString(GL_VERSION) << endl;
    // en los experimentos automaticos sin sincronia vertical: con la ventana tapada el driver puede trabar el swap
    glfwSwapInterval(escenarioAuto.empty() && autoCaptura < 0 ? 1 : 0);

    glfwSetFramebufferSizeCallback(ventana, alCambiarTamanio);
    glfwSetKeyCallback(ventana, alPresionarTecla);
    glfwSetCharCallback(ventana, alEscribir);
    ordenes.alBloquear = bloquearPorOrden;
    ordenes.alSimular = simularPorOrden;
    ordenes.puntoElegido = &ultimoPunto;
    glfwSetMouseButtonCallback(ventana, alPresionarBoton);
    glfwSetCursorPosCallback(ventana, alMoverRaton);
    glfwSetScrollCallback(ventana, alGirarRueda);
    glEnable(GL_DEPTH_TEST);
    glEnable(GL_MULTISAMPLE);

    Shader shEscena, shSombra, shLineas, shParticulas;
    if (!shEscena.cargar("shaders/escena.vert", "shaders/escena.frag")) return -1;
    if (!shSombra.cargar("shaders/sombra.vert", "shaders/sombra.frag")) return -1;
    if (!shLineas.cargar("shaders/lineas.vert", "shaders/lineas.frag")) return -1;
    if (!shParticulas.cargar("shaders/particula.vert", "shaders/particula.frag")) return -1;

    cout << "Cargando pabellon y avatares..." << endl;
    if (!escena.construir()) return -1;
    rehacerTrazado();
    if (!cargarAvatares()) return -1;

    sombras.iniciar(4096);
    crearReflejo();
    sombras.ajustar(escena.cenital->direccion, escena.limMin, glm::vec3(escena.limMax.x, escena.ALTURA_TECHO, escena.limMax.z));
    particulas.iniciar(escena.ALTURA_TECHO);
    lineas.iniciar();
    sim.iniciar(NUM_AGENTES);

    camSeg = new CamaraSeguimiento();
    camIns = new CamaraInspeccion();
    // libre: en el descanso de la escalera mirando por la mampara hacia el pasillo (-z)
    glm::vec3 cp = escena.centroPasillo();
    camaras.push_back(new CamaraLibre(glm::vec3(cp.x, 1.65f, escena.pasilloMax.z + 2.0f), 0.0f));
    camaras.push_back(new CamaraOrbital(cp, 48));
    camaras.push_back(new CamaraCenital(cp));
    camaras.push_back(camSeg);
    camaras.push_back(camIns);
    {
        CamaraOrbital* corte = new CamaraOrbital(glm::vec3(-1.5f, -5.2f, 6.0f), 31.0f, "Bajada");
        corte->ubicar(20.0f, 74.0f);
        camBajada = camaras.size();
        camaras.push_back(corte);
        CamaraOrbital* patio = new CamaraOrbital(glm::vec3(0.0f, -6.0f, 5.0f), 13.0f, "Patio");
        patio->ubicar(16.0f, 92.0f);
        camPatio = camaras.size();
        camaras.push_back(patio);
    }
    {
        hayEntorno = entorno.cargar("recursos/campus/entorno.glb");
        if (!cielo.iniciar()) return -1;
    }
    if (campus.cargar()) {
        camCampus = camaras.size();
        camaras.push_back(campus.crearCamara());
        if (verCampusAlInicio) camActual = camCampus;
    }
    sim.seleccionado = sim.agentes[0];
    camSeg->seguir(&sim.agentes[0]->pos, &sim.agentes[0]->rumbo);
    ayuda();

    shEscena.usar();
    shEscena.setInt("texColor", 0);
    shEscena.setInt("texNormal", 1);
    shEscena.setInt("texRugosidad", 2);
    shEscena.setInt("texEmisiva", 3);
    shEscena.setInt("texPiso", 5);
    shEscena.setInt("bvhNodos", 6);
    shEscena.setInt("bvhTris", 7);
    shEscena.setInt("visibilidad", 8);
    shEscena.setInt("luzTris", 9);
    shEscena.setInt("texReflejo", 10);
    shEscena.setFloat("alturaHumo", escena.ALTURA_TECHO);
    shEscena.setFloat("resalte", 0.0f);

    const float PASO = 1.0f / 60.0f;
    float acumulado = 0, tTitulo = 0;
    int cuadros = 0;
    double antes = glfwGetTime(), inicioBucle = antes;

    while (!glfwWindowShouldClose(ventana)) {
        double ahora = glfwGetTime();
        float dt = ahora - antes;
        antes = ahora;
        if (dt > 0.25f) dt = 0.25f;

        // experimento por linea de comandos: misma semilla y mismo punto siempre
        if (!escenarioAuto.empty() && ahora - inicioBucle > 1.0) {
            particulas.limpiar();
            if (escenarioAuto == "incendio") sim.iniciarEscenario(sim.crearIncendio(ultimoPunto));
            else if (escenarioAuto == "sismo") sim.iniciarEscenario(sim.crearSismo(7));
            else if (escenarioAuto == "evacuacion") sim.iniciarEscenario(sim.crearEvacuacion());
            escenarioAuto.clear();
        }
        if (duracionAuto > 0 && sim.tEscenario >= duracionAuto) {
            sim.exportarMetricas();
            sim.resumen();
            duracionAuto = 0;
            glfwSetWindowShouldClose(ventana, true);
        }

        // --capturas: deja correr 3 s la simulacion y guarda una imagen por camara
        if (autoCaptura >= 0 && ahora - inicioBucle > 3.0 + autoCaptura * 1.5) {
            if (!verCampusAlInicio) camActual = autoCaptura;
            pedirCaptura = true;
        }

        if (!fotosPatio.empty() && sim.tSim >= fotosPatio.front()) {
            fotosPatio.erase(fotosPatio.begin());
            camActual = camPatio;
            pedirCaptura = true;
        }

        if (!fotosBajada.empty() && sim.escenario && sim.tEscenario >= fotosBajada.front()) {
            fotosBajada.erase(fotosBajada.begin());
            camActual = camBajada;
            pedirCaptura = true;
        }

        if (!ordenesAuto.empty() && ahora - inicioBucle > 2.0 && sim.tSim > 2.0f * (1 + sim.met.ordenesDadas)) {
            sim.met.ordenesDadas++;
            atenderOrden(ordenesAuto.front());
            ordenesAuto.erase(ordenesAuto.begin());
        }

        atenderVoz();
        if (!audioPrueba.empty() && ahora - inicioBucle > 2.0 && !sim.met.vozProbada) { sim.met.vozProbada = true; empezarAEscuchar(); }

        if (!escribiendo) for (Camara* c : camaras) if (c == camaras[camActual] || c == camSeg) c->teclado(ventana, dt);

        // la simulacion avanza en pasos fijos, el render a lo que de la PC
        acumulado += dt;
        while (acumulado >= PASO) {
            escena.actualizar(PASO);
            sim.actualizar(PASO);
            if (sim.escenario && !sim.pausa) sim.escenario->emitir(particulas, PASO);
            if (!sim.pausa) particulas.actualizar(PASO);
            acumulado -= PASO;
        }
        sim.actualizarAnimaciones(dt);

        tTitulo += dt;
        cuadros++;
        if (tTitulo > 0.5f) { if (!escribiendo) {
            actualizarTitulo(ventana, cuadros / tTitulo);
            if (voz.ocupado() == Voz::ESCUCHANDO)
                glfwSetWindowTitle(ventana, voz.oyendoVoz() ? "TE ESCUCHO... (calla un segundo para terminar)" : avisoVoz.c_str());
        } sim.met.cuadro(cuadros / tTitulo); tTitulo = 0; cuadros = 0; }

        // el exterior es otra escena: se dibuja solo y se salta el resto del cuadro
        if (camActual == camCampus) {
            Camara* cc = camaras[camActual];
            glm::mat4 Vc = cc->getVista(), Pc = cc->getProyeccion((float)ancho / alto);
            glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
            cielo.dibujar(Vc, Pc, 1.0f);
            campus.dibujar(shEscena, cc, Vc, Pc);
            if (pedirCaptura) {
                guardarCaptura();
                pedirCaptura = false;
                if (verCampusAlInicio && autoCaptura >= 0) {      // con --campus --capturas: una imagen y se cierra
                    autoCaptura = -1;
                    if (duracionAuto <= 0) glfwSetWindowShouldClose(ventana, true);
                }
            }
            glfwSwapBuffers(ventana);
            glfwPollEvents();
            continue;
        }

        escena.mostrarCorte(camActual == camBajada);

        // pasada 1: mapa de sombras desde la luz cenital
        if (verSombras) {
            sombras.empezar(shSombra, escena.ALTURA_TECHO);
            escena.dibujarSombra(shSombra);
            sim.dibujarSombra(shSombra, escena.getCubo());
            sombras.terminar(ancho, alto);
        }

        // pasada 2: la escena desde la camara
        Camara* cam = camaras[camActual];
        glm::mat4 V = cam->getVista();
        glm::mat4 P = cam->getProyeccion((float)ancho / alto);
        bool desdeArriba = sinTecho();

        float tem = sim.escenario ? sim.escenario->temblor() : 0;
        if (tem > 0) V = glm::translate(V, glm::vec3(sin(ahora * 41) * tem, sin(ahora * 37) * tem * 0.5f, cos(ahora * 43) * tem));
        escena.ponerFrustum(P * V);   // lo que queda fuera de la camara no se manda a dibujar

        float densNiebla = sim.escenario ? sim.escenario->niebla() : 0;
        glm::vec3 cNiebla = escena.apagon ? glm::vec3(0.012f) : glm::vec3(0.16f, 0.15f, 0.14f);
        glm::vec3 fondo = (densNiebla > 0 && !desdeArriba) ? aPantalla(cNiebla) : glm::vec3(0.07f, 0.08f, 0.11f);
        glClearColor(fondo.r, fondo.g, fondo.b, 1.0f);
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);

        // cielo y paisaje: lo que se ve por las ventanas, desde el patio y desde arriba (el humo de adentro
        // no los tapa porque se dibujan antes; el pabellon pone despues sus propios valores en el shader)
        cielo.dibujar(V, P, sim.escenario && sim.escenario->cortaLuz() ? 0.82f : 1.0f);
        if (hayEntorno) entorno.dibujar(shEscena, cam, V, P);

        shEscena.usar();
        shEscena.setMat4("vista", V);
        shEscena.setMat4("proyeccion", P);
        shEscena.setVec3("posCamara", cam->getPosicion());
        shEscena.setFloat("niebla", densNiebla);
        shEscena.setVec3("colorNiebla", cNiebla);
        shEscena.setFloat("corteY", desdeArriba ? escena.ALTURA_TECHO : 1e9f);
        shEscena.setInt("conHuesos", 0);
        sombras.enlazar(shEscena);
        bvh.enlazar();
        shEscena.setInt("trazado", modoTrazado > 0);
        shEscena.setInt("sombrasTrazadas", modoTrazado == 2 ? 4 : 0);
        shEscena.setVec3("visMin", bvh.visMin);
        shEscena.setVec3("visTam", bvh.visTam);
        shEscena.setInt("visLuces", bvh.visLuces);
        float emer = 0;
        for (Luz* l : escena.luces) if (l->deEmergencia && l->encendida) emer = l->intensidad;
        shEscena.setFloat("factorNormal", escena.apagon ? 0.0f : 1.0f);
        shEscena.setFloat("factorEmergencia", emer);
        escena.enviarLuces(shEscena);
        if (!verSombras) shEscena.setInt("luzConSombra", -1);

        lineas.limpiar();
        // Reflejos a media resolucion: un cuarto de los rayos. Primero la profundidad de todo (para que lo
        // que tapa el piso lo tape tambien aqui) y despues solo el piso y los espejos, que trazan su reflejo.
        if (modoTrazado > 0) {
            glBindFramebuffer(GL_FRAMEBUFFER, fboReflejo);
            glViewport(0, 0, max(1, ancho / 2), max(1, alto / 2));
            glClearColor(0, 0, 0, 0);
            glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
            shEscena.setInt("soloProfundidad", 1);
            glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_FALSE);
            escena.dibujar(shEscena, desdeArriba, NULL, true);
            glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
            shEscena.setInt("soloProfundidad", 0);
            shEscena.setInt("pasadaReflejo", 1);
            glDepthFunc(GL_LEQUAL);
            escena.dibujarReflectantes(shEscena, desdeArriba);
            glDepthFunc(GL_LESS);
            shEscena.setInt("pasadaReflejo", 0);
            glBindFramebuffer(GL_FRAMEBUFFER, 0);
            glViewport(0, 0, ancho, alto);
            glActiveTexture(GL_TEXTURE10);
            glBindTexture(GL_TEXTURE_2D, texReflejo);
            glActiveTexture(GL_TEXTURE0);
        }
        shEscena.setVec2("pantalla", glm::vec2(ancho, alto));

        // pasada previa de profundidad: despues el shader con rayos corre una sola vez por pixel visible
        // (sin ella, cada muro tapado por otro tambien lanzaba sus rayos)
        shEscena.setInt("soloProfundidad", 1);
        glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_FALSE);
        escena.dibujar(shEscena, desdeArriba, NULL, true);
        glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
        shEscena.setInt("soloProfundidad", 0);
        glDepthFunc(GL_LEQUAL);
        escena.dibujar(shEscena, desdeArriba, objSel);
        glDepthFunc(GL_LESS);
        shEscena.setFloat("corteY", 1e9f);
        sim.dibujar(shEscena, escena.getCubo(), lineas, verGrilla, verRutas, verEstados);
        shEscena.setFloat("corteY", desdeArriba ? escena.ALTURA_TECHO : 1e9f);
        escena.dibujarTransparentes(shEscena, desdeArriba, cam->getPosicion());
        shEscena.setFloat("corteY", 1e9f);

        if (objSel) {
            gizmo.dibujar(lineas, objSel);
            if (verNormales) gizmo.dibujarNormales(lineas, objSel);
        }
        if (verFrustum && camActual != 0) dibujarFrustum(camaras[0]);
        if (selector.hayRayo) lineas.linea(selector.ultimoRayo.origen, golpeRayo, glm::vec3(1, 0, 1));

        shLineas.usar();
        shLineas.setMat4("vista", V);
        shLineas.setMat4("proyeccion", P);
        lineas.dibujar();

        // las particulas van al final porque son transparentes
        particulas.dibujar(shParticulas, V, P, cam->getPosicion(), ahora, escena.apagon ? 0.05f : 0.5f);

        if (pedirCaptura) {
            guardarCaptura();
            pedirCaptura = false;
            if (autoCaptura >= 0 && ++autoCaptura >= camBajada - 1) {
                autoCaptura = -1;
                if (duracionAuto <= 0) glfwSetWindowShouldClose(ventana, true);
            }
        }
        glfwSwapBuffers(ventana);
        glfwPollEvents();
    }

    sim.liberar();
    for (Avatar* a : avatares) { a->modelo.liberar(); delete a; }
    escena.liberar();
    campus.liberar();
    entorno.liberar();
    cielo.liberar();
    sombras.liberar();
    particulas.liberar();
    lineas.liberar();
    bvh.liberar();
    for (Camara* c : camaras) delete c;
    glfwTerminate();
    return 0;
}

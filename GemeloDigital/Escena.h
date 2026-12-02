#ifndef ESCENA_H
#define ESCENA_H

#include "Modelo.h"
#include <cstring>
#include "Luz.h"
#include <vector>
#include <cmath>
#include <map>
#include <fstream>
#include <sstream>
#include <algorithm>

// ambiente del pabellon (rectangulo en planta) tal como lo deja el generador
struct Zona {
    string nombre, tipo;
    glm::vec3 mn, mx;
    bool contiene(glm::vec3 p) { return p.x >= mn.x && p.x <= mx.x && p.z >= mn.z && p.z <= mx.z; }
    glm::vec3 centro() { return (mn + mx) * 0.5f; }
};

struct Puerta {
    string ambiente;
    glm::vec3 pos;
    float ancho;
};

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

    LuzPuntual* lampara(glm::vec3 p, float inten) {
        LuzPuntual* l = new LuzPuntual(p, glm::vec3(1.0f, 0.96f, 0.9f), inten);
        // con el techo a 5 m la luz tiene que llegar mas lejos que en el colegio
        l->kl = 0.045f;
        l->kq = 0.012f;
        luces.push_back(l);
        return l;
    }

    void emergencia(glm::vec3 p) {
        LuzPuntual* l = new LuzPuntual(p, glm::vec3(1.0f, 0.95f, 0.86f), 1.1f);
        l->deEmergencia = true;
        l->encendida = false;
        luces.push_back(l);
    }

    // lee ambientes, puertas, salidas y luminarias que escribe herramientas/generar_pabellon.py
    bool leerDatos(const string& ruta, map<string, vector<glm::vec3>>& lums) {
        ifstream f(ruta);
        if (!f) { cout << "No se pudo leer " << ruta << endl; return false; }
        string linea, tipo;
        while (getline(f, linea)) {
            if (linea.empty() || linea[0] == '#') continue;
            istringstream ss(linea);
            ss >> tipo;
            if (tipo == "ambiente") {
                Zona z;
                ss >> z.nombre >> z.tipo >> z.mn.x >> z.mn.z >> z.mx.x >> z.mx.z;
                z.mn.y = 0;
                z.mx.y = 0;
                zonas.push_back(z);
            } else if (tipo == "puerta") {
                Puerta p;
                ss >> p.ambiente >> p.pos.x >> p.pos.z >> p.ancho;
                p.pos.y = 0;
                puertas.push_back(p);
            } else if (tipo == "salida") {
                string n;
                glm::vec3 p(0);
                ss >> n >> p.x >> p.z;
                salidasDatos.push_back(make_pair(n, p));
            } else if (tipo == "bajada") {
                glm::vec3 p;
                ss >> p.x >> p.y >> p.z;
                bajada.push_back(p);
            } else if (tipo == "zona_segura") {
                glm::vec4 z;
                ss >> z.x >> z.y >> z.z >> z.w;
                zonasSeguras.push_back(z);
            } else if (tipo == "luminaria") {
                string amb;
                glm::vec3 p;
                ss >> amb >> p.x >> p.y >> p.z;
                lums[amb].push_back(p);
            } else if (tipo == "pasillo") {
                ss >> pasilloMin.x >> pasilloMin.z >> pasilloMax.x >> pasilloMax.z;
            }
        }
        return true;
    }

    // una luz por ambiente en el centro de sus luminarias (el shader admite 32);
    // el pasillo se parte en tramos de 4 luminarias
    void armarLuces(map<string, vector<glm::vec3>>& lums) {
        for (auto& g : lums) {
            vector<glm::vec3>& v = g.second;
            if (g.first == "Pasillo") sort(v.begin(), v.end(), [](glm::vec3 a, glm::vec3 b) { return a.z > b.z; });
            size_t paso = g.first == "Pasillo" ? 4 : v.size();
            for (size_t i = 0; i < v.size(); i += paso) {
                glm::vec3 c(0);
                size_t n = min(paso, v.size() - i);
                for (size_t k = i; k < i + n; k++) c += v[k];
                c /= (float)n;
                // bajo las vigas: si cae dentro de una, todos sus rayos de sombra chocarian con ella
                c.y = min(c.y, ALTURA_TECHO - 0.1f);
                lampara(c, 0.15f + 0.04f * n);
            }
        }
        // emergencia: en la escalera y cada 12 m en los muros del pasillo, alternando lados
        // reflector (luz focal con atenuacion y borde suave) sobre la boca de la escalera
        for (auto& s : salidasDatos) {
            LuzFocal* foco = new LuzFocal(s.second + glm::vec3(0.6f, 3.6f, 0), glm::vec3(-0.15f, -1.0f, 0), glm::vec3(1.0f, 0.95f, 0.85f), 1.3f);
            foco->corteInt = 24.0f;
            foco->corteExt = 36.0f;
            luces.push_back(foco);
        }
        int k = 0;
        for (float z = pasilloMax.z - 6.0f; z > pasilloMin.z; z -= 12.0f, k++)
            emergencia(glm::vec3(k % 2 ? pasilloMax.x - 0.15f : pasilloMin.x + 0.15f, 2.8f, z));
    }

public:
    const float ALTURA_TECHO = 4.7f;   // las vigas empiezan en 4.75 m: de ahi para arriba es techo

    vector<Objeto*> objetos;
    vector<Luz*> luces;
    LuzDireccional* cenital;      // luz general desde arriba, la que proyecta sombras
    glm::vec3 limMin, limMax;
    bool apagon;

    glm::vec4 planos[6];   // frustum de la camara actual
    int dibujados;         // objetos que pasaron el recorte en la ultima pasada
    vector<Zona> zonas;
    vector<Puerta> puertas;
    vector<pair<string, glm::vec3>> salidasDatos;
    vector<glm::vec3> bajada;          // recorrido por la escalera hasta el patio
    vector<glm::vec4> zonasSeguras;    // centro (x, y, z) y radio

    // la vista de corte quita los muros de la caja de escalera que tapan la bajada
    void mostrarCorte(bool corte) {
        for (Objeto* o : objetos)
            for (const char* n : { "Muro_Escalera_Fondo", "Muro_Escalera_Ojo", "Fachada_Corte", "Letrero_Salida" })
                if (o->nombre.compare(0, strlen(n), n) == 0) o->visible = !corte;
    }
    glm::vec3 pasilloMin, pasilloMax;

    Escena() {
        cubo = NULL;
        apagon = false;
        tiempo = 0;
        pasilloMin = pasilloMax = glm::vec3(0.0f);
    }

    Malla* getCubo() { return cubo; }

    bool construir() {
        cubo = Malla::crearCubo();

        // el pabellon ya viene en metros y con Y hacia arriba (lo exporta Blender)
        if (!edificio.cargar("recursos/pabellon/pabellon.glb", glm::mat4(1.0f), objetos, ALTURA_TECHO)) return false;
        cout << "Pabellon: " << objetos.size() << " piezas, " << edificio.triangulos << " triangulos" << endl;
        map<string, vector<glm::vec3>> lums;
        if (!leerDatos("recursos/pabellon/pabellon_datos.txt", lums)) return false;
        cout << zonas.size() << " ambientes, " << puertas.size() << " puertas, " << salidasDatos.size() << " salida(s)" << endl;

        limMin = glm::vec3(1e9f);
        limMax = glm::vec3(-1e9f);
        for (Objeto* o : objetos) {
            glm::vec3 mn, mx;
            o->cajaMundo(mn, mx);
            limMin = glm::min(limMin, mn);
            limMax = glm::max(limMax, mx);
        }

        // texturas sacadas de las fotos del pabellon (herramientas/texturas_fotos.py), por nombre de material
        Material* terrazo = crearMaterial("piso_terrazo", 0.8f);   // la textura cubre 2x2 baldosas de 0.4 m
        terrazo->brillo = 64.0f;     // terrazo pulido
        terrazo->especular = 0.45f;
        terrazo->reflejo = 0.04f;    // F0 de una piedra pulida
        for (Objeto* o : objetos) {
            if (o->material->nombre == "Piso") o->material = terrazo;
            if (o->material->nombre == "Luminaria") o->obstaculo = false;
            if (o->material->nombre == "Espejo") o->material->reflejo = 0.9f;
        }

        // paredes y puertas: pintura y madera (herramientas/texturas_muros_puertas.py)
        struct Acabado { const char *material, *textura; float metros, brillo, especular; };
        const Acabado acabados[] = {
            { "Pared", "pared", 2.0f, 16.0f, 0.06f },
            { "Zocalo", "zocalo", 2.0f, 24.0f, 0.12f },
            { "Guardapolvo", "granito", 0.8f, 48.0f, 0.3f },
            { "Puerta", "madera_puerta", 0.9f, 48.0f, 0.35f },
            { "Panel", "madera_cabina", 0.9f, 24.0f, 0.15f },
            { "Ladrillo", "ladrillo", 1.2f, 12.0f, 0.04f },
            { "Mayolica", "mayolica", 1.2f, 64.0f, 0.3f },
            { "GranitoEscalera", "granito_escalera", 0.45f, 48.0f, 0.2f },
            { "Losetas", "concreto", 2.4f, 12.0f, 0.04f },
            { "ConcretoViejo", "concreto", 3.7f, 12.0f, 0.04f },
            { "Tierra", "tierra", 1.6f, 4.0f, 0.0f },
            { "Cesped", "pasto", 3.5f, 4.0f, 0.0f },
            { "Tronco", "corteza", 0.7f, 6.0f, 0.02f },
        };
        for (const Acabado& a : acabados) {
            Material* m = crearMaterial(a.textura, a.metros);
            m->brillo = a.brillo;
            m->especular = a.especular;
            Material* original = edificio.buscarMaterial(a.material);
            if (original) {
                m->nombre = a.material;                          // el trazado de rayos reconoce los muros por nombre
                m->colorMedio = original->color;                 // lo que se ve en los reflejos trazados
            }
            for (Objeto* o : objetos)
                if (o->material->nombre == a.material) o->material = m;
        }

        // carteles de la fachada: foto con las UV del plano
        const char* carteles[][2] = { { "CartelEscuela", "cartel_escuela" }, { "CartelBicentenario", "cartel_bicentenario" },
                                      { "CartelHorario", "cartel_horario" } };
        for (auto& c : carteles) {
            Material* original = edificio.buscarMaterial(c[0]);
            if (!original) continue;
            original->texColor = Textura::cargar(string("recursos/texturas/") + c[1] + ".jpg", true);
            original->color = glm::vec3(1.0f);
        }

        // copas y arbustos: cuadros con la foto de un racimo de hojas, calados por su transparencia
        const char* follajes[][2] = { { "Hojas", "hojas" }, { "HojasFlor", "hojas_flor" } };
        for (auto& f : follajes) {
            Material* hoja = edificio.buscarMaterial(f[0]);
            if (!hoja) continue;
            hoja->texColor = Textura::cargar(string("recursos/texturas/") + f[1] + ".png", true);
            hoja->color = glm::vec3(1.0f);
            hoja->especular = 0.02f;
        }
        for (Objeto* o : objetos)
            if (o->material->nombre.compare(0, 5, "Hojas") == 0) o->obstaculo = false;

        // afuera la luz es fuerte: el suelo se apaga un poco para que no se vea lavado
        for (Objeto* o : objetos) {
            if (o->material->nombre == "Tierra") o->material->color = glm::vec3(0.62f, 0.62f, 0.63f);
            if (o->material->nombre == "Losetas" || o->material->nombre == "ConcretoViejo") o->material->color = glm::vec3(0.74f);
            if (o->material->nombre == "Cesped") o->material->color = glm::vec3(0.85f);
        }

        // las hojas abiertas de la reja no estrechan el paso a la escalera
        for (Objeto* o : objetos)
            if (o->nombre.compare(0, 9, "Reja_Hoja") == 0) o->obstaculo = false;

        matBarrera = new Material("barrera", glm::vec3(0.8f, 0.2f, 0.15f));
        propios.push_back(matBarrera);

        cenital = new LuzDireccional(glm::vec3(0.22f, -1.0f, 0.14f), glm::vec3(1.0f, 0.97f, 0.92f), 0.55f);
        luces.push_back(cenital);
        armarLuces(lums);
        cout << luces.size() << " luces" << endl;
        return true;
    }

    // obstaculo que pone el usuario (bloquear ruta)
    Objeto* agregarBarrera(glm::vec3 p) {
        objetos.push_back(new Objeto("barrera", cubo, matBarrera, glm::vec3(p.x, 0.6f, p.z), glm::vec3(1.2f)));
        return objetos.back();
    }

    void agregarLampara(glm::vec3 p, float inten = 1.0f) { lampara(p, inten); }
    void agregarEmergencia(glm::vec3 p) { emergencia(p); }

    Zona* zona(const string& nombre) {
        for (Zona& z : zonas) if (z.nombre == nombre) return &z;
        return NULL;
    }

    glm::vec3 centroPasillo() { return (pasilloMin + pasilloMax) * 0.5f; }

    // dentro del pabellon (el descanso de la escalera queda afuera de la mampara)
    bool interior(glm::vec3 p) { return p.z < pasilloMax.z - 0.3f; }

    // puertas que dan al pasillo principal
    bool daAlPasillo(const Puerta& p) {
        return fabs(p.pos.x - pasilloMin.x) < 0.05f || fabs(p.pos.x - pasilloMax.x) < 0.05f;
    }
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
                if (l->deEmergencia) l->intensidad = 1.1f;
    }

    void enviarLuces(Shader& sh) {
        sh.setFloat("ambiente", apagon ? 0.02f : 0.2f);
        int n = min((int)luces.size(), 32);
        sh.setInt("numLuces", n);
        sh.setInt("luzConSombra", 0);
        for (int i = 0; i < n; i++) luces[i]->enviar(sh, i);
    }

    // Planos de recorte del frustum sacados de PV (metodo de Gribb y Hartmann): cada plano es la fila 4
    // de PV mas o menos la fila 1, 2 o 3. Un punto esta dentro si da >= 0 en los seis.
    void ponerFrustum(const glm::mat4& PV) {
        for (int k = 0; k < 3; k++) {
            glm::vec4 fila(PV[0][k], PV[1][k], PV[2][k], PV[3][k]), w(PV[0][3], PV[1][3], PV[2][3], PV[3][3]);
            planos[2 * k] = w + fila;
            planos[2 * k + 1] = w - fila;
        }
    }

    // la caja queda fuera si su esquina mas adentro de algun plano igual cae del lado de afuera
    bool enCamara(Objeto* o) {
        glm::vec3 mn, mx;
        o->cajaMundo(mn, mx);
        for (int k = 0; k < 6; k++) {
            glm::vec3 n(planos[k]);
            glm::vec3 p(n.x >= 0 ? mx.x : mn.x, n.y >= 0 ? mx.y : mn.y, n.z >= 0 ? mx.z : mn.z);
            if (glm::dot(n, p) + planos[k].w < 0) return false;
        }
        return true;
    }

    // pasada opaca; con soloForma no se envia el material (pasadas de profundidad)
    void dibujar(Shader& sh, bool sinTecho, Objeto* seleccionado, bool soloForma = false) {
        dibujados = 0;
        for (Objeto* o : objetos) {
            if ((sinTecho && o->techo) || o->material->transparente() || !enCamara(o)) continue;
            dibujados++;
            if (soloForma) {
                o->dibujar(sh, false);
                continue;
            }
            if (o == seleccionado) sh.setFloat("resalte", 1.0f);
            o->dibujar(sh);
            if (o == seleccionado) sh.setFloat("resalte", 0.0f);
        }
    }

    // solo lo que refleja y es opaco (piso, espejo): para la pasada de reflejos a media resolucion
    void dibujarReflectantes(Shader& sh, bool sinTecho) {
        for (Objeto* o : objetos)
            if (o->material->reflejo > 0.0f && !o->material->transparente() && !(sinTecho && o->techo) && enCamara(o))
                o->dibujar(sh);
    }

    // Vidrios al final, del mas lejano al mas cercano: con mezcla alfa el orden importa,
    // porque cada vidrio se mezcla con lo que ya esta pintado detras.
    // No escriben profundidad para no tapar a los que vienen despues.
    void dibujarTransparentes(Shader& sh, bool sinTecho, glm::vec3 posCamara) {
        vector<pair<float, Objeto*>> lista;
        for (Objeto* o : objetos) {
            if (!o->material->transparente() || (sinTecho && o->techo) || !enCamara(o)) continue;
            glm::vec3 mn, mx;
            o->cajaMundo(mn, mx);
            glm::vec3 d = (mn + mx) * 0.5f - posCamara;
            lista.push_back(make_pair(glm::dot(d, d), o));
        }
        sort(lista.begin(), lista.end(), [](const pair<float, Objeto*>& a, const pair<float, Objeto*>& b) { return a.first > b.first; });
        glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
        glDepthMask(GL_FALSE);
        for (auto& e : lista) e.second->dibujar(sh);
        glDepthMask(GL_TRUE);
        glDisable(GL_BLEND);
    }

    void dibujarSombra(Shader& sh) {
        for (Objeto* o : objetos)
            // las hojas no entran al mapa de sombras: sin su transparencia darian sombras cuadradas
            if (!o->techo && !o->material->transparente() && o->material->nombre.compare(0, 5, "Hojas") != 0)
                o->dibujar(sh, false);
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

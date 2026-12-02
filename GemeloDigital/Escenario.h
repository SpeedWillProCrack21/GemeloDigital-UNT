#ifndef ESCENARIO_H
#define ESCENARIO_H

#include "Navegacion.h"
#include "Luz.h"
#include "Lineas.h"
#include "Particulas.h"
#include <cstdlib>
#include <sstream>

class Escenario {
protected:
    Material mat;

    void caja(Shader& sh, Malla* cubo, glm::vec3 c, glm::vec3 tam, glm::vec3 color, float giro = 0) {
        glm::mat4 M = glm::translate(glm::mat4(1.0f), c);
        M = glm::rotate(M, giro, glm::vec3(0, 1, 0));
        M = glm::scale(M, tam);
        sh.setMat4("modelo", M);
        sh.setMat3("matNormal", glm::mat3(glm::transpose(glm::inverse(M))));
        mat.color = color;
        mat.aplicar(sh);
        cubo->dibujar();
    }

public:
    string nombre;
    float t;
    bool mapaCambio;    // avisa a la simulacion que hay que rehacer la capa dinamica

    Escenario(string n) {
        nombre = n;
        t = 0;
        mapaCambio = true;
        mat.especular = 0.1f;
    }
    virtual ~Escenario() {}

    virtual void actualizar(float dt) { t += dt; }
    virtual void aplicar(Navegacion& nav) = 0;
    virtual string parametros() = 0;

    virtual float niebla() { return 0.0f; }
    virtual float factorVelocidad(glm::vec3 p) { return 1.0f; }
    virtual bool cortaLuz() { return false; }
    virtual float temblor() { return 0.0f; }
    virtual Luz* luz() { return NULL; }
    virtual void emitir(Particulas& part, float dt) {}
    virtual void dibujar(Shader& sh, Malla* cubo, Lineas& lin) {}
    virtual void dibujarSombra(Shader& sh, Malla* cubo) {}
};


// El fuego crece desde un punto hasta radioMax. Bloquea las celdas que alcanza,
// encarece las cercanas (calor) y el humo baja la visibilidad y la velocidad.
class Incendio : public Escenario {
private:
    glm::vec3 origen;
    float radio, radioMax, crecimiento;
    int escalon;
    LuzPuntual* fuego;

public:
    Incendio(glm::vec3 origen, float radioMax = 1.5f, float crecimiento = 0.04f) : Escenario("Incendio") {
        this->origen = glm::vec3(origen.x, 0, origen.z);
        this->radioMax = radioMax;
        this->crecimiento = crecimiento;
        radio = 0.4f;
        escalon = 1;
        fuego = new LuzPuntual(this->origen + glm::vec3(0, 1.0f, 0), glm::vec3(1.0f, 0.42f, 0.08f), 3.0f);
        fuego->kl = 0.06f;
        fuego->kq = 0.025f;
        fuego->controlable = false;
    }
    ~Incendio() { delete fuego; }

    void actualizar(float dt) {
        Escenario::actualizar(dt);
        radio = min(radioMax, 0.4f + crecimiento * t);
        int e = (int)(radio / 0.3f);
        if (e != escalon) { escalon = e; mapaCambio = true; }
        // parpadeo: dos senos de distinta frecuencia para que no se vea regular
        fuego->intensidad = (2.2f + 0.7f * sin(t * 13.0f) * sin(t * 7.3f)) * (0.6f + 0.4f * radio / radioMax);
    }

    void aplicar(Navegacion& nav) {
        nav.bloquearCirculo(origen, radio + 0.45f);          // margen: se rodea sin tocar las llamas
        nav.agregarCosto(origen, radio + 3.5f, 6.0f);
    }

    float niebla() { return 0.015f + 0.05f * radio / radioMax; }

    float factorVelocidad(glm::vec3 p) {
        float d = glm::length(glm::vec2(p.x - origen.x, p.z - origen.z));
        return d < radio + 4.0f ? 0.6f : 0.9f;
    }

    Luz* luz() { return fuego; }

    // focos que van prendiendo alrededor a medida que el fuego avanza
    void emitir(Particulas& part, float dt) {
        part.emitirFuego(origen, radio * 0.75f, dt);
        for (int k = 0; k < 4; k++)
            if (radio > 0.6f + 0.2f * k) {
                float ang = 1.3f + 1.9f * k;
                part.emitirFuego(origen + glm::vec3(cos(ang), 0, sin(ang)) * radio * 0.8f, 0.28f, dt * 0.35f);
            }
    }

    void dibujar(Shader& sh, Malla* cubo, Lineas& lin) {
        lin.circulo(origen + glm::vec3(0, 0.04f, 0), radio, glm::vec3(1, 0.3f, 0));
    }

    string parametros() {
        stringstream ss;
        ss << "origen=(" << origen.x << "," << origen.z << ") radioMax=" << radioMax << " crecimiento=" << crecimiento << " m/s";
        return ss.str();
    }
};


// Escombros en puntos de paso; corta la luz y al inicio cuesta caminar.
class Sismo : public Escenario {
private:
    vector<glm::vec3> escombros;
    int semilla;
    float duracion, tPolvo;

public:
    Sismo(const vector<glm::vec3>& puntosDePaso, int semilla = 7, int bloqueos = 2, float duracion = 6.0f) : Escenario("Sismo") {
        this->semilla = semilla;
        this->duracion = duracion;
        tPolvo = 0;
        vector<glm::vec3> cand = puntosDePaso;
        srand(semilla);
        for (int k = 0; k < bloqueos && !cand.empty(); k++) {
            int i = rand() % cand.size();
            escombros.push_back(cand[i]);
            cand.erase(cand.begin() + i);
        }
    }

    void aplicar(Navegacion& nav) {
        for (glm::vec3 e : escombros)
            nav.bloquearCaja(e - glm::vec3(1.2f, 0, 1.2f), e + glm::vec3(1.2f, 0, 1.2f));
    }

    bool cortaLuz() { return true; }
    float temblor() { return t < duracion ? 0.05f * (1.0f - t / duracion) : 0.0f; }
    float factorVelocidad(glm::vec3 p) { return t < duracion ? 0.4f : 0.85f; }
    float niebla() { return t < duracion * 3 ? 0.02f : 0.008f; }

    void emitir(Particulas& part, float dt) {
        if (t > duracion * 2) return;
        tPolvo += dt;
        if (tPolvo < 0.15f) return;
        tPolvo = 0;
        for (glm::vec3 e : escombros) part.emitirPolvo(e, 1.3f, 3);
    }

    void piezas(Shader& sh, Malla* cubo) {
        for (size_t k = 0; k < escombros.size(); k++) {
            glm::vec3 e = escombros[k];
            // un monton de trozos irregulares de losa y viga: caen del techo uno tras otro y quedan en el piso
            for (int i = 0; i < 46; i++) {
                auto azar = [&](int s) { float v = sin((float)(i * 127 + (int)k * 311 + s * 74)) * 43758.5453f; return v - floor(v); };
                float ang = azar(1) * 6.2832f, dist = sqrt(azar(2)) * 1.05f;
                float tam = 0.08f + 0.30f * azar(3) * (1.0f - 0.45f * dist);
                float reposo = tam * 0.3f + max(0.0f, 0.75f - dist) * 0.55f * azar(4);
                float caida = max(0.0f, t - 0.3f - 1.6f * azar(5));
                float y = max(reposo, 4.6f - 4.9f * caida * caida);
                glm::vec3 color = glm::mix(glm::vec3(0.20f, 0.19f, 0.17f), glm::vec3(0.45f, 0.43f, 0.39f), azar(6));
                if (i % 9 == 0) color = glm::vec3(0.30f, 0.12f, 0.08f);          // pedazos de ladrillo
                caja(sh, cubo, e + glm::vec3(cos(ang) * dist, y, sin(ang) * dist),
                     glm::vec3(tam * (0.7f + azar(7)), tam * (0.35f + 0.5f * azar(8)), tam * (0.6f + 0.8f * azar(9))), color,
                     azar(10) * 6.28f + max(0.0f, y - reposo));
            }
            for (int i = 0; i < 3; i++)           // fierros doblados que asoman
                caja(sh, cubo, e + glm::vec3(0.3f * i - 0.3f, max(0.55f, 4.6f - 4.9f * t * t), 0.2f * i - 0.2f),
                     glm::vec3(1.1f, 0.025f, 0.025f), glm::vec3(0.12f, 0.07f, 0.05f), 0.9f * i + k);
        }
    }

    void dibujar(Shader& sh, Malla* cubo, Lineas& lin) {
        piezas(sh, cubo);
    }
    void dibujarSombra(Shader& sh, Malla* cubo) { piezas(sh, cubo); }

    string parametros() {
        stringstream ss;
        ss << "semilla=" << semilla << " bloqueos=" << escombros.size() << " duracion=" << duracion << " s";
        return ss.str();
    }
};


// Todos salen a la vez (congestion). Un carrito va y viene por el pasillo
// principal y un paso se traba entre tCierre y tCierre + duracionCierre.
class Evacuacion : public Escenario {
private:
    glm::vec3 ini, fin, puerta;
    float s, velCarrito, tCierre, duracionCierre;
    int celdaCarrito;
    bool puertaCerrada;

    glm::vec3 carrito() { return ini + (fin - ini) * s; }

public:
    Evacuacion(glm::vec3 ini, glm::vec3 fin, glm::vec3 puerta, float velCarrito = 0.8f, float tCierre = 5.0f, float duracionCierre = 10.0f)
        : Escenario("Evacuacion") {
        this->ini = ini;
        this->fin = fin;
        this->puerta = puerta;
        this->velCarrito = velCarrito;
        this->tCierre = tCierre;
        this->duracionCierre = duracionCierre;
        s = 0.3f;
        celdaCarrito = -1;
        puertaCerrada = false;
    }

    void actualizar(float dt) {
        Escenario::actualizar(dt);
        s += velCarrito * dt / glm::length(fin - ini);
        if (s > 1 || s < 0) { velCarrito = -velCarrito; s = min(max(s, 0.0f), 1.0f); }

        int c = (int)floor(glm::length(carrito() - ini) / 0.3f);
        if (c != celdaCarrito) { celdaCarrito = c; mapaCambio = true; }
        bool cerrada = t > tCierre && t < tCierre + duracionCierre;
        if (cerrada != puertaCerrada) { puertaCerrada = cerrada; mapaCambio = true; }
    }

    void aplicar(Navegacion& nav) {
        glm::vec3 c = carrito();
        nav.bloquearCaja(c - glm::vec3(0.35f, 0, 0.5f), c + glm::vec3(0.35f, 0, 0.5f));
        if (puertaCerrada) nav.bloquearCaja(puerta - glm::vec3(1.3f, 0, 0.5f), puerta + glm::vec3(1.3f, 0, 0.5f));
    }

    void piezas(Shader& sh, Malla* cubo) {
        // carrito de equipos: dos bandejas, parantes de metal, ruedas, un monitor y una caja
        glm::vec3 c = carrito(), metal(0.30f, 0.32f, 0.34f), bandeja(0.55f, 0.56f, 0.56f);
        caja(sh, cubo, c + glm::vec3(0, 0.28f, 0), glm::vec3(0.55f, 0.04f, 0.9f), bandeja);
        caja(sh, cubo, c + glm::vec3(0, 0.82f, 0), glm::vec3(0.55f, 0.04f, 0.9f), bandeja);
        for (float x : { -0.24f, 0.24f })
            for (float z : { -0.41f, 0.41f }) {
                caja(sh, cubo, c + glm::vec3(x, 0.52f, z), glm::vec3(0.035f, 0.86f, 0.035f), metal);
                caja(sh, cubo, c + glm::vec3(x, 0.05f, z), glm::vec3(0.05f, 0.1f, 0.1f), glm::vec3(0.04f));
            }
        caja(sh, cubo, c + glm::vec3(0, 1.1f, 0.12f), glm::vec3(0.06f, 0.36f, 0.56f), glm::vec3(0.03f));
        caja(sh, cubo, c + glm::vec3(0, 0.88f, 0.12f), glm::vec3(0.16f, 0.06f, 0.2f), metal);
        caja(sh, cubo, c + glm::vec3(0, 0.44f, -0.1f), glm::vec3(0.4f, 0.28f, 0.45f), glm::vec3(0.45f, 0.34f, 0.22f));
        if (puertaCerrada)
            caja(sh, cubo, puerta + glm::vec3(0, 1.0f, 0), glm::vec3(2.4f, 2.0f, 0.12f), glm::vec3(0.45f, 0.24f, 0.1f));
    }

    void dibujar(Shader& sh, Malla* cubo, Lineas& lin) { piezas(sh, cubo); }
    void dibujarSombra(Shader& sh, Malla* cubo) { piezas(sh, cubo); }

    string parametros() {
        stringstream ss;
        ss << "velCarrito=" << fabs(velCarrito) << " m/s paso trabado de " << tCierre << " a " << tCierre + duracionCierre << " s";
        return ss.str();
    }
};

#endif

#ifndef CAMARA_H
#define CAMARA_H

#include <GLFW/glfw3.h>
#include <glm/glm.hpp>
#include <glm/gtc/matrix_transform.hpp>
#include <string>
#include <cmath>
using namespace std;

class Camara {
protected:
    float fov, cerca, lejos;
    float tamOrtho;

    // M_TC lleva la camara a su lugar: columnas u, v, n y el ojo.
    // La vista es su inversa.
    glm::mat4 armarVista(glm::vec3 ojo, glm::vec3 objetivo, glm::vec3 arriba) {
        glm::vec3 n = glm::normalize(ojo - objetivo);
        glm::vec3 u = glm::normalize(glm::cross(arriba, n));
        glm::vec3 v = glm::cross(n, u);

        glm::mat4 Mtc(1.0f);
        Mtc[0] = glm::vec4(u, 0.0f);
        Mtc[1] = glm::vec4(v, 0.0f);
        Mtc[2] = glm::vec4(n, 0.0f);
        Mtc[3] = glm::vec4(ojo, 1.0f);
        return glm::inverse(Mtc);
    }

public:
    string nombre;
    bool ortografica;

    Camara(string nombre) {
        this->nombre = nombre;
        fov = 60.0f;
        cerca = 0.15f;
        lejos = 1500.0f;     // se ve el paisaje de la ciudad universitaria
        tamOrtho = 15.0f;
        ortografica = false;
    }
    virtual ~Camara() {}

    virtual glm::mat4 getVista() = 0;
    virtual glm::vec3 getPosicion() = 0;

    virtual void teclado(GLFWwindow* w, float dt) {}
    virtual void raton(float dx, float dy) {}
    virtual void rueda(float d) {}

    glm::mat4 getProyeccion(float aspecto) {
        if (ortografica) {
            float a = tamOrtho, b = tamOrtho * aspecto;
            return glm::ortho(-b, b, -a, a, cerca, lejos);
        }
        return glm::perspective(glm::radians(fov), aspecto, cerca, lejos);
    }
};


class CamaraLibre : public Camara {
private:
    glm::vec3 pos;
    float yaw, pitch, velocidad;

    glm::vec3 frente() {
        float y = glm::radians(yaw), p = glm::radians(pitch);
        return glm::normalize(glm::vec3(cos(p) * sin(y), sin(p), -cos(p) * cos(y)));
    }

public:
    CamaraLibre(glm::vec3 inicio, float yaw = 0.0f) : Camara("Libre") {
        pos = inicio;
        this->yaw = yaw;
        pitch = -8.0f;
        velocidad = 5.0f;
    }

    // inclinacion inicial, velocidad (m/s) y planos de recorte: para recorrer escenas grandes
    void configurar(float inclinacion, float vel, float planoCerca, float planoLejos) {
        pitch = inclinacion;
        velocidad = vel;
        cerca = planoCerca;
        lejos = planoLejos;
    }

    glm::mat4 getVista() { return armarVista(pos, pos + frente(), glm::vec3(0, 1, 0)); }
    glm::vec3 getPosicion() { return pos; }

    void teclado(GLFWwindow* w, float dt) {
        glm::vec3 f = frente();
        glm::vec3 der = glm::normalize(glm::cross(f, glm::vec3(0, 1, 0)));
        float d = velocidad * dt;
        if (glfwGetKey(w, GLFW_KEY_W) == GLFW_PRESS) pos += f * d;
        if (glfwGetKey(w, GLFW_KEY_S) == GLFW_PRESS) pos -= f * d;
        if (glfwGetKey(w, GLFW_KEY_D) == GLFW_PRESS) pos += der * d;
        if (glfwGetKey(w, GLFW_KEY_A) == GLFW_PRESS) pos -= der * d;
        if (glfwGetKey(w, GLFW_KEY_E) == GLFW_PRESS) pos.y += d;
        if (glfwGetKey(w, GLFW_KEY_Q) == GLFW_PRESS) pos.y -= d;
    }

    void raton(float dx, float dy) {
        yaw += dx * 0.15f;
        pitch -= dy * 0.15f;
        if (pitch > 89.0f) pitch = 89.0f;
        if (pitch < -89.0f) pitch = -89.0f;
    }
};


class CamaraOrbital : public Camara {
protected:
    glm::vec3 centro;
    float radio, theta, phi;   // phi: angulo desde el eje y

public:
    CamaraOrbital(glm::vec3 centro, float radio, string nombre = "Orbital") : Camara(nombre) {
        this->centro = centro;
        this->radio = radio;
        theta = 45.0f;
        phi = 55.0f;
    }

    glm::vec3 getPosicion() {
        float t = glm::radians(theta), p = glm::radians(phi);
        return centro + radio * glm::vec3(sin(p) * sin(t), cos(p), sin(p) * cos(t));
    }

    glm::mat4 getVista() { return armarVista(getPosicion(), centro, glm::vec3(0, 1, 0)); }

    // angulos iniciales: alrededor del eje y, y desde el eje y
    void ubicar(float alrededor, float desdeArriba) {
        theta = alrededor;
        phi = desdeArriba;
    }

    void raton(float dx, float dy) {
        theta -= dx * 0.3f;
        phi -= dy * 0.3f;
        if (phi < 5.0f) phi = 5.0f;
        if (phi > 175.0f) phi = 175.0f;
    }

    void rueda(float d) {
        radio -= d;
        if (radio < 1.0f) radio = 1.0f;
    }
};


// mira hacia abajo, por defecto ortografica (como un plano del edificio)
class CamaraCenital : public Camara {
private:
    glm::vec3 centro;
    float altura;

public:
    CamaraCenital(glm::vec3 centro) : Camara("Cenital") {
        this->centro = centro;
        altura = 40.0f;
        tamOrtho = 22.0f;
        ortografica = true;
    }

    glm::vec3 getPosicion() { return centro + glm::vec3(0, altura, 0); }

    // arriba = -z porque mirando en -y el vector (0,1,0) seria paralelo a n
    glm::mat4 getVista() { return armarVista(getPosicion(), centro, glm::vec3(0, 0, -1)); }

    void teclado(GLFWwindow* w, float dt) {
        float d = 8.0f * dt;
        if (glfwGetKey(w, GLFW_KEY_W) == GLFW_PRESS) centro.z -= d;
        if (glfwGetKey(w, GLFW_KEY_S) == GLFW_PRESS) centro.z += d;
        if (glfwGetKey(w, GLFW_KEY_A) == GLFW_PRESS) centro.x -= d;
        if (glfwGetKey(w, GLFW_KEY_D) == GLFW_PRESS) centro.x += d;
    }

    void rueda(float d) {
        tamOrtho -= d;
        if (tamOrtho < 2.0f) tamOrtho = 2.0f;
    }
};


// orbita alrededor del objeto seleccionado
class CamaraInspeccion : public CamaraOrbital {
public:
    CamaraInspeccion() : CamaraOrbital(glm::vec3(0), 4.0f, "Inspeccion") {
        fov = 45.0f;
    }

    void enfocar(glm::vec3 c, float tam) {
        centro = c;
        radio = tam * 2.0f + 1.5f;
    }
};


// va detras del agente, suavizada para que no tiemble
class CamaraSeguimiento : public Camara {
private:
    const glm::vec3* objetivo;
    const glm::vec3* rumbo;
    glm::vec3 pos;
    float distancia, altura;

public:
    CamaraSeguimiento() : Camara("Seguimiento") {
        objetivo = NULL;
        rumbo = NULL;
        pos = glm::vec3(0, 5, 10);
        distancia = 2.6f;
        altura = 1.85f;
    }

    void seguir(const glm::vec3* obj, const glm::vec3* dir) {
        objetivo = obj;
        rumbo = dir;
    }

    void teclado(GLFWwindow* w, float dt) {
        if (!objetivo) return;
        glm::vec3 d = (rumbo && glm::length(*rumbo) > 0.01f) ? glm::normalize(*rumbo) : glm::vec3(0, 0, -1);
        glm::vec3 deseada = *objetivo - d * distancia + glm::vec3(0, altura, 0);
        float k = 1.0f - exp(-4.0f * dt);
        pos += (deseada - pos) * k;
    }

    void rueda(float d) {
        distancia -= d * 0.5f;
        if (distancia < 1.5f) distancia = 1.5f;
    }

    glm::vec3 getPosicion() { return pos; }

    glm::mat4 getVista() {
        glm::vec3 mira = objetivo ? *objetivo + glm::vec3(0, 1.3f, 0) : glm::vec3(0);
        return armarVista(pos, mira, glm::vec3(0, 1, 0));
    }
};

#endif

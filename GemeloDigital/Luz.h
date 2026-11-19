#ifndef LUZ_H
#define LUZ_H

#include "Shader.h"
#include <string>

enum TipoLuz { DIRECCIONAL = 0, PUNTUAL = 1, FOCAL = 2 };

class Luz {
protected:
    string pref;   // "luces[i]."

    virtual void enviarDatos(Shader& sh) = 0;

public:
    glm::vec3 color;
    float intensidad;
    bool encendida;
    bool deEmergencia;
    bool controlable;   // la apaga el apagon (el fuego no)

    Luz(glm::vec3 color, float intensidad) {
        this->color = color;
        this->intensidad = intensidad;
        encendida = true;
        deEmergencia = false;
        controlable = true;
    }
    virtual ~Luz() {}

    virtual TipoLuz tipo() = 0;

    void enviar(Shader& sh, int i) {
        pref = "luces[" + to_string(i) + "].";
        sh.setInt(pref + "tipo", tipo());
        sh.setVec3(pref + "color", encendida ? color * intensidad : glm::vec3(0.0f));
        enviarDatos(sh);
    }
};


class LuzDireccional : public Luz {
public:
    glm::vec3 direccion;

    LuzDireccional(glm::vec3 dir, glm::vec3 color, float inten) : Luz(color, inten) {
        direccion = glm::normalize(dir);
    }
    TipoLuz tipo() { return DIRECCIONAL; }

protected:
    void enviarDatos(Shader& sh) {
        sh.setVec3(pref + "direccion", direccion);
    }
};


// atenuacion = 1 / (kc + kl*d + kq*d^2)
class LuzPuntual : public Luz {
public:
    glm::vec3 posicion;
    float kc, kl, kq;

    LuzPuntual(glm::vec3 pos, glm::vec3 color, float inten) : Luz(color, inten) {
        posicion = pos;
        kc = 1.0f;
        kl = 0.07f;
        kq = 0.017f;
    }
    TipoLuz tipo() { return PUNTUAL; }

protected:
    void enviarDatos(Shader& sh) {
        sh.setVec3(pref + "posicion", posicion);
        sh.setFloat(pref + "kc", kc);
        sh.setFloat(pref + "kl", kl);
        sh.setFloat(pref + "kq", kq);
    }
};


// puntual + cono; entre corteInt y corteExt se difumina el borde
class LuzFocal : public LuzPuntual {
public:
    glm::vec3 direccion;
    float corteInt, corteExt;   // grados

    LuzFocal(glm::vec3 pos, glm::vec3 dir, glm::vec3 color, float inten) : LuzPuntual(pos, color, inten) {
        direccion = glm::normalize(dir);
        corteInt = 20.0f;
        corteExt = 30.0f;
    }
    TipoLuz tipo() { return FOCAL; }

protected:
    void enviarDatos(Shader& sh) {
        LuzPuntual::enviarDatos(sh);
        sh.setVec3(pref + "direccion", direccion);
        sh.setFloat(pref + "cosInt", cos(glm::radians(corteInt)));
        sh.setFloat(pref + "cosExt", cos(glm::radians(corteExt)));
    }
};

#endif

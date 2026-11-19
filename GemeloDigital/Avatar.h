#ifndef AVATAR_H
#define AVATAR_H

#include "ModeloAnimado.h"

// Un integrante del grupo escaneado: su modelo con esqueleto (recursos/avatares/<nombre>/<nombre>.fbx)
// y las animaciones de Mixamo ya adaptadas a su esqueleto.
class Avatar {
public:
    string nombre;
    ModeloAnimado modelo;
    Clip *reposo, *caminar, *correr, *giro, *reaccion;

    Avatar(const string& n) : nombre(n) {
        reposo = caminar = correr = giro = reaccion = NULL;
    }

    bool cargar(const string& dirAnimaciones) {
        if (!modelo.cargar("recursos/avatares/" + nombre + "/" + nombre + ".fbx")) return false;
        const string& d = dirAnimaciones;
        reposo = modelo.cargarClip(d + "Breathing Idle.fbx", "reposo", true);
        // de "Start Walking" solo sirve el tramo donde ya camina a ritmo parejo (dos pasos)
        caminar = modelo.cargarClip(d + "Start Walking.fbx", "caminar", true, 1.25f, 2.65f);
        correr = modelo.cargarClip(d + "Sprint.fbx", "correr", true);
        giro = modelo.cargarClip(d + "Left Turn.fbx", "giro", true);
        reaccion = modelo.cargarClip(d + "Terrified.fbx", "reaccion", true);
        return reposo && caminar && correr && giro && reaccion;
    }
};

#endif

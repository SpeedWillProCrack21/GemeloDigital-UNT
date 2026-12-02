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
        caminar = modelo.cargarClip(d + "Start Walking.fbx", "caminar", true, 0.35f, true);
        correr = modelo.cargarClip(d + "Sprint.fbx", "correr", true, 0.5f, true);
        giro = modelo.cargarClip(d + "Left Turn.fbx", "giro", true, 0.4f, false, true);
        reaccion = modelo.cargarClip(d + "Terrified.fbx", "reaccion", true, 0.75f);
        if (caminar) caminar->rapido = correr;     // entre caminar y correr hay una mezcla continua (trote)
        return reposo && caminar && correr && giro && reaccion;
    }
};

#endif

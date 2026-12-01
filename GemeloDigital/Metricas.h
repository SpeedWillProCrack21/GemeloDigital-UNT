#ifndef METRICAS_H
#define METRICAS_H

#include "Agente.h"
#include <fstream>
#include <iostream>
#include <iomanip>
#include <ctime>

struct EventoSim {
    float t;
    string texto;
};

class Metricas {
public:
    vector<EventoSim> eventos;
    int colisiones;
    float densidadMax;     // personas por m^2
    int replanificaciones;
    float fpsSuma, fpsMin;  // rendimiento: cuadros por segundo medidos cada medio segundo
    int fpsMuestras;
    int ordenesDadas = 0;   // para las pruebas con --orden
    bool vozProbada = false;

    void cuadro(float fps) {
        fpsSuma += fps;
        fpsMin = fpsMuestras ? min(fpsMin, fps) : fps;
        fpsMuestras++;
    }

    Metricas() { reiniciar(); }

    void reiniciar() {
        eventos.clear();
        colisiones = 0;
        densidadMax = 0;
        replanificaciones = 0;
        fpsSuma = fpsMin = 0;
        fpsMuestras = 0;
    }

    void evento(float t, string texto) {
        eventos.push_back({ t, texto });
        cout << "[" << fixed << setprecision(1) << setw(6) << t << " s] " << texto << endl;
    }

    void exportar(string escenario, string params, float t, vector<Agente*>& agentes, vector<string>& nombresSalidas) {
        string base = "metricas_" + escenario + "_" + to_string((long)time(NULL));

        ofstream fa(base + "_agentes.csv");
        fa << "id,nombre,estado,salida,t_evacuacion_s,distancia_m,colisiones,t_espera_s,herido,brigadista\n";
        for (Agente* a : agentes) {
            fa << a->id << "," << a->nombre << "," << a->nombreEstado() << ","
               << (a->salida >= 0 ? nombresSalidas[a->salida] : "-") << ","
               << a->tEvacuado << "," << a->distancia << "," << a->colisiones << ","
               << a->tEspera << "," << a->herido << "," << a->brigadista << "\n";
        }

        ofstream fe(base + "_eventos.csv");
        fe << "t_s,evento\n";
        for (EventoSim& e : eventos) fe << e.t << ",\"" << e.texto << "\"\n";

        int evac = 0;
        float tMax = 0, suma = 0;
        for (Agente* a : agentes)
            if (a->estado == EVACUADO) { evac++; suma += a->tEvacuado; tMax = max(tMax, a->tEvacuado); }

        ofstream fr(base + "_resumen.txt");
        int bajando = 0;
        for (Agente* a : agentes) if (a->estado == BAJANDO) bajando++;
        fr << "Escenario: " << escenario << "\nParametros: " << params << "\n"
           << "Tiempo simulado: " << t << " s\n"
           << "En zona segura: " << evac << " de " << agentes.size() << " (bajando: " << bajando << ")\n"
           << "Tiempo medio de evacuacion: " << (evac ? suma / evac : 0) << " s\n"
           << "Tiempo total (ultimo evacuado): " << tMax << " s\n"
           << "Colisiones entre agentes: " << colisiones << "\n"
           << "Densidad maxima: " << densidadMax << " pers/m2\n"
           << "Replanificaciones de ruta: " << replanificaciones << "\n"
           << "Rendimiento: " << (fpsMuestras ? fpsSuma / fpsMuestras : 0) << " fps de media, " << fpsMin << " fps minimo\n";

        cout << "Metricas guardadas en " << base << "_*.csv / _resumen.txt" << endl;
    }
};

#endif

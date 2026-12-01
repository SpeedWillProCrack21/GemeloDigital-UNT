#ifndef VOZ_H
#define VOZ_H

#include "Microfono.h"
#include "Gemini.h"
#include <chrono>
#include <iostream>
#include <thread>

// Conversacion por voz: microfono -> Gemini (voz a orden) y, para responder, la voz de Windows (voz/voz.ps1),
// que ademas dice en que milisegundo suena cada visema. Todo corre en un hilo aparte: el dibujo y la
// simulacion no se detienen, y en cada cuadro se pregunta si ya hay resultado.
class Voz {
public:
    enum Fase { LIBRE, ESCUCHANDO, SINTETIZANDO };

    struct Resultado {
        Fase de = LIBRE;
        string error;
        Gemini::Respuesta oido;                  // lo que entendio Gemini
        vector<pair<float, int>> visemas;        // (segundo del audio, visema del motor)
        float duracion = 0;
        double msTurno = 0, msIA = 0;            // grabar el turno; consultar a Gemini
        chrono::steady_clock::time_point finHabla;
    };

private:
    thread hilo;
    atomic<bool> listo, cortar;
    Proceso proceso;
    Microfono micro;
    Gemini gemini;
    Fase fase;
    Resultado res;

    static double desde(chrono::steady_clock::time_point t) {
        return chrono::duration<double, milli>(chrono::steady_clock::now() - t).count();
    }

    // visema de Windows (0 a 21) -> visema del motor (tabla VISEMAS de Habla.h)
    static int visemaMotor(int v) {
        const int t[22] = { 0, 1, 1, 4, 2, 2, 3, 5, 4, 1, 4, 1, 8, 8, 8, 8, 8, 8, 7, 8, 8, 6 };
        return v >= 0 && v < 22 ? t[v] : 0;
    }

    void trabajarOir(string escena, string archivo) {
        Resultado r;
        r.de = ESCUCHANDO;
        auto t0 = chrono::steady_clock::now();
        if (archivo.empty()) {
            archivo = "voz/orden.wav";
            r.error = micro.grabar(archivo, cortar);
        }
        r.msTurno = desde(t0);
        r.finHabla = chrono::steady_clock::now();
        if (r.error.empty() && !cortar) {
            r.oido = gemini.interpretar(proceso, archivo, escena);
            r.error = r.oido.error;
            r.msIA = desde(r.finHabla);
        }
        remove("voz/orden.wav");                 // la grabacion de la voz no se guarda
        res = r;
        listo = true;
    }

    void trabajarDecir() {
        Resultado r;
        r.de = SINTETIZANDO;
        string salida;
        proceso.correr("powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File voz\\voz.ps1 "
                       "-Texto voz\\respuesta.txt -Wav voz\\respuesta.wav", "", salida);
        stringstream ss(salida);
        string l;
        while (getline(ss, l)) {
            int a = 0, b = 0;
            if (sscanf(l.c_str(), "VISEMA|%d|%d", &a, &b) == 2) r.visemas.push_back(make_pair(a / 1000.0f, visemaMotor(b)));
            else if (sscanf(l.c_str(), "DURACION|%d", &a) == 1) r.duracion = a / 1000.0f;
        }
        if (r.duracion <= 0) r.error = "no se pudo generar la voz: " + salida.substr(0, 160);
        res = r;
        listo = true;
    }

    static void sonar(const char* archivo) { PlaySoundA(archivo, NULL, archivo ? SND_ASYNC | SND_FILENAME : 0); }

public:
    Voz() : listo(false), cortar(false), fase(LIBRE) {}
    ~Voz() { cancelar(); }

    Fase ocupado() const { return fase; }
    bool oyendoVoz() const { return micro.oyoVoz; }

    // escena: texto con los lugares y el estado. archivo: para probar con un WAV en vez del microfono
    void escuchar(const string& escena, const string& archivo = "") {
        cancelar();
        fase = ESCUCHANDO;
        hilo = thread(&Voz::trabajarOir, this, escena, archivo);
    }

    void decir(const string& texto) {
        cancelar();
        ofstream f("voz/respuesta.txt", ios::binary);
        f << texto;
        f.close();
        fase = SINTETIZANDO;
        hilo = thread(&Voz::trabajarDecir, this);
    }

    void reproducir() { sonar("voz\\respuesta.wav"); }

    // interrumpe: deja de grabar, de consultar o de hablar
    void cancelar() {
        cortar = true;
        sonar(NULL);
        proceso.cancelar();
        if (hilo.joinable()) hilo.join();
        cortar = false;
        listo = false;
        fase = LIBRE;
    }

    // true una sola vez, cuando hay un resultado nuevo
    bool actualizar(Resultado& r) {
        if (!listo) return false;
        if (hilo.joinable()) hilo.join();
        r = res;
        listo = false;
        fase = LIBRE;
        return true;
    }
};

#endif

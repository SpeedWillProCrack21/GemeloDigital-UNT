#ifndef HABLA_H
#define HABLA_H

#include <string>
#include <vector>
#include <algorithm>
#include <cctype>
using namespace std;

// Forma de la boca para un grupo de sonidos: cuanto se abre la mandibula (grados) y cuanto se mueven
// las comisuras hacia afuera (sonrisa, E, I) o hacia adelante (O, U, labios juntos), en metros.
struct Visema {
    const char* nombre;
    float mandibula, ancho, adelante;
};

static const Visema VISEMAS[] = {
    { "reposo",     0.0f,  0.000f,  0.000f },
    { "A",         11.0f,  0.002f,  0.000f },
    { "E",          7.0f,  0.006f,  0.000f },
    { "I",          4.0f,  0.008f, -0.001f },
    { "O",          8.0f, -0.006f,  0.004f },
    { "U",          5.0f, -0.008f,  0.006f },
    { "M/B/P",      0.0f, -0.001f,  0.002f },
    { "F/V",        3.0f,  0.002f, -0.002f },
    { "consonante", 3.5f,  0.003f,  0.000f }
};

// Pasa un texto a una secuencia de visemas y la reproduce. Sin audio cada letra dura lo de una
// pronunciacion normal; con audio, la secuencia se estira a la duracion del audio.
class Habla {
private:
    struct Paso { float ini; int visema; };
    vector<Paso> pasos;
    float t, total;

    static int visemaDe(unsigned char c, unsigned char sig) {
        if (c == 0xC3) {                       // vocales con tilde en UTF-8
            if (sig == 0xA1) return 1;
            if (sig == 0xA9) return 2;
            if (sig == 0xAD) return 3;
            if (sig == 0xB3) return 4;
            if (sig == 0xBA || sig == 0xBC) return 5;
            return 8;
        }
        c = tolower(c);
        switch (c) {
            case 'a': return 1;
            case 'e': return 2;
            case 'i': case 'y': return 3;
            case 'o': return 4;
            case 'u': case 'w': return 5;
            case 'm': case 'b': case 'p': return 6;
            case 'f': case 'v': return 7;
        }
        if (isalpha(c)) return 8;
        return 0;
    }

public:
    float mandibula, ancho, adelante;          // lo que se ve ahora (va suavizado)

    Habla() {
        t = total = 0;
        mandibula = ancho = adelante = 0;
    }

    bool hablando() const { return t < total; }

    void decir(const string& texto, float duracion = -1) {
        pasos.clear();
        float ini = 0;
        for (size_t i = 0; i < texto.size(); i++) {
            unsigned char c = texto[i], sig = i + 1 < texto.size() ? texto[i + 1] : 0;
            if ((c & 0xC0) == 0x80) continue;  // resto de una letra UTF-8
            int v = visemaDe(c, sig);
            float d = v >= 1 && v <= 5 ? 0.09f : (v == 0 ? 0.05f : 0.06f);
            if (c == ',' || c == '.' || c == '!' || c == '?' || c == ';') d = 0.22f;
            Paso p = { ini, v };
            pasos.push_back(p);
            ini += d;
        }
        total = ini;
        if (duracion > 0 && total > 0) {
            for (Paso& p : pasos) p.ini *= duracion / total;
            total = duracion;
        }
        t = 0;
    }

    void callar() { t = total = 0; }

    // sincronizacion con el audio: cada visema con el segundo en que suena, tal como lo informa la voz
    void decirConTiempos(const vector<pair<float, int>>& visemas, float duracion) {
        pasos.clear();
        for (const pair<float, int>& v : visemas) {
            Paso p = { v.first, v.second };
            pasos.push_back(p);
        }
        total = duracion;
        t = 0;
    }

    float duracionEstimada() const { return total; }

    void avanzar(float dt) {
        int v = 0;
        if (hablando()) {
            size_t k = 0;
            while (k + 1 < pasos.size() && pasos[k + 1].ini <= t) k++;
            v = pasos.empty() ? 0 : pasos[k].visema;
            t += dt;
        }
        // la boca no salta de una forma a otra: se acerca a la nueva en unos 50 ms
        float a = min(1.0f, dt * 20.0f);
        mandibula += (VISEMAS[v].mandibula - mandibula) * a;
        ancho += (VISEMAS[v].ancho - ancho) * a;
        adelante += (VISEMAS[v].adelante - adelante) * a;
    }
};

#endif

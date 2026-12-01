#ifndef MICROFONO_H
#define MICROFONO_H

#include "Proceso.h"
#include <mmsystem.h>
#include <atomic>
#include <cmath>
#include <fstream>

// Captura del microfono con la API waveIn de Windows (16 kHz, mono, 16 bits). Detecta solo el inicio del turno
// (la energia supera el ruido de fondo) y el final (1.2 s de silencio), y guarda la orden como WAV.
class Microfono {
private:
    static const int FRECUENCIA = 16000, BLOQUE = 1600;     // bloques de 0.1 s

    static void guardarWav(const string& ruta, const vector<short>& m) {
        ofstream f(ruta, ios::binary);
        auto u32 = [&](unsigned int v) { f.write((const char*)&v, 4); };
        auto u16 = [&](unsigned short v) { f.write((const char*)&v, 2); };
        unsigned int bytes = m.size() * 2;
        f.write("RIFF", 4); u32(36 + bytes); f.write("WAVEfmt ", 8); u32(16); u16(1); u16(1);
        u32(FRECUENCIA); u32(FRECUENCIA * 2); u16(2); u16(16); f.write("data", 4); u32(bytes);
        f.write((const char*)m.data(), bytes);
    }

public:
    atomic<bool> oyoVoz;       // para avisar en pantalla que ya te esta escuchando

    Microfono() : oyoVoz(false) {}

    // devuelve "" si grabo una orden, o el motivo del fallo
    string grabar(const string& ruta, atomic<bool>& cancelar) {
        WAVEFORMATEX fmt = {};
        fmt.wFormatTag = WAVE_FORMAT_PCM;
        fmt.nChannels = 1;
        fmt.nSamplesPerSec = FRECUENCIA;
        fmt.wBitsPerSample = 16;
        fmt.nBlockAlign = 2;
        fmt.nAvgBytesPerSec = FRECUENCIA * 2;
        HWAVEIN in;
        if (waveInOpen(&in, WAVE_MAPPER, &fmt, 0, 0, CALLBACK_NULL) != MMSYSERR_NOERROR)
            return "no se pudo abrir el microfono (revisa el dispositivo de entrada y los permisos de Windows)";
        const int N = 8;
        vector<short> datos[N];
        WAVEHDR cab[N] = {};
        for (int i = 0; i < N; i++) {
            datos[i].resize(BLOQUE);
            cab[i].lpData = (LPSTR)datos[i].data();
            cab[i].dwBufferLength = BLOQUE * 2;
            waveInPrepareHeader(in, &cab[i], sizeof(WAVEHDR));
            waveInAddBuffer(in, &cab[i], sizeof(WAVEHDR));
        }
        waveInStart(in);

        vector<short> todo;
        oyoVoz = false;
        float ruido = 0;
        int bloques = 0, silencio = 0, siguiente = 0, esperando = 0, inicio = 0;
        while (!cancelar && bloques < 200) {                  // tope de 20 s
            if (!(cab[siguiente].dwFlags & WHDR_DONE)) { Sleep(10); if (++esperando > 300) break; continue; }
            esperando = 0;
            double suma = 0;
            for (short s : datos[siguiente]) suma += (double)s * s;
            float energia = (float)sqrt(suma / BLOQUE);
            todo.insert(todo.end(), datos[siguiente].begin(), datos[siguiente].end());
            bloques++;
            if (bloques <= 4) ruido += energia / 4;           // los primeros 0.4 s miden el ruido de fondo
            else {
                float umbral = max(350.0f, ruido * 2.5f);
                if (energia > umbral) {
                    if (!oyoVoz) inicio = max(0, (bloques - 4) * BLOQUE);
                    oyoVoz = true;
                    silencio = 0;
                } else if (oyoVoz && ++silencio >= 12) break;   // fin del turno
                else if (!oyoVoz && bloques > 74) break;        // 7 s sin hablar
            }
            cab[siguiente].dwFlags &= ~WHDR_DONE;
            waveInAddBuffer(in, &cab[siguiente], sizeof(WAVEHDR));
            siguiente = (siguiente + 1) % N;
        }
        waveInStop(in);
        waveInReset(in);
        for (int i = 0; i < N; i++) waveInUnprepareHeader(in, &cab[i], sizeof(WAVEHDR));
        waveInClose(in);
        if (cancelar) return "cancelado";
        if (!oyoVoz) return "silencio: no escuche ninguna orden";
        todo.erase(todo.begin(), todo.begin() + min((size_t)inicio, todo.size()));
        guardarWav(ruta, todo);
        return "";
    }
};

#endif

#ifndef GEMINI_H
#define GEMINI_H

#include "Proceso.h"
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <sstream>

// Cliente de la API de Google Gemini (modelo de lenguaje que tambien escucha audio). Se le manda el WAV de la
// orden y el estado de la escena, y responde en JSON: lo que oyo, la orden reescrita con nuestras palabras y su
// confianza. Gemini NO ejecuta nada ni inventa resultados: la orden pasa por la validacion de Ordenes.h.
// La clave se lee de config.txt (no se sube al repositorio). La peticion HTTPS la hace curl, que trae Windows.
class Gemini {
private:
    string clave, modelo;

    static string base64(const string& d) {
        static const char* t = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
        string r;
        for (size_t i = 0; i < d.size(); i += 3) {
            unsigned int v = (unsigned char)d[i] << 16;
            if (i + 1 < d.size()) v |= (unsigned char)d[i + 1] << 8;
            if (i + 2 < d.size()) v |= (unsigned char)d[i + 2];
            r += t[v >> 18];
            r += t[(v >> 12) & 63];
            r += i + 1 < d.size() ? t[(v >> 6) & 63] : '=';
            r += i + 2 < d.size() ? t[v & 63] : '=';
        }
        return r;
    }

    static string escapar(const string& s) {
        string r;
        for (char c : s) {
            if (c == '"' || c == '\\') { r += '\\'; r += c; }
            else if (c == '\n') r += "\\n";
            else if ((unsigned char)c >= 32) r += c;
        }
        return r;
    }

public:
    struct Respuesta {
        string error, transcripcion, orden, charla, nombre;
        float confianza = 0;
    };

    // valor del campo "nombre" de un JSON: texto (ya sin escapes) o numero
    static bool campo(const string& j, const string& nombre, string& v) {
        size_t i = j.find("\"" + nombre + "\"");
        if (i == string::npos) return false;
        i = j.find(':', i + nombre.size() + 2);
        if (i == string::npos) return false;
        i = j.find_first_not_of(" \r\n\t", i + 1);
        if (i == string::npos) return false;
        v.clear();
        if (j[i] != '"') {
            while (i < j.size() && (isdigit((unsigned char)j[i]) || j[i] == '.' || j[i] == '-')) v += j[i++];
            return !v.empty();
        }
        for (i++; i < j.size() && j[i] != '"'; i++) {
            if (j[i] != '\\') { v += j[i]; continue; }
            char c = j[++i];
            if (c == 'n') v += ' ';
            else if (c == 'u' && i + 4 < j.size()) {           // \uXXXX a UTF-8
                int u = strtol(j.substr(i + 1, 4).c_str(), NULL, 16);
                i += 4;
                if (u < 128) v += (char)u;
                else if (u < 2048) { v += (char)(0xC0 | (u >> 6)); v += (char)(0x80 | (u & 63)); }
            } else v += c;
        }
        return true;
    }

    // config.txt:  GEMINI_API_KEY=...   y opcional  GEMINI_MODELO=...
    bool leerConfig(const string& ruta = "config.txt") {
        clave.clear();
        modelo = "gemini-flash-latest";
        ifstream f(ruta);
        string l;
        while (getline(f, l)) {
            while (!l.empty() && isspace((unsigned char)l.back())) l.pop_back();
            if (l.compare(0, 15, "GEMINI_API_KEY=") == 0) clave = l.substr(15);
            if (l.compare(0, 14, "GEMINI_MODELO=") == 0) modelo = l.substr(14);
        }
        return !clave.empty();
    }

    Respuesta interpretar(Proceso& proceso, const string& rutaWav, const string& escena) {
        Respuesta r;
        if (!leerConfig()) { r.error = "falta la clave: crea config.txt con GEMINI_API_KEY=tu_clave"; return r; }
        for (char c : clave + modelo)
            if (!isalnum((unsigned char)c) && c != '-' && c != '_' && c != '.') { r.error = "config.txt tiene caracteres no validos"; return r; }
        ifstream f(rutaWav, ios::binary);
        stringstream wav;
        wav << f.rdbuf();
        if (wav.str().empty()) { r.error = "no hay audio"; return r; }

        string instrucciones =
            "Eres el interprete de ordenes de voz de un simulador de evacuacion. Escucha el audio en espanol y responde "
            "SOLO un JSON con: transcripcion (lo que se dijo, literal), orden (la misma peticion reescrita en espanol simple "
            "usando unicamente estas formas, unidas con ' y luego ' si son varias: 've a <lugar>', 'detente', "
            "'acompana al mas alejado' / 'sigue al agente <numero>' / 'sigue al herido', 'verifica <lugar>', "
            "'donde esta el herido' / 'dime tu posicion', 'evacuen todos', 'bloquea <lugar>', 'apaga las luces', "
            "'enciende las luces', 'activa las luces de emergencia', 'dame el estado', 'compara las rutas', "
            "'simula un incendio cerca de <lugar>', 'simula un sismo', 'repite'. Si el audio no pide nada de esto, es ambiguo, "
            "peligroso o solo hay ruido, deja orden vacia), charla y confianza (0 a 1, que tan seguro estas de haber entendido). "
            "Si en vez de una orden es una PREGUNTA o un saludo a uno de los personajes (Alonso, Fernando, Sanguinetti o Charlie), "
            "deja orden vacia y escribe en charla lo que ese personaje contestaria en primera persona, en una o dos frases cortas. "
            "Para datos del simulador usa SOLO los de abajo y si no estan di que no lo sabes. No inventes resultados ni posiciones. "
            "Agrega tambien el campo nombre: a cual de los cuatro le hablan, exactamente Alonso, Fernando, Sanguinetti o "
            "Charlie, o vacio. A Sanguinetti tambien lo llaman Jean (suena parecido a 'yan'). "
            "Datos actuales de la escena: " + escena;
        string cuerpo = "{\"contents\":[{\"parts\":[{\"text\":\"" + escapar(instrucciones) +
                        "\"},{\"inline_data\":{\"mime_type\":\"audio/wav\",\"data\":\"" + base64(wav.str()) +
                        "\"}}]}],\"generationConfig\":{\"temperature\":0,\"responseMimeType\":\"application/json\"}}";
        ofstream p("voz/peticion.json", ios::binary);
        p << cuerpo;
        p.close();

        // la clave viaja a curl por su entrada: no queda en la linea de comandos ni en otro archivo
        string entrada = "header = \"x-goog-api-key: " + clave + "\"\n"
                         "header = \"Content-Type: application/json\"\n";
        string salida;
        // si un modelo esta saturado o sin cupo, se prueba con otro: el configurado, uno ligero, otro mas y se repite
        const string modelos[] = { modelo, "gemini-flash-lite-latest", "gemini-2.5-flash", modelo };
        string texto, fallo;
        for (int k = 0; k < 4 && texto.empty(); k++) {
            string salida, detalle;
            bool ok = proceso.correr("curl.exe -s -S --max-time 30 -K - --data-binary @voz/peticion.json "
                                     "https://generativelanguage.googleapis.com/v1beta/models/" + modelos[k] + ":generateContent",
                                     entrada, salida);
            if (!ok) { fallo = "sin conexion con Gemini: " + salida.substr(0, 160); break; }     // sin red o cancelado
            if (campo(salida, "text", texto)) break;
            fallo = "Gemini respondio con error: " + (campo(salida, "message", detalle) ? detalle : salida.substr(0, 160));
            if (salida.find("API key") != string::npos || salida.find("API_KEY") != string::npos) break;   // la clave esta mal
            cout << "[voz] " << modelos[k] << " no respondio, pruebo con otro modelo..." << endl;
            Sleep(800);
        }
        remove("voz/peticion.json");                        // el audio no se conserva
        if (texto.empty()) { r.error = fallo; return r; }
        string conf;
        if (!campo(texto, "transcripcion", r.transcripcion) || !campo(texto, "orden", r.orden)) {
            r.error = "la respuesta de Gemini no cumple el formato esperado";
            return r;
        }
        campo(texto, "charla", r.charla);
        campo(texto, "nombre", r.nombre);
        r.confianza = campo(texto, "confianza", conf) ? (float)atof(conf.c_str()) : 0.0f;
        return r;
    }
};

#endif

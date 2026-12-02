#ifndef TEXTURA_H
#define TEXTURA_H

#include <glad/gl.h>
#define STB_IMAGE_IMPLEMENTATION
#include <stb/stb_image.h>
#include <string>
#include <map>
#include <iostream>
using namespace std;

class Textura {
private:
    static map<string, GLuint>& cache() {
        static map<string, GLuint> c;
        return c;
    }

    // srgb = true para texturas de color: OpenGL las pasa a lineal al leerlas
    static GLuint subir(unsigned char* datos, int w, int h, bool srgb) {
        GLuint id;
        glGenTextures(1, &id);
        glBindTexture(GL_TEXTURE_2D, id);
        glTexImage2D(GL_TEXTURE_2D, 0, srgb ? GL_SRGB8_ALPHA8 : GL_RGBA8, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, datos);
        glGenerateMipmap(GL_TEXTURE_2D);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        return id;
    }

public:
    static GLuint cargar(const string& ruta, bool srgb) {
        string clave = ruta + (srgb ? "#s" : "#l");
        if (cache().count(clave)) return cache()[clave];

        int w, h, n;
        unsigned char* d = stbi_load(ruta.c_str(), &w, &h, &n, 4);
        if (!d) {
            cout << "No se pudo cargar la textura " << ruta << endl;
            return cache()[clave] = 0;
        }
        GLuint id = subir(d, w, h, srgb);
        stbi_image_free(d);
        return cache()[clave] = id;
    }

    // imagen comprimida (png/jpg) que viene dentro de otro archivo, como en los FBX de Mixamo
    static GLuint desdeMemoria(const unsigned char* bytes, int tam, bool srgb) {
        int w, h, n;
        unsigned char* d = stbi_load_from_memory(bytes, tam, &w, &h, &n, 4);
        if (!d) return 0;
        GLuint id = subir(d, w, h, srgb);
        stbi_image_free(d);
        return id;
    }
};

#endif

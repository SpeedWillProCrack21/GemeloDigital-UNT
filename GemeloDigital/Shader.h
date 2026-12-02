#ifndef SHADER_H
#define SHADER_H

#include <glad/gl.h>
#include <glm/glm.hpp>
#include <glm/gtc/type_ptr.hpp>
#include <string>
#include <vector>
#include <unordered_map>
#include <fstream>
#include <sstream>
#include <iostream>
using namespace std;

class Shader {
private:
    GLuint id;
    unordered_map<string, GLint> ubicaciones;   // glGetUniformLocation busca por texto: se hace una vez por nombre

    GLint u(const string& n) {
        auto it = ubicaciones.find(n);
        if (it != ubicaciones.end()) return it->second;
        GLint l = glGetUniformLocation(id, n.c_str());
        ubicaciones[n] = l;
        return l;
    }

    string leerArchivo(const string& ruta) {
        ifstream f(ruta);
        if (!f.is_open()) {
            cout << "No se pudo abrir " << ruta << endl;
            return "";
        }
        stringstream ss;
        ss << f.rdbuf();
        return ss.str();
    }

    GLuint compilar(GLenum tipo, const string& codigo) {
        GLuint s = glCreateShader(tipo);
        const char* c = codigo.c_str();
        glShaderSource(s, 1, &c, NULL);
        glCompileShader(s);

        int ok;
        glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
        if (!ok) {
            char log[1024];
            glGetShaderInfoLog(s, 1024, NULL, log);
            cout << "Error en shader:\n" << log << endl;
        }
        return s;
    }

public:
    Shader() { id = 0; }

    bool cargar(const string& rutaVert, const string& rutaFrag) {
        GLuint vs = compilar(GL_VERTEX_SHADER, leerArchivo(rutaVert));
        GLuint fs = compilar(GL_FRAGMENT_SHADER, leerArchivo(rutaFrag));

        id = glCreateProgram();
        glAttachShader(id, vs);
        glAttachShader(id, fs);
        glLinkProgram(id);

        int ok;
        glGetProgramiv(id, GL_LINK_STATUS, &ok);
        if (!ok) {
            char log[1024];
            glGetProgramInfoLog(id, 1024, NULL, log);
            cout << "Error al enlazar:\n" << log << endl;
        }
        glDeleteShader(vs);
        glDeleteShader(fs);
        return ok;
    }

    void usar() { glUseProgram(id); }

    void setInt(const string& n, int v) { glUniform1i(u(n), v); }
    void setFloat(const string& n, float v) { glUniform1f(u(n), v); }
    void setVec4(const string& n, const glm::vec4& v) { glUniform4fv(u(n), 1, glm::value_ptr(v)); }
    void setVec2(const string& n, const glm::vec2& v) { glUniform2fv(u(n), 1, glm::value_ptr(v)); }
    void setVec3(const string& n, const glm::vec3& v) { glUniform3fv(u(n), 1, glm::value_ptr(v)); }
    void setMat3(const string& n, const glm::mat3& m) { glUniformMatrix3fv(u(n), 1, GL_FALSE, glm::value_ptr(m)); }
    void setMat4v(const string& n, const vector<glm::mat4>& m) { glUniformMatrix4fv(u(n), m.size(), GL_FALSE, glm::value_ptr(m[0])); }
    void setMat4(const string& n, const glm::mat4& m) { glUniformMatrix4fv(u(n), 1, GL_FALSE, glm::value_ptr(m)); }
};

#endif

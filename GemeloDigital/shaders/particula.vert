#version 330 core
layout (location = 0) in vec2 aEsquina;
layout (location = 1) in vec4 aPosTam;     // xyz centro, w tamanio
layout (location = 2) in vec4 aDatos;      // edad (0..1), giro, semilla, tipo

uniform mat4 vista;
uniform mat4 proyeccion;

out vec2 uv;
out float edad;
out float semilla;
out float tipo;

void main() {
    // las filas de la matriz vista son los ejes derecha y arriba de la camara en mundo
    vec3 derecha = vec3(vista[0][0], vista[1][0], vista[2][0]);
    vec3 arriba = vec3(vista[0][1], vista[1][1], vista[2][1]);

    float c = cos(aDatos.y), s = sin(aDatos.y);
    vec2 e = vec2(c * aEsquina.x - s * aEsquina.y, s * aEsquina.x + c * aEsquina.y) * aPosTam.w;

    vec3 p = aPosTam.xyz + derecha * e.x + arriba * e.y;
    uv = aEsquina * 2.0;
    edad = aDatos.x;
    semilla = aDatos.z;
    tipo = aDatos.w;
    gl_Position = proyeccion * vista * vec4(p, 1.0);
}

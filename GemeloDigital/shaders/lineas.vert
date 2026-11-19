#version 330 core
layout (location = 0) in vec3 aPos;
layout (location = 1) in vec3 aColor;

uniform mat4 vista;
uniform mat4 proyeccion;
out vec3 color;

void main() {
    color = aColor;
    gl_Position = proyeccion * vista * vec4(aPos, 1.0);
}

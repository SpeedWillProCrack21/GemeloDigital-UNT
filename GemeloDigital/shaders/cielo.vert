#version 330 core
uniform mat4 inversa;
out vec3 direccion;

void main() {
    // un solo triangulo que cubre toda la pantalla
    vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2) * 2.0 - 1.0;
    vec4 lejos = inversa * vec4(p, 1.0, 1.0);
    direccion = lejos.xyz / lejos.w;
    gl_Position = vec4(p, 0.0, 1.0);
}

#version 330 core
in float altura;
uniform float corteY;

// Solo interesa la profundidad, que OpenGL escribe sola.
// El techo no proyecta sombra: la luz cenital representa las luminarias.
void main() {
    if (altura > corteY) discard;
}

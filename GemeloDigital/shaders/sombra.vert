#version 330 core
layout (location = 0) in vec3 aPos;
layout (location = 3) in ivec4 aHuesos;
layout (location = 4) in vec4 aPesos;

uniform mat4 modelo;
uniform mat4 matrizLuz;
uniform bool conHuesos;
uniform mat4 huesos[80];

out float altura;

void main() {
    vec4 p = vec4(aPos, 1.0);
    if (conHuesos) {
        mat4 piel = aPesos.x * huesos[aHuesos.x] + aPesos.y * huesos[aHuesos.y]
                  + aPesos.z * huesos[aHuesos.z] + aPesos.w * huesos[aHuesos.w];
        p = piel * p;
    }
    vec4 pm = modelo * p;
    altura = pm.y;
    gl_Position = matrizLuz * pm;
}

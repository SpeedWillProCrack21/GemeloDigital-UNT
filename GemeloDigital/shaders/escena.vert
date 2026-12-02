#version 330 core
layout (location = 0) in vec3 aPos;
layout (location = 1) in vec3 aNormal;
layout (location = 2) in vec2 aUv;
layout (location = 3) in ivec4 aHuesos;
layout (location = 4) in vec4 aPesos;

uniform mat4 modelo;
uniform mat3 matNormal;      // inversa transpuesta de modelo (3x3)
uniform mat4 vista;
uniform mat4 proyeccion;
uniform mat4 matrizLuz;      // proyeccion * vista de la luz que da sombra

uniform bool conHuesos;
uniform mat4 geoAModelo;     // geometria del avatar -> modelo en reposo (para ubicar la boca)
out vec3 posReposo;
uniform mat4 huesos[80];

out vec3 posMundo;
out vec3 normal;
out vec2 uv;
out vec4 posLuz;

void main() {
    vec4 p = vec4(aPos, 1.0);
    posReposo = conHuesos ? vec3(geoAModelo * p) : vec3(0.0);
    vec3 n = aNormal;

    if (conHuesos) {
        // skinning lineal: mezcla de las matrices de los huesos segun su peso
        mat4 piel = aPesos.x * huesos[aHuesos.x] + aPesos.y * huesos[aHuesos.y]
                  + aPesos.z * huesos[aHuesos.z] + aPesos.w * huesos[aHuesos.w];
        p = piel * p;
        n = mat3(piel) * n;
    }

    vec4 pm = modelo * p;
    posMundo = pm.xyz;
    normal = matNormal * n;
    uv = aUv;
    posLuz = matrizLuz * pm;
    gl_Position = proyeccion * vista * pm;
}

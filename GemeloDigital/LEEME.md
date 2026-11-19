# Gemelo Digital - Computación Gráfica 2026

## Compilar
Abrir `GemeloDigital.dev` en Red Panda C++ (compilador MinGW 64 bits) y ejecutar.
La primera compilación demora más por `ufbx.c`.
El .exe debe correr desde la carpeta del proyecto (lee `shaders/` y `recursos/`).

## Dependencias
| Librería | Uso | Por qué |
|---|---|---|
| GLFW 3.4 | ventana, teclado, ratón | crear el contexto OpenGL 3.3 Core |
| GLAD (gl 3.3 core) | carga de funciones OpenGL (incluye `samplerBuffer` para la BVH) | en Windows las funciones >1.1 se cargan en tiempo de ejecución |
| GLM 1.0.1 | vectores, matrices, cuaterniones | mismas convenciones que GLSL |
| cgltf | leer archivos glTF | el pabellón se exporta de Blender en glTF; un solo .h, sin instalar nada |
| ufbx | leer archivos FBX | personaje y animaciones de Mixamo (esqueleto, pesos, curvas) |
| stb_image | decodificar PNG/JPG | texturas |

El render, las sombras, el skinning, las partículas, la navegación y la simulación son código propio.

## Recursos y licencias
| Recurso | Autor / origen | Licencia |
|---|---|---|
| Pabellón de Informática (geometría y texturas) | modelado por el grupo con medidas y fotos propias | propio |
| Texturas floor_tiles_06, beige_wall_001, concrete_floor_03 | Poly Haven | CC0 (ya no se usan) |
| Personaje y animaciones | Mixamo (Adobe) | uso libre en proyectos, no redistribuir sueltos |

**Provisional:** el personaje es de Mixamo y solo sirve para probar; se reemplaza por los avatares de los integrantes.

## Carpetas del repositorio
| Carpeta | Contenido |
|---|---|
| `GemeloDigital/` | motor (abrir `GemeloDigital.dev`) |
| `GemeloDigital/recursos/escaneos/<nombre>/` | escaneo de cada integrante (KIRI Engine, OBJ + MTL + JPG) |
| `referencias/pabellon/` | fotos del pabellón tomadas por el grupo (`indice.txt` da el nombre original) |
| `referencias/texturas/` | fotos de frente para sacar texturas |
| `herramientas/` | scripts de Blender y Python |
| `docs/` | enunciado e informes |

## Pabellón (modelo propio)
Se genera con Blender 5.3 desde `referencias/medidas.json`:
```
blender --background --factory-startup --python herramientas/generar_pabellon.py -- referencias/medidas.json GemeloDigital/recursos/pabellon --render docs/img
```
Salida: `recursos/pabellon/pabellon.glb` (geometría y materiales por nombre) y `pabellon_datos.txt`
(ambientes, puertas, salidas y luminarias en coordenadas del motor). `docs/img/` guarda vistas de control.

Medidas tomadas: altura de piso a techo 5 a 5.5 m (se usa 5.25 m); distribución de ambientes según la
descripción del grupo (`referencias/medidas.txt`) y el croquis de la secretaría y la escalera
(`referencias/croquis_secretaria_escalera.png`).
Medidas estimadas de las fotos (`referencias/pabellon/`, ver `referencias/analisis_fotos.md`): baldosa de 0.4 m;
pasillo de 6 m (foto 11: en el fondo es 1.6 veces más ancho que alto; foto 3: más de 4.5 m junto a la cabina) y 56 m de largo; ambientes de 9 m de fondo (foto 15: 4 pares de carpetas con sus pasillos); Info 1 e Info 2 de 10.5 m (48 carpetas),
Info 3 de 13 m (70 carpetas), Laboratorio A de 10 m (el más chico); una puerta por ambiente de 1.0 × 2.4 m con sobreluz
(Laboratorio A: doble hoja de 1.5 m) que abre hacia el pasillo; ventanas exteriores de 2.3 × 2.7 m con alféizar a 1.2 m;
ventanas altas al pasillo de 3.6 a 4.6 m; zócalo de 1.2 m; vigas de 0.5 m cada 4 m; tarima de 0.2 m solo en las aulas;
cabinas de madera de 2.7 m de alto al fondo; escalera con contrahuella de 0.17 m y huella de 0.28 m. La zona de
secretaría sigue las proporciones del croquis.

Texturas desde fotos: `py herramientas/texturas_fotos.py referencias/pabellon GemeloDigital/recursos/texturas`.
`piso_terrazo` sale de dos baldosas de `foto_34` llevadas a un cuadrado con una homografía (esquinas marcadas a mano),
iluminación aplanada (división entre un desenfoque gaussiano), 2×2 baldosas con junta en los bordes para que repita
sin costura; normales y rugosidad salen de la junta y la luminancia.

Simplificaciones del pabellón:
- Es el tercer piso: solo se modela este piso y el primer tramo de la escalera que baja.
- Hay una sola entrada (mampara de vidrio hacia el descanso de la escalera). Un agente cuenta como evacuado al
  llegar al inicio de la escalera.
- Cada ambiente tiene una sola puerta. La ruta alternativa dentro del piso es la vuelta por la secretaría
  (puerta al pasillo y puerta al pasillo de profesores, que también sale al pasillo) y el paso a cada lado de la
  cabina de técnicos al fondo.
- Las puertas se modelan abiertas hacia el pasillo, como en las fotos; las hojas son obstáculos en el pasillo.

## Ray tracing propio
`TrazadoRayos.h` arma una BVH con los triángulos fijos del pabellón en coordenadas de mundo (división por la mediana
de los centroides en el eje más largo, hojas de hasta 4 triángulos). Los triángulos de más de 2.5 m (muros, piso,
losa) se parten antes por el punto medio del lado más largo, para que las cajas queden ajustadas. La misma BVH se
recorre en la CPU y en la GPU (dos `samplerBuffer`): prueba de losas contra las cajas y Möller–Trumbore contra los
triángulos, la misma matemática del selector.

Cómo se usa, pensando en que corra a más de 100 fps en una GTX 1660 Super:
- **Sombras precalculadas (CPU, al cargar):** desde una grilla de puntos cada 0.4 m se lanza un rayo de sombra hacia
  cada luz (61×15×152 puntos × 30 luces = 4.2 millones de rayos, 0.5 s en 12 hilos). El resultado queda en una
  textura 3D; el shader lee la visibilidad de cada luz con filtro trilineal, por eso la sombra sale suave como la de
  una luminaria real. Solo tapan muros, zócalos y tabiques: la luz de un ambiente ya no atraviesa las paredes.
- **Luz de cada triángulo (CPU, al cargar):** lo que se ve en un reflejo ya viene iluminado (con sus rayos de
  sombra), separado en luces normales y de emergencia para que el apagón y el parpadeo sigan funcionando.
- **Reflejos trazados (GPU, cada cuadro):** un rayo por píxel del terrazo pulido y del espejo, en una pasada a media
  resolución (un cuarto de los rayos), mezclado con Fresnel de Schlick `F = F0 + (1 − F0)(1 − N·V)^5`
  (terrazo F0 = 0.04, espejo 0.9). Se traza hasta 12 m y solo donde F > 0.03 y a menos de 30 m de la cámara.
- Se vuelve a calcular todo si el gizmo mueve un objeto o se pone una barrera.

`K` cambia entre sin rayos, normal (lo anterior) y calidad (4 rayos de sombra por píxel hacia las luces más fuertes,
sin precálculo; sirve para comparar). `--sin-trazado`, `--calidad` y `--ventana 1920x1080` desde la línea de comandos.

| Resolución | Sin rayos | Normal | Calidad |
|---|---|---|---|
| 1280×720 | 277 a 386 fps | 164 a 314 fps | 11 a 17 fps |
| 1920×1080 | 171 a 285 fps | 100 a 199 fps | — |

Otras optimizaciones medidas: pasada previa de profundidad (el shader caro corre una vez por píxel visible), recorte
por frustum (los 6 planos se sacan de `P·V`; una caja queda fuera si su esquina más adentro de algún plano cae
afuera), ubicaciones de uniforms y matrices de cada objeto guardadas en vez de recalcularlas en cada pasada. En la
versión por píxel, los arreglos de 32 luces y varias llamadas a `trazar()` agotaban los registros de la GPU (de 4 a
más de 20 fps al quitarlos).

Simplificaciones: la BVH solo tiene la geometría fija (las personas no se reflejan ni tapan luces; sus sombras
salen del mapa de sombras); cada ambiente es una luz puntual, por eso puertas, columnas y vigas no tapan esa luz; el
fuego no entra en el precálculo; los vidrios no trazan reflejo (se vuelven más opacos en ángulo rasante).

## Controles
Tecla `H` dentro del programa. `F12` guarda una captura en `capturas/`.

Experimentos reproducibles por línea de comandos (misma semilla y mismo punto cada vez):
```
GemeloDigital.exe --escenario incendio --duracion 60
GemeloDigital.exe --escenario sismo --duracion 60 --capturas
```
`--escenario` arranca incendio, sismo o evacuacion al segundo 1; `--duracion` exporta las métricas a los N s del
escenario y cierra; `--capturas` guarda una imagen por cámara a los 3 s.

## Simplificaciones del modelo (académicas)
- Navegación en grilla de 0.3 m con 8 vecinos, generada desde la geometría; A* con heurística octil y suavizado de ruta por línea de vista.
- Velocidad de caminata 1.1 a 1.5 m/s; en emergencia se multiplica por 1.9 (1.2 si lleva a un herido). Aceleración máxima 3 m/s².
- Congestión: la velocidad baja linealmente con la densidad (personas por m²), mínimo 20 %.
- Incendio: círculo que crece a velocidad constante; cerca del fuego la velocidad baja al 60 % y la visibilidad cae con niebla exponencial bajo el techo.
- Sismo: escombros en puntos de paso elegidos al azar (semilla), corte de luz y velocidad al 40 % mientras dura.
- Colisión entre agentes como círculos de 0.25 m.
- Un agente pasa a "atrapado" si lleva 15 s sin ruta a ninguna salida.
- Iluminación: una luz cenital con mapa de sombras representa las luminarias del techo (el techo no proyecta sombra), más una luz puntual por ambiente en el centro de sus luminarias (el pasillo, una cada 4 luminarias), porque el shader admite 32 luces. Luces de emergencia en la escalera y cada 12 m del pasillo.
- Techo: lo que está por encima de 4.7 m (vigas, losa, luminarias) se oculta al mirar desde arriba y no proyecta sombra; el humo se acumula bajo esa altura.
- Vidrios: mezcla alfa en una pasada aparte, ordenados del más lejano al más cercano, sin escribir profundidad.

## Métricas
`F6` genera `metricas_<escenario>_<hora>_agentes.csv`, `_eventos.csv` y `_resumen.txt`.

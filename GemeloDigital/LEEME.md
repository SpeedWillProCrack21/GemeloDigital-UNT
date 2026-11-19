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
| Avatares de los 4 integrantes | escaneados por el grupo con KIRI Engine (celular) | propio |
| Animaciones (reposo, caminar, correr, giro, reacción) y esqueleto base | Mixamo (Adobe) | uso libre en proyectos, no redistribuir sueltos |

## Carpetas del repositorio
| Carpeta | Contenido |
|---|---|
| `GemeloDigital/` | motor (abrir `GemeloDigital.dev`) |
| `GemeloDigital/recursos/escaneos/<nombre>/` | escaneo de cada integrante (KIRI Engine, OBJ + MTL + JPG) |
| `GemeloDigital/recursos/avatares/<nombre>/` | avatar listo: `<nombre>.fbx` con esqueleto, pesos y textura adentro |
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
| 1920×1080, con los 4 avatares (25 × 30 mil triángulos) | 181 a 315 fps | 109 a 239 fps | — |

Otras optimizaciones medidas: pasada previa de profundidad (el shader caro corre una vez por píxel visible), recorte
por frustum (los 6 planos se sacan de `P·V`; una caja queda fuera si su esquina más adentro de algún plano cae
afuera), ubicaciones de uniforms y matrices de cada objeto guardadas en vez de recalcularlas en cada pasada. En la
versión por píxel, los arreglos de 32 luces y varias llamadas a `trazar()` agotaban los registros de la GPU (de 4 a
más de 20 fps al quitarlos).

Simplificaciones: la BVH solo tiene la geometría fija (las personas no se reflejan ni tapan luces; sus sombras
salen del mapa de sombras); cada ambiente es una luz puntual, por eso puertas, columnas y vigas no tapan esa luz; el
fuego no entra en el precálculo; los vidrios no trazan reflejo (se vuelven más opacos en ángulo rasante).

## Avatares de los integrantes
| Integrante | Altura | Triángulos | Observaciones del escaneo |
|---|---|---|---|
| Alonso (brigadista) | 1.68 m | 30 000 | brazos en T; el escaneo perdió las manos (los antebrazos terminan antes de la muñeca) |
| Fernando | 1.71 m | 30 000 | brazos a 30° bajo la horizontal, manos cortas; rodillas juntas |
| Sanguinetti | 1.72 m | 30 000 | lentes; camisa larga; vino girado 135° |
| Charlie | 1.68 m | 30 000 | brazos en A; el piso del escaneo vino inclinado |

**Captura.** Cada integrante se escaneó con KIRI Engine (fotogrametría con el celular, de pie y quieto). El escaneo
crudo está en `recursos/escaneos/<nombre>/` (OBJ, MTL y textura JPG).

**Limpieza** (`herramientas/limpiar_escaneo.py`, datos en `referencias/avatares.json`):
1. Piso y restos: en la franja de abajo se borran las caras casi horizontales (el piso; en Charlie venía inclinado,
   franja del 12 %) y se deja solo la pieza conectada más grande.
2. Orientación y escala: giro en Z para que mire al frente (Sanguinetti −135°, Charlie 90°), cadera en el origen, pies
   en z = 0 y escala a la altura real de cada uno.
3. Huecos (coronilla, plantas de los pies) tapados; cada vértice de la tapa toma la UV del borde, así sale del color
   del pelo o del zapato.
4. Se reduce a 55 mil triángulos y la textura queda en 2048 × 2048.

Se probó rehacer la malla (remallado por vóxeles de 6 mm, UV automáticas y horneado de la textura original), pero las
UV automáticas partían la superficie en miles de islas y el color salía como ruido; por eso se conservan la malla y
las UV de KIRI. Vistas de control: `docs/img/avatares_limpios.jpg`.

**Rig propio** (`herramientas/rig_escaneo.py`, Blender 5.3, salida `recursos/avatares/<nombre>/<nombre>.fbx`):
1. Malla a 30 mil triángulos; la cabeza se reduce menos (ahí van la boca y los visemas).
2. Esqueleto de Mixamo (65 huesos, sin las telas del personaje original) escalado a la altura. Cada hueso que se mueve
   gira con la rotación mínima entre su dirección vieja y la nueva, así conserva el giro propio de Mixamo y sirven las
   animaciones de Mixamo.
3. Articulaciones medidas en el escaneo:
   - **Tronco:** cadera, columna, cuello y cabeza se trasladan y estiran, pero conservan las direcciones del original.
     Las animaciones dan rotaciones absolutas: si la columna siguiera la panza del escaneo, al animar la cadera giraría.
   - **Hombro:** ancho del pecho hasta el primer hueco con el brazo; altura y profundidad desde la línea del brazo.
   - **Brazo:** la punta de los dedos es el vértice más lejano del hombro dentro de un cono hacia afuera. Codo y muñeca
     son el centro del brazo (promedio de un anillo de vértices) a 0.423 y 0.755 del largo, por las proporciones
     humanas (hombro-codo 0.186 H, codo-muñeca 0.146 H, mano 0.108 H). Si el brazo es más corto de lo normal (escaneo
     sin mano), van a su distancia normal del hombro.
   - **Piernas:** centro de la rebanada de cada pierna a la altura del muslo, la rodilla y el tobillo.
   - **Pie:** el punto más adelantado del pie.
4. Pesos propios. Para cada vértice:
   - se calcula la distancia a cada hueso como segmento;
   - se descartan los huesos que no "lo ven": un rayo desde el hueso que choca antes con otra superficie (brazo pegado
     al torso, mano junto al muslo);
   - no se cruzan los lados izquierdo y derecho;
   - peso = 1/(d + 0.01)^4;
   - se suaviza 6 veces con los vecinos de la malla y quedan los 4 mayores, normalizados.
5. Piernas: donde las rodillas o los muslos se tocaban en el escaneo, la malla une una pierna con la otra y al caminar
   se estiraba como una falda. Por eso se borran las caras de una franja de 8 mm en el medio, debajo de la entrepierna,
   y cada pierna es una pieza aparte.
6. Boca:
   - el mentón es donde el perfil de la cara avanza de golpe (rayos desde adelante);
   - la boca va entre el mentón y la punta de la nariz; si el color de la textura muestra una línea oscura entre los
     labios cerca de esa altura, se usa esa línea;
   - huesos nuevos `Mandibula` (gira delante de la oreja) y `ComisuraIzq`/`ComisuraDer`, hijos de `Head`;
   - los pesos de la mandíbula van de la línea de los labios hacia abajo, con curvas suaves hacia los costados y el
     cuello.

`docs/img/avatares_rig.jpg` muestra, para cada uno, las articulaciones sobre la malla, una pose de caminata y la boca
cerrada y abierta.

**En el motor** (`Avatar.h`, `ModeloAnimado.h`, `Habla.h`):
- Animaciones: de cada hueso se toma solo la rotación de la animación de Mixamo; el largo es el del avatar. La cadera
  pasa al espacio del avatar y su altura se escala por la razón entre caderas (unos 0.96 m del avatar contra 1.17 m del
  original), así los pies siguen en el piso y el ritmo de los pasos sale del avance ya escalado.
- Los 25 agentes se reparten entre los 4 avatares (agente i → avatar i mod 4). El agente 0 es el brigadista y usa el
  avatar de Alonso.
- Visemas (`Habla.h`): reposo, A, E, I, O, U, M/B/P, F/V y consonante. Cada uno da la abertura de la mandíbula (de 0 a
  14°) y el desplazamiento de las comisuras. Un texto se pasa letra por letra a visemas (vocales 90 ms, consonantes
  60 ms, pausas en la puntuación) y la boca pasa de una forma a otra en unos 50 ms. Con voz real, la secuencia se estira
  a la duración del audio. `F7` hace hablar al agente seleccionado.

Simplificaciones de los avatares:
- Las manos son un bloque (los dedos están en el esqueleto, pero sin pesos).
- La ropa se deforma con el cuerpo, sin simulación de tela.
- No hay interior de la boca: al abrirla se estira la textura.
- Entre los muslos queda la costura del corte.

## Controles
Tecla `H` dentro del programa. `F12` guarda una captura en `capturas/`. `F7` hace hablar al agente seleccionado.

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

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
- La facultad tiene 3 pisos. Se modela completo el tercero; de los otros dos, la caja de escalera con sus descansos.
  En el primero está la salida a la calle (posición provisional hasta tener fotos de la fachada). La puerta del
  pasillo del segundo piso está cerrada. La simulación todavía navega solo el tercer piso; `pabellon_datos.txt`
  ya trae los puntos del recorrido de bajada (líneas `bajada`).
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
| 1920×1080, con los 4 avatares (25 × 23 600 triángulos) | — | 111 a 235 fps | — |

Otras optimizaciones medidas: pasada previa de profundidad (el shader caro corre una vez por píxel visible), recorte
por frustum (los 6 planos se sacan de `P·V`; una caja queda fuera si su esquina más adentro de algún plano cae
afuera), ubicaciones de uniforms y matrices de cada objeto guardadas en vez de recalcularlas en cada pasada. En la
versión por píxel, los arreglos de 32 luces y varias llamadas a `trazar()` agotaban los registros de la GPU (de 4 a
más de 20 fps al quitarlos).

Simplificaciones: la BVH solo tiene la geometría fija (las personas no se reflejan ni tapan luces; sus sombras
salen del mapa de sombras); cada ambiente es una luz puntual, por eso puertas, columnas y vigas no tapan esa luz; el
fuego no entra en el precálculo; los vidrios no trazan reflejo (se vuelven más opacos en ángulo rasante).

## Facultad por fuera, escalera y paisaje
Todo sale de las fotos de `referencias/facultad/`. `herramientas/texturas_facultad.py` arma el ladrillo y las
mayólicas con piezas recortadas de las fotos (así repiten sin costura), el terrazo de la escalera y los carteles
(recorte con corrección de perspectiva). `generar_pabellon.py` (`fachada_exterior`) modela la fachada: paño con la
gigantografía, volumen del ingreso con la puerta de tableros, terraza con techo de calamina, ala con toldo y mesas,
los dos pisos de abajo en ladrillo, árboles y arbustos. La escalera lleva mayólica, terrazo, cantoneras de aluminio,
borde de cemento y pasamanos. Las medidas de la fachada son estimadas de las fotos.

El paisaje es el campus colocado alrededor del pabellón (`generar_campus.py -- --entorno`, `entorno.glb`) y un cielo
nublado (`Cielo.h`, `shaders/cielo.*`). La tecla `7` es la vista desde el patio.

## Bajada y zonas seguras
Al llegar al inicio de la escalera el agente pasa a "bajando" y recorre en 3D los puntos `bajada` de
`pabellon_datos.txt` (escalera, puerta y patio) hasta un lugar dentro de una zona segura (`zonas_seguras` en
`medidas.json`); los lugares se reparten en espiral. Allí queda con la animación de susto mientras dure la amenaza.
En las métricas, "evacuado" es haber llegado a la zona segura.

**Colisiones.** En el piso: grilla contra muros y muebles, y empuje entre personas. En la bajada: fila (no se atraviesa
al de adelante), separación sólida entre cuerpos y límite al ancho de la escalera. La cámara libre no tiene colisión.

La tecla `6` muestra la caja de escalera en corte. `--foto-bajada s` guarda esa vista a los s segundos del escenario.

## Exterior (Ciudad Universitaria)
`F8` cambia entre el pabellón y el campus (`--campus` para empezar afuera). Lo dibuja `Campus.h` como una escena
aparte, con la luz del sol; no entra en la navegación, las sombras ni el ray tracing.
```
blender --background --factory-startup --python herramientas/generar_campus.py
```
**Cómo se sacó el plano.** `referencias/campus/plano.py` tiene los contornos trazados sobre una vista aérea en
perspectiva (`vista_1.jpg`). El script busca la focal y la inclinación de la cámara con las que cuatro rectángulos
del suelo (canchas, piscina, coliseo) salen con esquinas de 90° (1250 px, 31°); con esa cámara cada punto se lleva
al plano del suelo, o al plano del techo en los edificios, y se extruye. La escala (620 m de ancho) es estimada.

Simplificaciones: la zona central estaba tapada por un cartel en la vista, así que su disposición es aproximada; las
ventanas son rectángulos regulares; no hay interiores; las casas de alrededor son cajas al azar.

## Puertas y paredes
Las puertas se modelan como en foto_04 (`hojas` y `marco_puerta` en `generar_pabellon.py`): bastidor, tablas
verticales con la junta hundida, mirillas con moldura, bocallave, jalador y bisagras de bronce, jambas y sobreluz de
madera. `herramientas/texturas_muros_puertas.py` genera las texturas: la veta y el color de la madera salen de la
foto; la pintura de pared y zócalo y el guardapolvo de granito son ruido filtrado. El motor las asigna por nombre de
material (`Escena.h`).

## Mejoras de animación
- **Ciclo de paso:** de "Start Walking" se busca el tramo cuya pose y movimiento final coinciden con el inicial; la
  pequeña diferencia que queda se reparte en todo el ciclo.
- **Caminar y correr:** se mezclan según la velocidad (de 1.6 a 3.8 m/s) con la fase del paso alineada, y la
  cadencia sale de la zancada mezclada, así los pies no patinan ni la carrera se ve en cámara lenta.
- **Postura:** solo se corrige la inclinación promedio de columna, cuello y cabeza; el movimiento queda completo.
- **Giro:** se quita la rotación vertical de la cadera, porque el rumbo ya lo pone la simulación.
- Con la variable de entorno `ANIM_VOLCADO` se guardan las articulaciones de cada cuadro en `anim_<nombre>.txt`.

**Unión de las manos** (`herramientas/unir_manos.py`, se corre una sola vez sobre los FBX): suaviza la forma en el
corte y funde con un degradado el color del brazo escaneado y el de la mano modelada (`<nombre>_manos.jpg`).

## Avatares de los integrantes
**Versión en uso:** el escaneo original de cada integrante con su textura, solo limpio y con esqueleto. La retopología,
las manos modeladas, la cara desde fotos y los lentes que se describen más abajo se probaron y se descartaron; quedan
en el historial.

| Integrante | Altura | Triángulos | Observaciones del escaneo |
|---|---|---|---|
| Alonso (brigadista) | 1.68 m | 24 300 | brazos en T; el escaneo perdió las manos (los antebrazos terminan antes de la muñeca) |
| Fernando | 1.71 m | 24 300 | brazos a 30° bajo la horizontal, manos en punta; rodillas juntas |
| Sanguinetti | 1.72 m | 24 400 | lentes; camisa larga de mangas anchas; vino girado 135° |
| Charlie | 1.68 m | 24 400 | brazos en A; el piso del escaneo vino inclinado; tela suelta entre las piernas |

**Captura.** Cada integrante se escaneó con KIRI Engine (fotogrametría con el celular, de pie y quieto). El escaneo
crudo está en `recursos/escaneos/<nombre>/` (OBJ, MTL y textura JPG).

**Limpieza** (`herramientas/limpiar_escaneo.py`, datos en `referencias/avatares.json`):
1. Piso y restos: en la franja de abajo se borran las caras casi horizontales (el piso; en Charlie venía inclinado,
   franja del 12 %) y se deja solo la pieza conectada más grande.
2. Orientación y escala: giro en Z para que mire al frente (Sanguinetti −135°, Charlie 90°), cadera en el origen, pies
   en z = 0 y escala a la altura real de cada uno.
3. Huecos (coronilla, plantas de los pies) tapados; cada vértice de la tapa toma la UV del borde, así sale del color
   del pelo o del zapato.
4. Se reduce a 55 mil triángulos y la textura queda en 2048 × 2048 con el color corregido: niveles estirados igual
   en los tres canales (no cambia el tono), sombras levantadas (gamma 0.92), saturación +12 % y enfoque.

**Modelo nuevo** (`herramientas/modelar_avatar.py`, `herramientas/mano.py`, `herramientas/cuerpo.py`). El escaneo sirve
de base, pero se rehace la malla:
1. Manos: la escaneada se borra desde un poco antes de la muñeca (se recorre la malla desde la punta de los dedos solo
   por vértices pasado el corte, así no se toca el muslo que está al lado). En su lugar va una mano modelada: palma
   (envolvente convexa entre la muñeca y la línea de nudillos) y una cápsula por falange con medidas de una mano adulta
   (dedos con flexión relajada de 12°, 20° y 12°), unidas con un remallado por vóxeles de 1.2 mm y suavizadas.
   Alonso no tiene manos en el escaneo: se le agrega el tramo de antebrazo que falta hasta la muñeca (a 0.332 H del
   hombro). Color de piel: el del antebrazo junto al corte (si es piel) promediado con el de las mejillas.
2. Telas entre las piernas: debajo de la entrepierna, una cara de un volumen sólido tiene, hacia adentro, el otro lado
   del volumen (un rayo que choca por detrás); las telas sueltas no, y se borran. Las piernas que se tocaban se separan
   con una franja de 12 mm en el medio.
3. Retopología: la superficie se cierra (cada hueco aparte; uno que va de una pierna a la otra no se tapa, sería una
   cortina), se reduce por colapso de aristas a una malla pareja de cuadriláteros (triángulos unidos de a dos) y se
   suaviza un poco para quitar bultos chicos. La cabeza (del cuello para arriba) casi no se reduce ni se suaviza:
   conserva unas 7 mil caras del escaneo para nariz, labios y ojos.
4. Boca: la malla se corta en la línea de los labios, entre las comisuras (plano z = boca, con tolerancia de 1 µm: con
   0.4 mm un vértice casi sobre el plano quedaba sin cortar y al abrir la boca se estiraba una cuña de piel), para que
   la mandíbula baje el labio de abajo sin estirar la piel. Detrás de los labios se agregan el interior de la boca (oscuro) y los dientes
   de arriba y de abajo. La boca se busca en el perfil y en el color de la textura, centrada en la punta de la nariz
   (el escaneo no siempre queda en x = 0). En Alonso y Fernando la sombra bajo el labio inferior engañaba a la
   detección: la altura de la línea de los labios se midió a mano sobre el render (`boca` en `referencias/avatares.json`).
5. UV nuevas: se calculan sobre una copia muy suavizada (con los bultos del escaneo el corte automático hacía miles de
   islas chicas que perdían el color) y se copian a la malla real, que tiene la misma topología.
   El cuerpo y la cabeza tienen texturas separadas de 2048 × 2048 (`<nombre>_textura.jpg` y `<nombre>_cara.jpg`):
   con una sola textura la cara quedaba borrosa.
6. Textura: se hornea en Cycles el color del escaneo sobre las UV nuevas (rayos desde la malla nueva hacia la del
   escaneo, con la fuente como emisión para leer el color sin luces). Donde el rayo no encuentra escaneo (las tapas)
   se rellena con el promedio de los píxeles vecinos.

Dos intentos que no sirvieron:
- **Remallado por vóxeles del cuerpo:** envuelve la superficie del escaneo en una capa doble (por dentro y por fuera, a
  milímetros), y al proyectarla aparecían rayas.
- **QuadriFlow:** rechazó la malla.

Vistas de control: `docs/img/avatares_modelo.jpg`.

**Cara desde fotos (Alonso y Sanguinetti).** El escaneo dejó la cara borrosa y con reflejos en los lentes. Con fotos
de cada integrante (con su consentimiento; quedan en `referencias/fotos_cara/`, fuera del repositorio) se rehizo la
textura de la cara con tres fotos: una de frente y una de tres cuartos de cada lado, para que mejillas y orejas también
salgan de fotos reales y no quede una "máscara" pegada al escaneo.
1. `herramientas/cara_desde_foto.py` (Blender) hornea, para cada píxel de la textura de la cabeza, su posición y su
   normal en el modelo, y saca la posición 3D de los puntos marcados a mano (`referencias/cara_<N>.json`): comisuras,
   centro de la boca, fosas nasales, pupilas y cejas con un rayo desde adelante; arriba, lóbulo y trago de cada oreja
   con un rayo desde el costado. Los puntos del modelo se marcaron sobre renders ortográficos con una grilla en metros.
2. `herramientas/proyectar_foto.py` (Python con OpenCV):
   - las selfies de Alonso vienen espejadas (cámara delantera; el texto del parche de la pared se lee al revés) y se
     voltean; las de Sanguinetti son de la cámara trasera;
   - con `solvePnP` se calcula dónde estaba el celular en cada foto. Como las tres son del mismo celular se usa una
     sola focal, la de menor error sumado (Alonso: 1192 px, error medio 10-20 px en fotos de 972x1296; Sanguinetti:
     1855 px, 8-16 px);
   - cada píxel de la cara se proyecta en cada foto; su peso es cuánto mira esa parte a la cámara (normal contra
     dirección de vista), si no la tapa otra (prueba de profundidad) y si cae en la piel de la cara en la foto
     (envolvente convexa de los píxeles de piel en YCrCb alrededor de los puntos, achicada en el borde);
   - el color de cada foto de costado se iguala al de la de frente (media y desviación por canal) donde las dos ven lo
     mismo, y se mezclan con el peso al cubo: cada zona la pone la foto que mejor la ve;
   - solo cuenta la cara y las orejas: del mentón para arriba hasta un poco arriba de las cejas, sin la nuca. El
     resultado se acerca un poco al color del escaneo para que no se note el borde con el pelo y el cuello.

   La textura del escaneo queda en `<N>_cara_escaneo.jpg` y es la base cada vez que se vuelve a proyectar.

**Lentes.** Pintados sobre la piel, los lentes se veían dobles de costado: el marco real está 1 a 2 cm delante de
la cara y la foto lo deja pegado a la mejilla. Ahora se modelan y se borran de la textura:
1. En la foto de frente se marca el contorno de afuera de cada aro (5 puntos) y las bisagras
   (`"lentes"` en `referencias/cara_<N>.json`). `proyectar_foto.py` lleva esos puntos por el rayo de la cámara a
   un plano delante de los ojos, con la inclinación de unos lentes puestos y un poco curvado hacia las sienes. La
   parte de atrás del marco queda 12 mm delante de los ojos, sin meterse en la nariz ni en las mejillas.
   Resultado en `<N>_lentes.json`.
2. En cada foto se proyectan los aros, el puente y las patillas, y dentro de esa franja se descartan los
   píxeles oscuros (el marco) y los brillos verdes o azules del vidrio. En las fotos de costado también se
   descarta lo que se ve a través del vidrio, porque el lente corre el ojo; los ojos salen de la foto de frente.
3. El reflejo del vidrio en la foto de frente se quita con un modelo simple: foto = t · piel + (1 − t) · reflejo.
   El contraste y el color de la piel vista por el vidrio, comparados con la mejilla de afuera, dan t; las
   medianas dan el reflejo, y se despeja la piel.
4. Lo que ninguna foto ve sin marco se rellena con la piel buena de alrededor: un promedio pesado en la
   textura, de cerca primero y cada vez más lejos donde no alcanza. Donde las fotos ven poco, su color se va
   fundiendo con ese relleno.
5. `herramientas/lentes.py` (lo llama `rig_escaneo.py`) modela los aros con las esquinas redondeadas, el puente
   y las patillas, que van de la bisagra a la oreja y bajan detrás de ella. Son unos 950 triángulos de material
   negro (`Lentes`, sin textura), enteros al hueso de la cabeza.

Orden para rehacer un avatar: `limpiar_escaneo.py` → `modelar_avatar.py` → (si hay fotos) `cara_desde_foto.py` y
`proyectar_foto.py` → `rig_escaneo.py`.

**Rig propio** (`herramientas/rig_escaneo.py`, Blender 5.3, salida `recursos/avatares/<nombre>/<nombre>.fbx`):
1. Malla del modelo nuevo: unos 23 600 triángulos (cuerpo y dos manos de 1800).
2. Esqueleto de Mixamo (65 huesos, sin las telas del personaje original) escalado a la altura. Cada hueso que se mueve
   gira con la rotación mínima entre su dirección vieja y la nueva, así conserva el giro propio de Mixamo y sirven las
   animaciones de Mixamo.
3. Articulaciones medidas en el escaneo:
   - **Tronco:** cadera, columna, cuello y cabeza se trasladan y estiran, pero conservan el eje de cada hueso del
     original (el eje de Mixamo no apunta exactamente al hueso siguiente: en el cuello hay 18° de diferencia). Las
     animaciones dan rotaciones absolutas; con el eje cambiado, al animar se enderezaba el cuello y la cabeza quedaba
     inclinada hacia atrás.
   - **Hombro:** ancho del pecho hasta el primer hueco con el brazo; altura y profundidad desde la línea del brazo.
   - **Brazo** (lo mide `modelar_avatar.py` y lo guarda en `<nombre>_medidas.json`): la punta de los dedos es el
     vértice más lejano del hombro dentro de un cono hacia afuera. Codo y muñeca son el centro del brazo (promedio de
     un anillo de vértices) a 0.423 y 0.755 del largo, por las proporciones humanas (hombro-codo 0.186 H, codo-muñeca
     0.146 H, mano 0.108 H). Si el brazo es más corto de lo normal (escaneo sin mano), van a su distancia normal del
     hombro.
   - **Dedos:** los 15 huesos de los dedos de Mixamo van a las articulaciones de la mano modelada.
   - **Piernas:** centro de la rebanada de cada pierna a la altura del muslo, la rodilla y el tobillo.
   - **Pie:** el punto más adelantado del pie.
4. Pesos propios. Para cada vértice:
   - se calcula la distancia a cada hueso como segmento;
   - se descartan los huesos que no "lo ven": un rayo desde el hueso que choca antes con otra superficie (brazo pegado
     al torso, mano junto al muslo);
   - no se cruzan los lados izquierdo y derecho;
   - peso = 1/(d + 0.01)^4;
   - si los rayos dejan solo un hueso mucho más lejano que el más cercano (tela suelta de una manga ancha), mandan los
     dos más cercanos;
   - se suaviza 6 veces con los vecinos de la malla y quedan los 4 mayores, normalizados;
   - las manos modeladas van solo al antebrazo, la mano y las falanges de su lado, por distancia: los dedos se mueven
     con las animaciones de Mixamo;
   - la cara (del mentón para arriba y delante de la articulación de la mandíbula) es solo de la cabeza y de los huesos
     de la boca: si compartía peso con el cuello, al girar la cabeza la parte de abajo de la cara se torcía.
5. Piernas: cada pierna es una pieza aparte (las separó el modelo nuevo); los pesos de una no pasan a la otra.
6. Boca:
   - el mentón es donde el perfil de la cara avanza de golpe (rayos desde adelante);
   - la boca va entre el mentón y la punta de la nariz; si el color de la textura muestra una línea oscura entre los
     labios cerca de esa altura, se usa esa línea;
   - huesos nuevos `Mandibula` (gira delante de la oreja) y `ComisuraIzq`/`ComisuraDer`, hijos de `Head`;
   - entre las comisuras el borde de abajo del corte es de la mandíbula y el de arriba de la cabeza; cerca de los labios
     la mandíbula tira cada vez menos hacia las comisuras (1 − 0.95·(d/w)^1.6), así la boca abre en forma de lente,
     cerrada en las puntas; hacia los costados y el cuello los pesos pasan con curvas suaves;
   - el interior de la boca y los dientes de abajo siguen a la mandíbula; los de arriba, a la cabeza.

`docs/img/avatares_rig.jpg` muestra, para cada uno, las articulaciones sobre la malla, una pose de caminata y la boca
cerrada y abierta.

**En el motor** (`Avatar.h`, `ModeloAnimado.h`, `Habla.h`):
- Animaciones: de cada hueso se toma solo la rotación de la animación de Mixamo; el largo es el del avatar. La cadera
  pasa al espacio del avatar y su altura se escala por la razón entre caderas (unos 0.96 m del avatar contra 1.17 m del
  original), así los pies siguen en el piso y el ritmo de los pasos sale del avance ya escalado.
- Los 25 agentes se reparten entre los 4 avatares (agente i → avatar i mod 4). El agente 0 es el brigadista y usa el
  avatar de Alonso.
- Visemas (`Habla.h`): reposo, A, E, I, O, U, M/B/P, F/V y consonante. Cada uno da la abertura de la mandíbula (de 0 a
  11°) y el desplazamiento de las comisuras. Un texto se pasa letra por letra a visemas (vocales 90 ms, consonantes
  60 ms, pausas en la puntuación) y la boca pasa de una forma a otra en unos 50 ms. Con voz real, la secuencia se estira
  a la duración del audio. `F7` hace hablar al agente seleccionado.

Simplificaciones de los avatares:
- Las manos son modeladas (no salen del escaneo) y de un solo color de piel; la cara y la ropa sí son del escaneo, con
  la luz que había al escanear.
- La ropa se deforma con el cuerpo, sin simulación de tela.
- El interior de la boca es simple (una cavidad oscura y dos filas de dientes, sin lengua).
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

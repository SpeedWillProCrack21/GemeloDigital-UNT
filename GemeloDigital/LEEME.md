# Gemelo Digital - Computación Gráfica 2026

## Compilar
Abrir `GemeloDigital.dev` en Red Panda C++ (compilador MinGW 64 bits) y ejecutar.
La primera compilación demora más por `ufbx.c`.
El .exe debe correr desde la carpeta del proyecto (lee `shaders/` y `recursos/`).

## Dependencias
| Librería | Uso | Por qué |
|---|---|---|
| GLFW 3.4 | ventana, teclado, ratón | crear el contexto OpenGL 3.3 Core |
| GLAD (gl 3.3 core) | carga de funciones OpenGL | en Windows las funciones >1.1 se cargan en tiempo de ejecución |
| GLM 1.0.1 | vectores, matrices, cuaterniones | mismas convenciones que GLSL |
| cgltf | leer archivos glTF | el edificio está en glTF; un solo .h, sin instalar nada |
| ufbx | leer archivos FBX | personaje y animaciones de Mixamo (esqueleto, pesos, curvas) |
| stb_image | decodificar PNG/JPG | texturas |

El render, las sombras, el skinning, las partículas, la navegación y la simulación son código propio.

## Recursos y licencias
| Recurso | Autor / origen | Licencia |
|---|---|---|
| Edificio "3d School" | rahulbangar (Sketchfab) | CC-BY-4.0 (ver `recursos/edificio/LICENCIA.txt`) |
| Texturas floor_tiles_06, beige_wall_001, concrete_floor_03 | Poly Haven | CC0 |
| Personaje y animaciones | Mixamo (Adobe) | uso libre en proyectos, no redistribuir sueltos |

**Provisional:** el edificio y el personaje son de internet y solo sirven para probar.
El enunciado pide un entorno reconstruido con medidas propias y avatares de los integrantes.
El colegio (`recursos/edificio/`, 77 MB) no se sube al repositorio; se reemplaza por el pabellón.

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
Medidas estimadas de las fotos (`referencias/pabellon/`): pasillo de 3 m de ancho y 64 m de largo; ambientes de 8 m de fondo;
aulas de 12 m y laboratorios de 12 a 16 m; puerta de doble hoja 1.5 × 2.4 m con sobreluz de 1 m; ventanas exteriores
de 2.4 × 2.6 m con alféizar a 1.2 m; ventanas altas al pasillo de 3.5 a 4.5 m; zócalo de 1.2 m; vigas de 0.5 m
cada 4 m; tarima de 0.2 m; escalera con contrahuella de 0.17 m y huella de 0.28 m. Las medidas de la zona de
secretaría salen de la escala del croquis (el pasillo de 3 m como referencia).

Simplificaciones del pabellón:
- Es el tercer piso: solo se modela este piso y el primer tramo de la escalera que baja.
- Hay una sola entrada (mampara de vidrio hacia el descanso de la escalera). Un agente cuenta como evacuado al
  llegar al inicio de la escalera.
- Las rutas alternativas están dentro del piso: cada aula Info tiene dos puertas y la secretaría tiene dos salidas
  (al pasillo y al pasillo de profesores).
- Las puertas se modelan abiertas para no cerrar las rutas.

## Controles
Tecla `H` dentro del programa.

## Simplificaciones del modelo (académicas)
- Navegación en grilla de 0.3 m con 8 vecinos, generada desde la geometría; A* con heurística octil y suavizado de ruta por línea de vista.
- Velocidad de caminata 1.1 a 1.5 m/s; en emergencia se multiplica por 1.9 (1.2 si lleva a un herido). Aceleración máxima 3 m/s².
- Congestión: la velocidad baja linealmente con la densidad (personas por m²), mínimo 20 %.
- Incendio: círculo que crece a velocidad constante; cerca del fuego la velocidad baja al 60 % y la visibilidad cae con niebla exponencial bajo el techo.
- Sismo: escombros en puntos de paso elegidos al azar (semilla), corte de luz y velocidad al 40 % mientras dura.
- Colisión entre agentes como círculos de 0.25 m.
- Un agente pasa a "atrapado" si lleva 15 s sin ruta a ninguna salida.
- Iluminación: una luz cenital con mapa de sombras representa las luminarias del techo (el techo no proyecta sombra), más luces puntuales por ambiente.
- Las salidas están marcadas en tres ambientes; el modelo descargado no trae puertas al exterior.

## Métricas
`F6` genera `metricas_<escenario>_<hora>_agentes.csv`, `_eventos.csv` y `_resumen.txt`.

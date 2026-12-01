# Gemelo Digital del Pabellón

**Estado del proyecto:** Completado (con una limitación puntual en la sincronización labial de los personajes; ver sección correspondiente).

## Cómo abrirlo
1. Clonar el repositorio.
2. Abrir `GemeloDigital/GemeloDigital.dev` en Red Panda C++ (MinGW 64 bits), compilar y ejecutar.
3. La primera compilación demora por `ufbx.c`. La tecla `H` muestra los controles.

La documentación técnica (librerías, pipeline gráfico, ray tracing, avatares y métricas) está en `GemeloDigital/LEEME.md` y el enunciado en `docs/`.

## Lo implementado (Proyecto completado)
- **Entorno real reconstruido:** Tercer piso completo (aulas, laboratorios, secretaría, oficinas y cabinas), escalera del 3º al 1º piso con sus descansos, mayólicas y terrazo, puertas de madera modeladas, salida de la facultad y vereda.
- **Exterior y campus:** Fachada real texturizada con fotografías propias, cielo y paisaje del campus (tecla `7`), y exterior de la Ciudad Universitaria (tecla `F8`) con la Facultad de Ciencias Físicas y Matemáticas.
- **Avatares digitalizados:** Los 4 avatares (escaneo original de los integrantes) con jerarquía ósea, skinning y animaciones completas (reposo, desplazamiento, giro y reacción); unión de las manos difuminada.
- **Simulación de emergencias y navegación:** Los tres escenarios parametrizables (incendio con pérdida de visibilidad, sismo con rutas bloqueadas y evacuación con congestión), cálculo y recálculo de rutas con A* y Dijkstra desde el tercer piso hasta las zonas seguras del patio exterior (tecla `6`), colisiones y registro de métricas.
- **Renderizado e iluminación:** Pipeline gráfico completo con inspector de vértices y ray casting inverso, iluminación dinámica (apagón y luces de emergencia), sombras, ray tracing propio y partículas.
- **Interacción multimodal y pruebas:** Órdenes locales por texto, reconocimiento de voz (STT), validación y ejecución en motor, síntesis de voz en español (TTS), pruebas con tres hablantes bajo distintas condiciones de ruido, tabla de errores y métricas del informe.

## Órdenes escritas (fase de IA, parte local)
`ENTER` abre la caja de órdenes; `ENTER` envía. Funciona sin Internet (`Ordenes.h`): 10 intenciones obligatorias (moverse, detenerse, seguir, inspeccionar, localizar, evacuar, bloquear ruta, luces, estado y comparar rutas), más simular y repetir. Cada orden se valida (rechaza las ambiguas, bloquear la única salida y lo que no entiende), la ejecuta el motor y el avatar responde con voz y gestos usando datos reales calculados. Todo queda en `registro_voz.csv`. Responde el agente seleccionado con clic o, si no hay ninguno, el brigadista.

Para probar por consola: `--orden "Dame el estado"` (se puede repetir).

### Voz con Google Gemini
1. Crear una clave en https://aistudio.google.com/apikey.
2. Copiar `GemeloDigital/config.ejemplo.txt` como `GemeloDigital/config.txt` y pegar la clave. Ese archivo no se sube al repositorio.
3. Compilar. **F9** escuchar (habla y calla un segundo), **F10** cancelar, **F11** alternar modo con o sin sincronización labial.

| Paso | Quién | Archivo |
|---|---|---|
| Grabar y detectar inicio y fin | API waveIn de Windows, en C++ | `Microfono.h` |
| Voz a texto e interpretación | API de Google Gemini | `Gemini.h` |
| Validar, ejecutar y armar la respuesta | motor propio | `Ordenes.h` |
| Voz hablada y tiempos de cada visema | voz en español de Windows | `voz/voz.ps1` |
| Mover los labios con el audio | motor propio *(incompleto)* | `Voz.h`, `Habla.h` |

**Hablar con un integrante.** Di su nombre al comienzo (Alonso, Fernando, Sanguinetti o Charlie): «Charlie, ¿dónde estás?», «Fernando, ve al pasillo». Responde con voz y gestos, y la cámara se pone frente a su cara (la tecla `1` vuelve a la cámara libre). Sin nombre, sigue respondiendo el último. Las preguntas libres las contesta Gemini usando los datos reales de la escena.

El audio se envía a Google solo al pulsar `F9` y la grabación se borra después; `registro_stt.csv` guarda la transcripción y los tiempos. Se solicitó consentimiento a los participantes de prueba y los registros pueden eliminarse en cualquier momento. Sin Internet o sin clave, siguen operativas las órdenes escritas (`ENTER`) y los controles locales.

## Limitación pendiente (Sincronización labial)
- **Animación facial y sincronización labial con los personajes (`Voz.h`, `Habla.h`):** Es el único apartado del proyecto que no se llegó a completar de manera correcta. Aunque el sistema extrae las marcas temporales de fonemas/visemas desde el subsistema TTS (`voz/voz.ps1`) y permite alternar la comparación con y sin sincronización mediante `F11`, la deformación de la malla facial (mandíbula y labios) y la articulación de los visemas en los 4 avatares no logran acompañar ni sincronizarse adecuadamente con el audio sintetizado.

## Notas técnicas y mantenimiento
- El shader admite un límite de 32 luces simultáneas. Para añadir más luminarias exteriores habría que agrupar luces o ampliar el límite en el shader y en `Escena.h`.
- El pabellón se edita en `referencias/medidas.json` y `herramientas/generar_pabellon.py`, y se regenera con Blender 5.3 (el comando está en `GemeloDigital/LEEME.md`). No hace falta Blender para compilar ni ejecutar.
- No modificar la geometría base de los avatares; los scripts de caras, lentes y estilo retro en `herramientas/` corresponden a pruebas descartadas durante el desarrollo.

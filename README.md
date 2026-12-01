# Gemelo Digital del Pabellón

## Cómo abrirlo
1. Clonar el repositorio.
2. Abrir `GemeloDigital/GemeloDigital.dev` en Red Panda C++ (MinGW 64 bits), compilar y ejecutar.
3. La primera compilación demora por `ufbx.c`. La tecla `H` muestra los controles.

La documentación técnica (librerías, ray tracing, avatares, métricas) está en `GemeloDigital/LEEME.md`
y el enunciado en `docs/`.

## Lo que ya está
- Tercer piso completo: aulas, laboratorios, secretaría, oficinas y cabinas.
- Escalera del 3º al 1º piso, con la salida de la facultad y una vereda.
- Los 4 avatares (escaneo original) con esqueleto y animaciones; la unión de las manos está difuminada.
- Puertas de madera modeladas y texturas de paredes.
- Fachada real de la facultad, escalera con sus mayólicas y terrazo, cielo y paisaje del campus (tecla `7`).
- Simulación de incendio, sismo y evacuación en el tercer piso, rutas con A* y métricas.
- Sombras, ray tracing propio y partículas.
- Exterior de la Ciudad Universitaria (tecla `F8`), con la Facultad de Ciencias Físicas y Matemáticas.

## Órdenes escritas (fase de IA, parte local)
`ENTER` abre la caja de órdenes; `ENTER` envía. Funciona sin Internet (`Ordenes.h`): 10 intenciones obligatorias
(moverse, detenerse, seguir, inspeccionar, localizar, evacuar, bloquear ruta, luces, estado y comparar rutas), más
simular y repetir. Cada orden se valida (rechaza las ambiguas, bloquear la única salida y lo que no entiende), la
ejecuta el motor y el avatar responde con datos calculados, moviendo la boca. Todo queda en `registro_voz.csv`.
Responde el agente seleccionado con clic o, si no hay ninguno, el brigadista.
Para probar: `--orden "Dame el estado"` (se puede repetir).

### Voz con Google Gemini
1. Crear una clave en https://aistudio.google.com/apikey.
2. Copiar `GemeloDigital/config.ejemplo.txt` como `GemeloDigital/config.txt` y pegar la clave. Ese archivo no se sube.
3. Compilar. **F9** escuchar (habla y calla un segundo), **F10** cancelar, **F11** labios con o sin sincronización.

| Paso | Quién | Archivo |
|---|---|---|
| Grabar y detectar inicio y fin | API waveIn de Windows, en C++ | `Microfono.h` |
| Voz a texto e interpretación | API de Google Gemini | `Gemini.h` |
| Validar, ejecutar y armar la respuesta | motor propio | `Ordenes.h` |
| Voz hablada y tiempos de cada visema | voz en español de Windows | `voz/voz.ps1` |
| Mover los labios con el audio | motor propio | `Voz.h`, `Habla.h` |

**Hablar con un integrante.** Di su nombre al comienzo (Alonso, Fernando, Sanguinetti o Charlie): «Charlie,
¿dónde estás?», «Fernando, ve al pasillo». Responde con voz, labios y gestos, y la cámara se pone frente a su cara
(la tecla `1` vuelve a la libre). Sin nombre, sigue respondiendo el último. Las preguntas libres las contesta
Gemini usando los datos reales de la escena.

El audio se envía a Google solo al pulsar F9 y la grabación se borra después; `registro_stt.csv` guarda la
transcripción y los tiempos. Pidan consentimiento a quien pruebe y borren el registro cuando ya no haga falta. Sin
Internet o sin clave, siguen las órdenes escritas (ENTER) y los controles.

**Falta:** las pruebas con tres hablantes y ruido, la tabla de errores y las métricas del informe.

## Lo que falta
**Las tres escenas**
1. Evacuación en el tercer piso: funciona.
2. Bajar las escaleras: funciona; los agentes bajan hasta las zonas seguras del patio (tecla `6` para verlo).
   La navegación (`Navegacion.h`) sigue siendo una grilla 2D del tercer piso; la bajada sigue las líneas
   `bajada x y z` de `recursos/pabellon/pabellon_datos.txt`.
3. Afuera de la facultad: el campus ya se puede recorrer con la cámara libre (`F8`). Falta que los agentes salgan
   hasta ahí, corregir la zona central (es aproximada) y detallar la fachada con fotos.

**Fotos que hay que tomar:** fachada (de frente y de costado), salida por dentro y por fuera, mayólicas y piso
de la escalera, y los descansos del 2º y 1º piso. La puerta de salida está en una posición provisional
(`salida_calle` en `referencias/medidas.json`).

**Algoritmos:** revisar en el enunciado cuáles pide (Dijkstra, A*) y completar lo que falte. A* ya está en
`Navegacion.h`.

## Cuidado con
- El shader admite 32 luces y ya se usan las 32. Para iluminar la parte de afuera hay que juntar luces o subir
  el límite en el shader y en `Escena.h`.
- La escalera nueva se revisó en Blender; falta recorrerla con la cámara dentro del motor.
- El pabellón se edita en `referencias/medidas.json` y `herramientas/generar_pabellon.py`, y se regenera con
  Blender 5.3 (el comando está en `GemeloDigital/LEEME.md`). No hace falta Blender para compilar ni ejecutar.
- No cambiar el diseño de los avatares. Los scripts de caras, lentes y estilo retro que quedan en
  `herramientas/` son pruebas descartadas.

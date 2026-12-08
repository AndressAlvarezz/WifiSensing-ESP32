# Procedimiento del proyecto

Diario de lo que se va haciendo y por qué. Sirve como material para la presentación.
Cada entrada lleva la fecha, lo que se hizo, las decisiones con su motivo, y qué falta por validar.

---

## 08-12-2026 (martes): planificación y código antes de tener las placas

### Situación de partida
- La presentación es el lunes 14-12. Las 2 placas ESP32-S3 llegan el viernes 11-12, así que solo hay unos 3 días con hardware.
- De repuesto hay un ESP32 y un ESP32-D (también ESP32 clásico). No se cuenta del todo con ellas.
- **Estrategia:** dejar todo el software escrito y probado antes del viernes, para dedicar los días con placas solo a capturar datos, entrenar y ensayar la demo.

### Comprobación del hardware: ¿todas estas placas dan CSI?
- El **ESP32-S3** sí: lo soportan los ejemplos oficiales de Espressif (esp-csi).
- El **ESP32 y el ESP32-D** (chip clásico) también, así que sirven de repuesto con el mismo código, compilado con `idf.py set-target esp32`.
- El ESP8266 no tiene CSI (aquí no lo usamos).
- **Decisión:** usar el par de repuesto como **placas de reserva para la demo** y no como un segundo enlace. Un segundo enlace añadiría complejidad, y la prioridad es que la demo no falle.

### Calendario
| Día | Fase | Objetivo |
|---|---|---|
| Mar 8 – Jue 10 | Preparación | Escribir el firmware y los scripts y probarlos con datos sintéticos. Instalar ESP-IDF. |
| Vie 11 | F1 + F2 | Flashear las placas, comprobar unos 100 paquetes/s y la cascada en el visor |
| Sáb 12 | F3 | Capturar el dataset en casa: unas 4 sesiones de 30 s por clase |
| Dom 13 | F4 | Entrenar y evaluar los 3 modelos, sacar las figuras y grabar el vídeo de respaldo |
| Lun 14 | F5 | Capturar en el aula, reentrenar o hacer el ajuste fino, y la demo |

Si falta tiempo, se recorta primero el Grad-CAM y después el ajuste fino casa → aula.

### Estructura del proyecto
```
firmware/tx, firmware/rx   ESP-IDF en C
python/                    capture, viewer, preprocess, models/, evaluate
data/raw, data/processed   los datos (no se suben a git)
results/                   las figuras y los modelos para las diapositivas
config.yaml                el canal, los baudios, las clases y la ventana
```

### Decisiones del firmware (y su porqué)
- **Canal fijo 11.** El emisor y el receptor tienen que estar en el mismo canal, o no hay CSI.
- **MAC fija en el emisor: `1a:00:00:00:00:01`.** El receptor filtra por esa MAC. Así cualquier placa puede hacer de emisor sin recompilar el receptor, lo que permite cambiar de placa rápido el día de la demo.
- **ESP-NOW broadcast a unos 100 paquetes/s,** uno cada 10 ms. Es la "frecuencia de muestreo" del sensor.
- **Envío a 6 Mbps (OFDM).** Por defecto, ESP-NOW va a 1 Mbps (802.11b), una modulación que no usa OFDM y no daría las 64 subportadoras. Es un detalle técnico interesante para la presentación.
- **CSI solo del LLTF:** 64 subportadoras, es decir, 128 bytes por paquete (pares imaginario/real).
- **Amplitud = √(I² + Q²)** por subportadora. La fase no se usa porque en placas baratas tiene mucho ruido de reloj.
- **Un callback rápido y una cola.** El callback de CSI solo copia los datos a una cola. Una tarea aparte calcula las amplitudes y las imprime, porque imprimir dentro del callback bloquearía el WiFi y se perderían paquetes.
- **Salida serie a 921600 baudios.** Cada paquete es una línea CSV: `timestamp_us,rssi,a0,...,a63`.
- **Modo promiscuo activado en el receptor,** para asegurar que llega la CSI. Como el receptor filtra por MAC, no entra ruido de otras redes.

### Decisiones del software de IA
- **Tres niveles de modelo, sobre la misma partición de datos:**
  - un baseline (umbral de varianza, sin IA);
  - un Random Forest con características (varianza, energía, FFT);
  - una CNN pequeña sobre la cascada.
- **El entrenamiento y el test se separan por sesión.** Las ventanas solapadas de una misma sesión son casi iguales: mezclarlas inflaría la precisión de forma falsa.
- **Ventanas de 2 s con un 50 % de solape.**
- **El preprocesado es el mismo al entrenar y en directo,** porque las dos cosas usan la misma función. Así se evita que el modelo vea en la demo datos distintos de los del entrenamiento.
- **El visor tiene un modo respaldo:** el baseline de varianza va siempre activo por si falla la CNN.
- **Los datos sintéticos solo sirven para comprobar que el código funciona.** Se borran después y ninguna métrica de la presentación sale de ellos.

### Documentos creados
- `firmware/README.md`: cómo compilar y flashear las placas.

### Pendiente de validar con las placas (viernes)
- [ ] Que el emisor y el receptor compilen con ESP-IDF v5.4/5.5 (tanto con `esp32s3` como con `esp32`).
- [ ] Que lleguen unos 100 paquetes/s estables al visor.
- [ ] Que el tamaño de la CSI sea de 128 bytes en el S3.
- [ ] Que la cascada esté quieta con la sala vacía y cambie al pasar la mano.
- [ ] Hacer una foto del montaje: posición, distancia y altura de las placas.

### Scripts de Python escritos y probados (con datos sintéticos)
- **Scripts:** `comun.py`, `capture.py`, `viewer.py`, `preprocess.py`, `make_synthetic.py` y `evaluate.py`, y los modelos `baseline.py`, `classic.py` y `cnn.py`.
- **Entorno:**
  - Python 3.13 y TensorFlow 2.22 (Keras 3).
  - Las versiones están fijadas en `requirements.txt`.
  - El entorno virtual está fuera de OneDrive, en una carpeta propia (p. ej. `C:/Users/<usuario>/venvs/wifi-sensing`), para que OneDrive no sincronice miles de archivos.
- **Prueba de punta a punta con sesiones SINTÉTICAS:** todo el pipeline corre sin errores (generar datos → preprocesar → 3 modelos → evaluar → visor). Las cifras de esa prueba no valen como resultado y se han borrado.
- **Prueba de `capture.py`** con un puerto simulado que mezclaba basura y logs: descarta las líneas malas e informa de los paquetes/s y de los huecos.
- **Detalles útiles para la presentación:**
  - Las subportadoras nulas se eliminan solas, porque su desviación es casi cero. Con los datos sintéticos quedaban 52 de 64.
  - El visor puede reproducir una sesión grabada (`--archivo`). Sirve para ensayar y como respaldo si fallan las placas.
  - Si se cae el puerto serie, el visor reintenta la conexión cada segundo.
  - Los archivos sintéticos llevan `_sintetico` en el nombre, para no confundirlos con los reales.
- **Pendiente:**
  - Ajustar los umbrales del preprocesado con CSI real.
  - Probar el visor con la placa real.
  - El ajuste fino casa → aula no está implementado. De ese experimento solo está la parte de "entrenar en un lugar y probar en otro".

### Compilación del firmware y primera prueba del emisor en hardware real
- **ESP-IDF v5.5.6** instalado en el PC con el instalador EIM de Espressif.
- **El emisor y el receptor compilan sin errores** para `esp32s3` y para `esp32`. Solo sale un aviso de que `esp_wifi_config_espnow_rate` está obsoleta. No afecta, porque 6 Mbps es una velocidad "no HE" y la función sigue funcionando.
- **La compilación se hace fuera de OneDrive** (`-B C:\Espressif\build\...`), para que no se sincronicen miles de archivos.
- **Prueba con un ESP32 clásico de repuesto** (ESP32-D0WDQ6, revisión 1.0, por COM4 con un chip CP210x), flasheado como **emisor**:
  - Arranca bien en el canal 11 con la MAC `1a:00:00:00:00:01`.
  - Envía **exactamente 100 paquetes/s** durante toda la prueba (5 s, 500 paquetes).
  - ✅ El emisor queda validado en hardware real. El receptor se probará cuando haya una segunda placa (el viernes).
- **Problema encontrado:** "Acceso denegado" al flashear. Había un monitor serie (miniterm) abierto en COM4, y al cerrarlo se resolvió.

### Primer enlace de CSI completo en hardware real (con las placas de repuesto)
- **Montaje:** el emisor es el ESP32 clásico (COM4, chip CP210x) y el receptor es el **ESP32-D** (ESP32-D0WD-V3, revisión 3.1, COM3, chip CH340). Están a 1–2 m y los dos conectados al PC.
- **Problema 1, el baud:** en la primera prueba los datos llegaban, pero ilegibles.
  - Causa: con `CONFIG_ESP_CONSOLE_UART_DEFAULT`, ESP-IDF **fija la consola a 115200** e ignora el `BAUDRATE=921600`.
  - Solución: `CONFIG_ESP_CONSOLE_UART_CUSTOM=y` con UART0, que usa los mismos pines (GPIO 1/3 en el ESP32 y 43/44 en el S3).
  - Lección: a 115200 solo caben unos **35 paquetes/s**, porque cada línea ocupa unos 330 bytes. A 921600 caben los 100 de sobra. Es un ejemplo real de "buffer serie saturado".
- **Resultado del receptor a 921600:**
  - **99,7 paquetes/s**, con 995 líneas válidas en 10 s, todas de 66 campos (timestamp, RSSI y 64 amplitudes).
  - Las únicas líneas de basura salen al arrancar, a 115200, y el código las descarta.
- **Prueba de `capture.py` con las placas:**
  - 100,0 paquetes/s de media y **0 huecos de más de 50 ms** (el máximo fue de 16 ms).
  - Se descartan unas 70 líneas al principio, porque al abrir el puerto la placa se reinicia y saca su arranque.
- **La CSI que se ve:**
  - RSSI de unos -41 a -56 dBm.
  - Las subportadoras centrales salen a 0: son la portadora DC y las de guarda, y el preprocesado las elimina.
  - Las 2 primeras columnas son casi constantes (49.6 y 2.0), así que no llevan información y también se eliminan por desviación casi nula.
- ✅ **F1 validada con las placas de repuesto.** El viernes solo hay que repetirlo con los S3 (el firmware ya compila para `esp32s3`).

### Visor en directo (F2)
- `viewer.py --port COM3`, todavía sin modelo: la cascada **reacciona correctamente**. Está quieta con la zona vacía y cambia al mover la mano o al caminar entre las placas.
- Problema encontrado: al lanzar `python ...` se usaba el Python global en lugar del entorno virtual, porque PowerShell bloquea `activate`. Solución: llamar directamente a el `python.exe` del entorno virtual con su ruta completa, o permitir los scripts con `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
- Para cerrar la F2 falta el baseline, que necesita datos reales. Se entrenará con el primer dataset.
- **Decisión:** empezar a capturar el dataset ya con el par ESP32/ESP32-D, sin esperar a los S3. **El modelo depende de las placas concretas y de su posición**, así que la demo debe hacerse con el mismo par y el mismo montaje con los que se entrena.

### Dataset (F3): primera ronda y una sesión descartada
- **Primera ronda:** 4 sesiones de 30 s, unos 99,6 paquetes/s y huecos de 24 ms como máximo.
- **Control de calidad:** se midió la variación media de las amplitudes en tramos de 5 s.
  - La primera sesión `vacio` daba **~3,0**, casi como `caminando` (~4,0) y más que `quieto` (~1,7): había movimiento cerca del enlace.
  - Repetida saliendo de la habitación, da **~1,5**. La primera se descarta (está guardada en `data/descartadas/`).
  - **Lección para la presentación:** revisar los datos antes de entrenar. Una etiqueta "vacío" con movimiento enseñaría al modelo algo falso.
- **Vacío ≈ quieto** en variación (1,5 frente a 1,7): una persona quieta apenas altera la señal. Será la pareja más difícil, y es ahí donde se verá si la IA aporta algo frente al umbral.

### Primer entrenamiento (14 sesiones en casa): resultados malos y diagnóstico
- **Dataset:** 14 sesiones (vacío 4, quieto 3, caminando 4, saludando 3) que dan 406 ventanas de 2 s. Quedan 51 subportadoras útiles de 64.
- **Partición:** un 25 % de las sesiones a test, que es 1 sesión por clase (116 ventanas).
- **Resultado:** baseline **37,9 %**, Random Forest **20,7 %**, CNN **12,1 %**. Es nivel de azar o peor (el azar es un 25 %).
- **¿Es un fallo de código?** No. La normalización es global y la validación de la CNN también se separa por sesión.
- **Diagnóstico con validación cruzada dejando una sesión fuera** (LOSO, leave-one-session-out), usando un RF con características de movimiento (desviación, diferencias y energía por bandas de la FFT):
  - Precisión global: 43,6 %.
  - **Hay movimiento o no:** se separa casi perfecto. La desviación de vacío/quieto va de 0,21 a 0,29, y la de caminando/saludando de 0,36 a 0,63.
  - **Vacío frente a quieto:** se separa a medias.
  - **Caminando frente a saludando:** el modelo las **intercambia**. Varía más la señal entre sesiones de la misma clase que entre una clase y otra. Por ejemplo, la sesión `saludando` de las 12:57 parece "caminar" y la `caminando` de las 12:57 parece "saludar".
- **Por qué el test daba por debajo del azar:** con 1 sesión por clase en el test, el resultado depende de qué sesión toque. Justo tocaron las sesiones "intercambiadas". Con tan pocas sesiones, una sola partición no es fiable, y hay que evaluar con LOSO.
- **El nivel estático de la señal cambia entre sesiones** (es la deriva). Aun así, usarlo como característica no ayuda: 38,7 % frente al 43,6 % sin él.
- **Lecciones:**
  1. Capturar **rotando las clases**: aquí se capturaron agrupadas en el tiempo.
  2. Definir un protocolo de movimiento claro y distinto para cada clase.
  3. Con pocos datos, evaluar con validación cruzada por sesión.

### Cambio a 3 clases y nuevo montaje
- **Decisión:** pasar de 4 clases a 3: **vacío / quieto / movimiento**. Así la demo es más sencilla de explicar y de reentrenar en el aula.
  - Las sesiones antiguas **no se borran**. En `config.yaml`, la tabla `agrupar_clases` hace que `caminando` y `saludando` cuenten como `movimiento` al entrenar.
  - Para volver a 4 clases basta con tocar `config.yaml`.
- **Reentrenado con los datos antiguos y 3 clases** (misma partición, 1 sesión por clase a test):
  - **Baseline 66,4 %**, Random Forest 50,0 %, CNN 25,0 %.
  - La CNN **sobreajusta**: un 97 % en entrenamiento frente a un 35 % en validación. Con tan pocas sesiones, la red memoriza cada sesión.
  - Lección: con pocos datos, el modelo simple (umbral de varianza) generaliza mejor que el complejo.
- **Archivado, sin borrar nada:**
  - las sesiones antiguas en `data/casa_intento1/`;
  - los resultados de 4 clases en `results/4clases_intento1/`, y los de 3 clases en `results/3clases_intento1/`.
- **Nuevo montaje, más controlado y fácil de repetir en clase:**
  - Las placas, fijas a **1 m**.
  - **vacío:** nada entre las placas.
  - **quieto:** la mano quieta entre las dos.
  - **movimiento:** pasar la mano varias veces.
  - La persona se queda en el mismo sitio en las 3 clases: solo cambia la mano.
  - 6 rondas de 30 s, rotando las clases.

### Segundo dataset (montaje con la mano, a 1 m): 18 sesiones y evaluación dejando una sesión fuera
- **Dataset:** 18 sesiones (6 por clase, rotando las clases) que dan 522 ventanas, 174 por clase. Tasa de 98–100 paquetes/s, salvo una sesión de `vacio` (12:27) a 89.
- **Señal de alerta:** el RSSI varía de -55 a -71 dBm entre sesiones, sin relación con la clase. Probablemente cambian la postura del cuerpo o la colocación de una sesión a otra.
- **Evaluación dejando una sesión fuera** (LOSO, 18 pliegues):
  - **Baseline (umbral de varianza): 56,1 %.**
  - **RF con características de movimiento: 57,5 %.**
  - RF añadiendo el nivel estático: 55,2 %. El nivel estático no ayuda, por la deriva.
  - El azar está en un 33 %.
- **Qué se separa:**
  - **El movimiento sí:** 131 de 174 ventanas bien con el RF. Falla en las sesiones con poca varianza (`movimiento` de las 12:32, con 0,044, igual que un vacío), donde seguramente la mano se pasó más despacio o lejos de la línea.
  - **Vacío frente a mano quieta: ≈ azar.** Una mano quieta casi no cambia la amplitud, y la deriva entre sesiones es mayor que ese cambio.
- **Conclusión física, útil para la presentación:**
  - Con **un solo enlace** y **solo la amplitud** de la CSI de un ESP32, detectar un objeto **quieto y pequeño** no es fiable.
  - El **movimiento** sí se detecta, porque produce variaciones rápidas muy por encima del ruido.
  - Además, el modelo complejo no mejora al umbral simple: el problema es de información en la señal, no del modelo.

### Paso a 2 clases (sin_movimiento / movimiento) y corrección de la "huella de sesión"
- **Decisión:** pasar a 2 clases, sin_movimiento (vacío y quieto) frente a movimiento. Es lo que la señal permite separar de forma fiable. Las sesiones `vacio`/`quieto` se agrupan desde `config.yaml` y no se borra nada.
  - Datos: 348 ventanas sin_movimiento y 174 de movimiento.
- **Primer entrenamiento con 2 clases** (partición fija):
  - Baseline **91,7 %**, RF **60,7 %**, CNN **60,0 %**.
  - La CNN predecía siempre la clase mayoritaria.
- **Diagnóstico:** el RF y la CNN veían el **nivel absoluto** de la señal. El RF lo tenía en la característica "energía" (la media de X²) y la CNN recibía la ventana sin centrar. Ese nivel cambia entre sesiones (por la deriva y el RSSI de -55 a -71), así que los modelos aprendían "qué sesión es" (su huella) en vez de "si hay movimiento".
- **Corrección:** que los modelos solo vean cambios dentro de la ventana.
  - En el RF, "energía" se sustituye por la **velocidad de cambio** (media de |x[t+1] − x[t]|).
  - La CNN recibe cada ventana **centrada**: a cada subportadora se le resta su media en la ventana (`comun.entrada_cnn`). La usan por igual el entrenamiento, la evaluación, el Grad-CAM y el visor.
- **Resultados tras la corrección** (partición fija por sesión, 145 ventanas de test):

| Modelo | Acierto | Inferencia/ventana |
|---|---|---|
| Baseline (umbral de varianza) | 91,7 % | 0,03 ms |
| Random Forest | 90,3 % | 27,6 ms |
| CNN | 92,4 % | 4,1 ms |

- **Validación cruzada dejando una sesión fuera** (18 pliegues, más fiable con pocas sesiones):
  - baseline **81,4 %**;
  - RF con las nuevas características **87,7 %**.
- **Lección clave para la presentación:** el mayor salto (del 60 % al 90 %) no vino de un modelo más complejo, sino de **entender los datos**. Había que quitarle al modelo la información que le permitía hacer trampa: reconocer la sesión.

### Ventana de 1 s, para que la demo sea más instantánea
- **Cambio:** ventana de 2 s → **1 s** (con un 50 % de solape), y el visor recalcula la predicción cada **0,25 s** en vez de cada 0,5 s. Los resultados de 2 s quedan guardados en `results/2clases_ventana2s/`.
- **Dataset:** ahora salen 1062 ventanas de 100 muestras × 52 subportadoras (antes eran 522 de 200).
- **Comparativa:**

| Modelo | 2 s (partición fija) | 1 s (partición fija) | 2 s (LOSO) | 1 s (LOSO) |
|---|---|---|---|---|
| Baseline | 91,7 % | 87,5 % | 81,4 % | 80,5 % |
| Random Forest | 90,3 % | 87,5 % | 87,7 % | 86,8 % |
| CNN | 92,4 % | 88,5 % | — | — |

- **Conclusión:** se pierden unos 3–4 puntos a cambio de reaccionar el doble de rápido (≈1 s frente a ≈2 s). Es el compromiso clásico entre **latencia y precisión**: menos muestras por ventana dan menos información, pero la respuesta es más rápida. Para la demo en directo compensa.

### Figuras del proceso para la presentación
- **Script nuevo:** `python/figuras_presentacion.py`, que genera 13 PNG en `results/presentacion/` a partir de los datos reales (el dataset final, el intento 1 y la sesión descartada).
- **Figuras:**
  - la evolución de los 6 intentos;
  - los baudios frente a los paquetes/s;
  - la estabilidad del enlace;
  - las 64 subportadoras;
  - la señal en bruto por clase;
  - el control de calidad;
  - la deriva entre sesiones;
  - la huella de sesión;
  - el umbral del baseline;
  - el límite de la mano quieta;
  - la curva de aprendizaje;
  - la importancia de las características;
  - la latencia frente a la precisión.
- **Curva de aprendizaje real** (acierto en una sesión nueva, con 3 repeticiones por punto):

| Sesiones por tipo | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Baseline | 74,2 % | 80,2 % | 79,9 % | 78,5 % | 80,9 % |
| Random Forest | 72,2 % | 80,1 % | 80,9 % | 84,7 % | 87,1 % |

  → Con pocos datos gana o empata el umbral; **con más datos la IA lo supera**. Es la prueba directa de que el rendimiento de la IA depende de los datos.

### La demo, adaptada a 2 clases, y el guion definitivo
- **Visor (`viewer.py`):**
  - Muestra la pregunta "¿Hay movimiento entre las placas?" y la clase en grande: **SIN MOVIMIENTO** en azul o **MOVIMIENTO** en verde agua.
  - Debajo aparece el "Respaldo sin IA (umbral)".
  - **Suavizado nuevo** (`--suavizado 3`): un voto entre las 3 últimas predicciones (~0,75 s) para que no parpadee en directo.
  - Probado reproduciendo una sesión real de movimiento: predice MOVIMIENTO, el respaldo coincide y llegan unos 100 paquetes/s. (La interfaz se rediseñó después; ver la sección siguiente.)

### Interfaz de la demo, rediseñada
- **Cabecera:** "WiFi Sensing · Detección de movimiento sin cámara".
- **Tarjeta grande de color** con el resultado en blanco: **SIN MOVIMIENTO** (azul) o **MOVIMIENTO** (verde agua). Debajo, una **barra de confianza** del mismo color.
- **Indicadores:**
  - un punto con el "respaldo sin IA (umbral)";
  - un punto verde o rojo del **estado del enlace**: OK con 80 paquetes/s o más.
- **Cascada:**
  - eje en segundos;
  - las subportadoras sin señal en blanco;
  - **escala de color con un mínimo fijo (8)**, para que la sala vacía se vea tranquila y el movimiento destaque. Antes, la escala se ajustaba sola y el ruido de la sala vacía parecía movimiento.
- **Capturas reales** (reproduciendo sesiones): `results/presentacion/14a_demo_sin_movimiento.png` (SIN MOVIMIENTO, confianza 90 %) y `14b_demo_movimiento.png` (MOVIMIENTO, confianza 100 %).

### Repositorio público
- https://github.com/AndressAlvarezz/WifiSensing, con el código, los datos reales, los modelos entrenados y las figuras.

### Experimento: tamaño de ventana (0,5 / 1 / 2 / 3 s)
- **Cómo se hizo:**
  - Pipeline completo (preprocesado, 3 modelos y evaluación) con cada ventana, usando configs temporales. Los resultados están en `results/experimento_ventanas/v05…v30`.
  - Además, `python/experimento_ventanas.py` mide el acierto dejando una sesión fuera y el tiempo de inferencia de una ventana.
- **Partición fija por sesión:**

| Ventana | Nº ventanas | Baseline | Random Forest | CNN |
|---|---|---|---|---|
| 0,5 s | 2142 | 84,4 % | 86,1 % | 85,9 % |
| 1 s | 1062 | 87,5 % | 87,5 % | 88,5 % |
| 2 s | 522 | 91,7 % | 90,3 % | 92,4 % |
| 3 s | 342 | 92,6 % | 93,7 % | 90,5 % |

- **Dejando una sesión fuera** (más fiable):

| Ventana | Baseline | Random Forest | RF, tiempo por ventana | Reacción de la demo |
|---|---|---|---|---|
| 0,5 s | 78,6 % | 86,9 % | ~21 ms | ~1,25 s |
| 1 s | 80,5 % | 86,8 % | ~19 ms | ~1,75 s |
| 2 s | 81,4 % | 87,7 % | ~22 ms | ~2,75 s |
| 3 s | 81,9 % | 88,3 % | ~21 ms | ~3,75 s |

  La reacción se calcula como la ventana más el suavizado del visor (0,75 s).
- **Conclusiones:**
  1. Con la evaluación fiable, el acierto **apenas cambia** con la ventana: el RF va del 86,8 % al 88,3 %. La partición fija exagera las diferencias, porque con ventanas largas hay pocas ventanas de test.
  2. El **RF supera al umbral en 6–8 puntos con cualquier ventana**, y la diferencia es mayor con ventanas cortas. Con poca información por ventana, la IA aprovecha mejor los datos.
  3. **Tiempos:**
     - El RF tarda unos 20 ms por ventana, sin importar su tamaño: domina el coste fijo de los 200 árboles.
     - La CNN tarda entre 4 y 14 ms, y el umbral menos de 0,1 ms.
     - Todos van sobrados para predecir cada 0,25 s.
  4. **La ventana de 1 s es un buen compromiso para la demo:** casi el mismo acierto que la de 3 s y reacciona el doble de rápido. La de 0,5 s sería aún más rápida, pero el umbral de respaldo baja al 78,6 %.
- **Figura:** `results/presentacion/15_experimento_ventanas.png`.

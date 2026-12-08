# WiFi Sensing con IA: detectar movimiento sin cámara

> English version: [README.md](README.md)

Con dos ESP32 y la **CSI** (Channel State Information) del WiFi, el sistema detecta en tiempo real si hay **movimiento** entre las dos placas. No usa cámara.

- **Emisor (ESP32):** envía 100 paquetes/s por ESP-NOW en el canal 11.
- **Receptor (ESP32):** extrae la amplitud de las 64 subportadoras de cada paquete y la envía por USB a 921600 baudios.
- **Portátil (Python):** preprocesa la señal, la clasifica en **SIN MOVIMIENTO / MOVIMIENTO** y la muestra en un visor en directo.

Se comparan tres modelos sobre ventanas de 1 s:

| Modelo | Acierto (partición por sesión) | Acierto (dejando una sesión fuera) |
|---|---|---|
| Umbral de varianza (sin IA) | 87,5 % | 80,5 % |
| Random Forest | 87,5 % | 86,8 % |
| CNN (Keras, 7010 parámetros) | 88,5 % | — |

Todas las cifras salen de datos reales: 18 sesiones de 30 s, con las placas a 1 m. `procedimiento.md` cuenta el proceso completo con todos los intentos, problemas y decisiones. Por ejemplo, por qué se empezó con 4 clases y se terminó con 2.

---

## Probarlo sin placas (5 minutos)

El repositorio incluye las **sesiones reales grabadas** (`data/raw/`) y los **modelos ya entrenados** (`results/`).

1. **Instalar** (Python 3.13 en Windows; también vale Linux o macOS):
   ```
   python -m venv .venv
   .venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. **Ver la demo reproduciendo una sesión grabada** como si llegara de las placas:
   ```
   python python/viewer.py --archivo data/raw/movimiento_casa_20261208-1334.csv --modelo results/cnn.keras
   python python/viewer.py --archivo data/raw/vacio_casa_20261208-1333.csv --modelo results/cnn.keras
   ```
   La primera debería mostrar **MOVIMIENTO** y la segunda **SIN MOVIMIENTO**. Para usar el Random Forest, añade `--modelo results/rf.joblib`.
3. **Reentrenar y evaluar todo desde los datos:**
   ```
   python python/preprocess.py
   python python/models/baseline.py
   python python/models/classic.py
   python python/models/cnn.py
   python python/evaluate.py
   python python/figuras_presentacion.py
   ```
   Las matrices de confusión, la tabla comparativa y el Grad-CAM se guardan en `results/`. Las figuras del proceso, en `results/presentacion/`.

Todos los scripts aceptan `--help`. Los parámetros (puerto, clases, ventana, etc.) están en `config.yaml`.

## Con las placas

1. **Firmware** (ESP-IDF v5.5). Ver `firmware/README.md`:
   ```
   idf.py -C firmware/tx set-target esp32      (o esp32s3)
   idf.py -C firmware/tx -p COMx flash
   idf.py -C firmware/rx set-target esp32
   idf.py -C firmware/rx -p COMy flash
   ```
2. **Visor en directo** (puerto del receptor):
   ```
   python python/viewer.py --port COMy --modelo results/cnn.keras
   ```
3. **Capturar sesiones nuevas** (30 s cada una, rotando las clases):
   ```
   python python/capture.py --port COMy --lugar casa --segundos 30 --clase vacio
   python python/capture.py --port COMy --lugar casa --segundos 30 --clase quieto
   python python/capture.py --port COMy --lugar casa --segundos 30 --clase movimiento
   ```
   `vacio` y `quieto` se agrupan como `sin_movimiento` al entrenar (ver `agrupar_clases` en `config.yaml`).

## Estructura

```
firmware/tx, firmware/rx   ESP-IDF en C (emisor y receptor de CSI)
python/comun.py            funciones comunes: preprocesado, ventanas, características, partición por sesión
python/capture.py          serie → data/raw/<clase>_<lugar>_<fecha>.csv
python/viewer.py           visor en directo (o reproduciendo un CSV) con predicción
python/preprocess.py       limpieza, remuestreo a 100 Hz, ventanas de 1 s → data/processed/
python/models/             baseline.py (umbral), classic.py (Random Forest), cnn.py (Keras)
python/evaluate.py         matrices de confusión, comparativa, PCA, Grad-CAM
python/figuras_presentacion.py   figuras del proceso de ingeniería
python/experimento_ventanas.py   experimento de tamaño de ventana (0,5 / 1 / 2 / 3 s)
data/raw/                  dataset final (18 sesiones reales)
data/casa_intento1/        primer dataset (4 clases), conservado como histórico
results/                   modelos entrenados y figuras; las subcarpetas *_intento1 y *_ventana2s guardan los intentos anteriores
procedimiento.md           diario del proyecto: decisiones, problemas y resultados
```

## Notas
- El entrenamiento y el test se separan **por sesión**, nunca mezclando ventanas de una misma sesión. Si se mezclaran, el acierto saldría inflado.
- El RF y la CNN solo ven **cambios dentro de la ventana**, no el nivel absoluto de la señal, que varía entre sesiones. Ver "huella de sesión" en `procedimiento.md`.
- `python/make_synthetic.py` genera datos **sintéticos** solo para comprobar que el código funciona. Todo lo que sale de ellos lleva `sintetico` en el nombre y no son resultados reales.

## Licencia

[MIT](LICENSE): libre para usar, modificar y compartir, manteniendo el aviso de copyright.

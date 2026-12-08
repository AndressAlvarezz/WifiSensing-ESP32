# WiFi Sensing with AI: detecting motion without a camera

> Versión en español: [README_es.md](README_es.md)

Two ESP32 boards and the WiFi **Channel State Information (CSI)** detect in real time whether **something is moving between the boards**. No camera is involved.

- **Transmitter (ESP32):** sends 100 packets/s over ESP-NOW on channel 11, at 6 Mbps (OFDM).
- **Receiver (ESP32):** extracts the amplitude of the 64 subcarriers of every packet and streams it over USB at 921600 baud.
- **Laptop (Python):** preprocesses the signal, classifies it as **NO MOTION / MOTION**, and shows it in a live viewer.

![Live demo: no motion vs motion](results/presentacion/14b_demo_movimiento.png)

## Results (real data, 18 sessions of 30 s, boards 1 m apart)

Three models of increasing complexity, evaluated on 1-second windows:

| Model | Accuracy (session-wise split) | Accuracy (leave-one-session-out) | Inference / window |
|---|---|---|---|
| Variance threshold (no AI) | 87.5 % | 80.5 % | < 0.1 ms |
| Random Forest | 87.5 % | 86.8 % | ~20 ms |
| CNN (Keras, 7,010 parameters) | 88.5 % | — | ~4–14 ms |

**Window size experiment** (leave-one-session-out). See `results/experimento_ventanas.md`:

| Window | Threshold | Random Forest | Demo reaction time |
|---|---|---|---|
| 0.5 s | 78.6 % | 86.9 % | ~1.25 s |
| 1 s | 80.5 % | 86.8 % | ~1.75 s |
| 2 s | 81.4 % | 87.7 % | ~2.75 s |
| 3 s | 81.9 % | 88.3 % | ~3.75 s |

The demo uses 1 s windows. The table shows why: accuracy barely depends on the window size, but the reaction time does.

## The engineering journey

This repo documents the whole process, including the failures. The full diary is in [`ENGINEERING_LOG.md`](ENGINEERING_LOG.md), with the Spanish original in `procedimiento.md`.

![Evolution of the project](results/presentacion/01_evolucion_intentos.png)

1. **The serial port was the bottleneck.** At 115200 baud only ~35 packets/s fit. Raising it to 921600 baud gave **99.7 packets/s**.
2. **From 4 classes to 3.** The first model targeted empty / still / walking / waving and scored *below chance*. Walking and waving were indistinguishable with a single link, so they were merged into "motion".
3. **From 3 classes to 2.** A **still hand is invisible**: amplitude barely changes, and the session-to-session drift is larger than its effect. "Still" was merged with "empty" into "no motion".
4. **The threshold beat the AI (92 % vs 60 %).** The Random Forest and the CNN were learning a **session fingerprint**: the absolute signal level changes between sessions, so they recognised the session instead of the motion.
5. **The fix.** The models now only see **changes within the window**. The Random Forest and the CNN jumped from **60 % to ~90 %** with the same model architectures.
6. **Latency vs accuracy.** Shorter windows give a faster demo at almost the same accuracy.

**Takeaways:**
- **Data matters more than the model.**
- **AI does not always beat a simple rule.** It depends on the data, the number of channels and the sampling density. The [learning curve](results/presentacion/11_curva_aprendizaje.png) shows the Random Forest overtaking the threshold only once there are enough training sessions.

## Try it without the boards (5 minutes)

The repo includes the **real recorded sessions** (`data/raw/`) and the **trained models** (`results/`).

1. **Install** (Python 3.13; Windows, Linux or macOS):
   ```
   python -m venv .venv
   .venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. **Replay a recorded session in the live viewer**, as if it came from the boards:
   ```
   python python/viewer.py --archivo data/raw/movimiento_casa_20261208-1334.csv --modelo results/cnn.keras
   python python/viewer.py --archivo data/raw/vacio_casa_20261208-1333.csv --modelo results/cnn.keras
   ```
   The first one should show **MOVIMIENTO** (motion) and the second one **SIN MOVIMIENTO** (no motion). Use `--modelo results/rf.joblib` for the Random Forest.
3. **Retrain and evaluate everything from the raw data:**
   ```
   python python/preprocess.py
   python python/models/baseline.py
   python python/models/classic.py
   python python/models/cnn.py
   python python/evaluate.py
   python python/figuras_presentacion.py
   python python/experimento_ventanas.py
   ```

Every script supports `--help`. All parameters (serial port, classes, window size…) are in `config.yaml`.

## With the boards

1. **Firmware** (ESP-IDF v5.5). See [`firmware/README.md`](firmware/README.md):
   ```
   idf.py -C firmware/tx set-target esp32      (or esp32s3)
   idf.py -C firmware/tx -p COMx flash
   idf.py -C firmware/rx set-target esp32
   idf.py -C firmware/rx -p COMy flash
   ```
2. **Live viewer** (receiver's port):
   ```
   python python/viewer.py --port COMy --modelo results/cnn.keras
   ```
3. **Record new sessions** (30 s each, rotating the classes):
   ```
   python python/capture.py --port COMy --lugar casa --segundos 30 --clase vacio
   python python/capture.py --port COMy --lugar casa --segundos 30 --clase quieto
   python python/capture.py --port COMy --lugar casa --segundos 30 --clase movimiento
   ```
   `vacio` (empty) and `quieto` (still) are grouped as `sin_movimiento` (no motion) at training time. See `agrupar_clases` in `config.yaml`.

## Repository layout

```
firmware/tx, firmware/rx   ESP-IDF (C): CSI transmitter and receiver
python/comun.py            shared code: preprocessing, windows, features, session-wise split
python/capture.py          serial → data/raw/<class>_<place>_<date>.csv
python/viewer.py           live viewer (or CSV replay) with prediction and a no-AI fallback
python/preprocess.py       cleaning, resampling to 100 Hz, 1 s windows → data/processed/
python/models/             baseline.py (threshold), classic.py (Random Forest), cnn.py (Keras)
python/evaluate.py         confusion matrices, comparison table, PCA, Grad-CAM
python/figuras_presentacion.py   figures of the engineering process
python/experimento_ventanas.py   window-size experiment (0.5 / 1 / 2 / 3 s)
data/raw/                  final dataset (18 real sessions)
data/casa_intento1/        first dataset (4 classes), kept for reference
results/                   trained models and figures; *_intento1 / *_ventana2s / experimento_ventanas = earlier attempts
ENGINEERING_LOG.md         project diary: decisions, problems and results (Spanish original: procedimiento.md)
```

## Notes
- **Language:** this project was built for a Spanish university course. Code comments, CLI flags (`--clase`, `--lugar`, `--segundos`…), class names and figure labels are in Spanish. Common terms: *movimiento* = motion, *sin movimiento* = no motion, *vacío* = empty, *quieto* = still, *ventana* = window, *umbral* = threshold.
- **Evaluation:** train and test are always split **by session**, never mixing windows of the same session. Overlapping windows from one session would leak information and inflate accuracy.
- **Synthetic data:** `python/make_synthetic.py` generates **synthetic** data only to check that the code runs. Everything derived from it carries `sintetico` in its name and is not a real result.
- **Hardware:** tested with an ESP32 (transmitter) and an ESP32-D0WD-V3 (receiver). The firmware also builds for the ESP32-S3.

## License

[MIT](LICENSE): free to use, modify and share, keeping the copyright notice.

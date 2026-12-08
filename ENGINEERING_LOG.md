> Spanish original: [procedimiento.md](procedimiento.md)

# Project engineering log

A diary of what is done and why. It serves as material for the presentation.
Each entry has the date, what was done, the decisions with their reasons, and what is still to be validated.

Note on names: `vacio` (empty), `quieto` (still hand/person), `caminando` (walking), `saludando` (waving), `sin_movimiento` (no motion), `movimiento` (motion), `casa` (home), `aula` (classroom).

---

## 08-12-2026 (Tuesday): planning and code before having the boards

### Starting situation
- The presentation is on Monday 14-12. The 2 ESP32-S3 boards arrive on Friday 11-12, so there are only about 3 days with hardware.
- As spares there is one ESP32 and one ESP32-D (also a classic ESP32). They are not fully counted on.
- **Strategy:** have all the software written and tested before Friday, so the days with boards are spent only on capturing data, training and rehearsing the demo.

### Hardware check: do all these boards provide CSI?
- The **ESP32-S3** does: it is supported by Espressif's official examples (esp-csi).
- The **ESP32 and ESP32-D** (classic chip) do too, so they work as spares with the same code, compiled with `idf.py set-target esp32`.
- The ESP8266 has no CSI (not used here).
- **Decision:** use the spare pair as **backup boards for the demo** and not as a second link. A second link would add complexity, and the priority is that the demo does not fail.

### Schedule
| Day | Phase | Goal |
|---|---|---|
| Tue 8 – Thu 10 | Preparation | Write the firmware and scripts and test them with synthetic data. Install ESP-IDF. |
| Fri 11 | F1 + F2 | Flash the boards, check about 100 packets/s and the waterfall in the viewer |
| Sat 12 | F3 | Capture the dataset at home: about 4 sessions of 30 s per class |
| Sun 13 | F4 | Train and evaluate the 3 models, produce the figures and record the backup video |
| Mon 14 | F5 | Capture in the classroom, retrain or fine-tune, and the demo |

If time runs short, Grad-CAM is cut first and then the home → classroom fine-tuning.

### Project structure
```
firmware/tx, firmware/rx   ESP-IDF in C
python/                    capture, viewer, preprocess, models/, evaluate
data/raw, data/processed   the data (not uploaded to git)
results/                   figures and models for the slides
config.yaml                the channel, baud rate, classes and window
```

### Firmware decisions (and the reasons)
- **Fixed channel 11.** The transmitter and the receiver must be on the same channel, or there is no CSI.
- **Fixed MAC on the transmitter: `1a:00:00:00:00:01`.** The receiver filters by that MAC. This way any board can act as transmitter without recompiling the receiver, which allows swapping boards quickly on demo day.
- **ESP-NOW broadcast at about 100 packets/s,** one every 10 ms. This is the sensor's "sampling rate".
- **Sending at 6 Mbps (OFDM).** By default, ESP-NOW runs at 1 Mbps (802.11b), a modulation that does not use OFDM and would not give the 64 subcarriers. An interesting technical detail for the presentation.
- **CSI from the LLTF only:** 64 subcarriers, that is, 128 bytes per packet (imaginary/real pairs).
- **Amplitude = √(I² + Q²)** per subcarrier. Phase is not used because on cheap boards it has a lot of clock noise.
- **A fast callback and a queue.** The CSI callback only copies the data into a queue. A separate task computes the amplitudes and prints them, because printing inside the callback would block the WiFi and packets would be lost.
- **Serial output at 921600 baud.** Each packet is one CSV line: `timestamp_us,rssi,a0,...,a63`.
- **Promiscuous mode enabled on the receiver,** to make sure the CSI arrives. Since the receiver filters by MAC, no noise from other networks gets in.

### AI software decisions
- **Three model levels, on the same data split:**
  - a baseline (variance threshold, no AI);
  - a Random Forest with features (variance, energy, FFT);
  - a small CNN on the waterfall.
- **Training and test are separated by session.** Overlapping windows from the same session are almost identical: mixing them would falsely inflate the accuracy.
- **2 s windows with 50 % overlap.**
- **Preprocessing is the same in training and live,** because both use the same function. This prevents the model from seeing different data in the demo than in training.
- **The viewer has a backup mode:** the variance baseline is always active in case the CNN fails.
- **Synthetic data is only used to check that the code works.** It is deleted afterwards and no metric in the presentation comes from it.

### Documents created
- `firmware/README.md`: how to build and flash the boards.

### Pending validation with the boards (Friday)
- [ ] That the transmitter and receiver build with ESP-IDF v5.4/5.5 (both with `esp32s3` and with `esp32`).
- [ ] That about 100 stable packets/s reach the viewer.
- [ ] That the CSI size is 128 bytes on the S3.
- [ ] That the waterfall is still with the room empty and changes when a hand passes.
- [ ] Take a photo of the setup: position, distance and height of the boards.

### Python scripts written and tested (with synthetic data)
- **Scripts:** `comun.py`, `capture.py`, `viewer.py`, `preprocess.py`, `make_synthetic.py` and `evaluate.py`, and the models `baseline.py`, `classic.py` and `cnn.py`.
- **Environment:**
  - Python 3.13 and TensorFlow 2.22 (Keras 3).
  - Versions are pinned in `requirements.txt`.
  - The virtual environment is outside OneDrive, in its own folder (e.g. `C:/Users/<user>/venvs/wifi-sensing`), so that OneDrive does not sync thousands of files.
- **End-to-end test with SYNTHETIC sessions:** the whole pipeline runs without errors (generate data → preprocess → 3 models → evaluate → viewer). The figures from that test are not valid as results and have been deleted.
- **Test of `capture.py`** with a simulated port that mixed garbage and logs: it discards bad lines and reports packets/s and gaps.
- **Details useful for the presentation:**
  - Null subcarriers are removed automatically, because their standard deviation is almost zero. With the synthetic data, 52 of 64 remained.
  - The viewer can replay a recorded session (`--archivo`, i.e. file). It is useful for rehearsing and as a backup if the boards fail.
  - If the serial port drops, the viewer retries the connection every second.
  - Synthetic files carry `_sintetico` (synthetic) in the name, so they are not confused with real ones.
- **Pending:**
  - Tune the preprocessing thresholds with real CSI.
  - Test the viewer with the real board.
  - The home → classroom fine-tuning is not implemented. Of that experiment, only the "train in one place and test in another" part exists.

### Firmware build and first transmitter test on real hardware
- **ESP-IDF v5.5.6** installed on the PC with Espressif's EIM installer.
- **The transmitter and receiver build without errors** for `esp32s3` and for `esp32`. Only one warning appears, saying `esp_wifi_config_espnow_rate` is deprecated. It has no effect, because 6 Mbps is a "non-HE" rate and the function still works.
- **The build is done outside OneDrive** (`-B C:\Espressif\build\...`), so that thousands of files are not synced.
- **Test with a spare classic ESP32** (ESP32-D0WDQ6, revision 1.0, on COM4 with a CP210x chip), flashed as **transmitter**:
  - It boots correctly on channel 11 with MAC `1a:00:00:00:00:01`.
  - It sends **exactly 100 packets/s** throughout the test (5 s, 500 packets).
  - ✅ The transmitter is validated on real hardware. The receiver will be tested when there is a second board (Friday).
- **Problem found:** "Access denied" when flashing. A serial monitor (miniterm) was open on COM4, and closing it fixed the problem.

### First full CSI link on real hardware (with the spare boards)
- **Setup:** the transmitter is the classic ESP32 (COM4, CP210x chip) and the receiver is the **ESP32-D** (ESP32-D0WD-V3, revision 3.1, COM3, CH340 chip). They are 1–2 m apart and both connected to the PC.
- **Problem 1, the baud rate:** in the first test data arrived, but unreadable.
  - Cause: with `CONFIG_ESP_CONSOLE_UART_DEFAULT`, ESP-IDF **fixes the console at 115200** and ignores `BAUDRATE=921600`.
  - Solution: `CONFIG_ESP_CONSOLE_UART_CUSTOM=y` with UART0, which uses the same pins (GPIO 1/3 on the ESP32 and 43/44 on the S3).
  - Lesson: at 115200 only about **35 packets/s** fit, because each line takes about 330 bytes. At 921600 the 100 fit easily. A real example of a "saturated serial buffer".
- **Receiver result at 921600:**
  - **99.7 packets/s**, with 995 valid lines in 10 s, all with 66 fields (timestamp, RSSI and 64 amplitudes).
  - The only garbage lines appear at boot, at 115200, and the code discards them.
- **Test of `capture.py` with the boards:**
  - 100.0 packets/s on average and **0 gaps longer than 50 ms** (the maximum was 16 ms).
  - About 70 lines are discarded at the start, because when the port is opened the board resets and prints its boot output.
- **The CSI that is seen:**
  - RSSI of about -41 to -56 dBm.
  - The central subcarriers come out as 0: they are the DC carrier and the guard bands, and preprocessing removes them.
  - The first 2 columns are almost constant (49.6 and 2.0), so they carry no information and are also removed because of their near-zero standard deviation.
- ✅ **F1 validated with the spare boards.** On Friday it only has to be repeated with the S3s (the firmware already builds for `esp32s3`).

### Live viewer (F2)
- `viewer.py --port COM3`, still without a model: the waterfall **reacts correctly**. It is still with the area empty and changes when moving a hand or walking between the boards.
- Problem found: when launching `python ...` the global Python was used instead of the virtual environment, because PowerShell blocks `activate`. Solution: call the virtual environment's `python.exe` directly with its full path, or allow scripts with `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
- To close F2 the baseline is missing, which needs real data. It will be trained with the first dataset.
- **Decision:** start capturing the dataset right away with the ESP32/ESP32-D pair, without waiting for the S3s. **The model depends on the specific boards and their position**, so the demo must be done with the same pair and the same setup used for training.

### Dataset (F3): first round and a discarded session
- **First round:** 4 sessions of 30 s, about 99.6 packets/s and gaps of at most 24 ms.
- **Quality control:** the mean variation of the amplitudes was measured over 5 s segments.
  - The first `vacio` (empty) session gave **~3.0**, almost like `caminando` (~4.0) and more than `quieto` (~1.7): there was movement near the link.
  - Repeated while leaving the room, it gives **~1.5**. The first one is discarded (it is stored in `data/descartadas/`, i.e. discarded).
  - **Lesson for the presentation:** check the data before training. An "empty" label with movement would teach the model something false.
- **Empty ≈ still** in variation (1.5 versus 1.7): a still person barely alters the signal. This will be the hardest pair, and that is where we will see whether AI adds anything over the threshold.

### First training (14 sessions at home): bad results and diagnosis
- **Dataset:** 14 sessions (empty 4, still 3, walking 4, waving 3) giving 406 windows of 2 s. 51 useful subcarriers remain out of 64.
- **Split:** 25 % of the sessions go to test, which is 1 session per class (116 windows).
- **Result:** baseline **37.9 %**, Random Forest **20.7 %**, CNN **12.1 %**. That is chance level or worse (chance is 25 %).
- **Is it a code bug?** No. Normalization is global and the CNN's validation is also split by session.
- **Diagnosis with leave-one-session-out cross-validation (LOSO)**, using an RF with motion features (standard deviation, differences and FFT band energy):
  - Overall accuracy: 43.6 %.
  - **Motion or no motion:** separated almost perfectly. The standard deviation for empty/still ranges from 0.21 to 0.29, and for walking/waving from 0.36 to 0.63.
  - **Empty versus still:** separated only partially.
  - **Walking versus waving:** the model **swaps** them. The signal varies more between sessions of the same class than between one class and another. For example, the `saludando` (waving) session at 12:57 looks like "walking" and the `caminando` (walking) session at 12:57 looks like "waving".
- **Why the test scored below chance:** with 1 session per class in the test set, the result depends on which session happens to be chosen. The "swapped" sessions happened to be chosen. With so few sessions, a single split is not reliable, and evaluation must use LOSO.
- **The static level of the signal changes between sessions** (this is drift). Even so, using it as a feature does not help: 38.7 % versus 43.6 % without it.
- **Lessons:**
  1. Capture **rotating the classes**: here they were captured grouped in time.
  2. Define a clear and distinct movement protocol for each class.
  3. With little data, evaluate with cross-validation by session.

### Switch to 3 classes and new setup
- **Decision:** go from 4 classes to 3: **empty / still / motion** (`vacio` / `quieto` / `movimiento`). This makes the demo simpler to explain and to retrain in the classroom.
  - The old sessions are **not deleted**. In `config.yaml`, the `agrupar_clases` (group classes) table makes `caminando` and `saludando` count as `movimiento` when training.
  - To go back to 4 classes, just edit `config.yaml`.
- **Retrained with the old data and 3 classes** (same split, 1 session per class in test):
  - **Baseline 66.4 %**, Random Forest 50.0 %, CNN 25.0 %.
  - The CNN **overfits**: 97 % in training versus 35 % in validation. With so few sessions, the network memorizes each session.
  - Lesson: with little data, the simple model (variance threshold) generalizes better than the complex one.
- **Archived, without deleting anything:**
  - the old sessions in `data/casa_intento1/` (home, attempt 1);
  - the 4-class results in `results/4clases_intento1/`, and the 3-class ones in `results/3clases_intento1/`.
- **New setup, more controlled and easy to repeat in class:**
  - Boards fixed at **1 m**.
  - **empty:** nothing between the boards.
  - **still:** the hand held still between the two.
  - **motion:** passing the hand several times.
  - The person stays in the same place in all 3 classes: only the hand changes.
  - 6 rounds of 30 s, rotating the classes.

### Second dataset (hand setup, at 1 m): 18 sessions and leave-one-session-out evaluation
- **Dataset:** 18 sessions (6 per class, rotating the classes) giving 522 windows, 174 per class. Rate of 98–100 packets/s, except one `vacio` session (12:27) at 89.
- **Warning sign:** RSSI varies from -55 to -71 dBm between sessions, unrelated to the class. Body posture or placement probably changes from one session to the next.
- **Leave-one-session-out evaluation** (LOSO, 18 folds):
  - **Baseline (variance threshold): 56.1 %.**
  - **RF with motion features: 57.5 %.**
  - RF adding the static level: 55.2 %. The static level does not help, because of drift.
  - Chance is 33 %.
- **What is separated:**
  - **Motion yes:** 131 of 174 windows correct with the RF. It fails on sessions with low variance (the `movimiento` session at 12:32, with 0.044, the same as an empty one), where the hand was probably passed more slowly or away from the line.
  - **Empty versus still hand: ≈ chance.** A still hand barely changes the amplitude, and the drift between sessions is larger than that change.
- **Physical conclusion, useful for the presentation:**
  - With a **single link** and **only the amplitude** of the CSI from an ESP32, detecting a **still, small** object is not reliable.
  - **Motion** is detected, because it produces fast variations well above the noise.
  - Moreover, the complex model does not improve on the simple threshold: the problem is the information in the signal, not the model.

### Switch to 2 classes (sin_movimiento / movimiento) and fixing the "session fingerprint"
- **Decision:** go to 2 classes, `sin_movimiento` (no motion: empty and still) versus `movimiento` (motion). This is what the signal can separate reliably. The `vacio`/`quieto` sessions are grouped from `config.yaml` and nothing is deleted.
  - Data: 348 `sin_movimiento` windows and 174 `movimiento` windows.
- **First training with 2 classes** (fixed split):
  - Baseline **91.7 %**, RF **60.7 %**, CNN **60.0 %**.
  - The CNN always predicted the majority class.
- **Diagnosis:** the RF and the CNN were seeing the **absolute level** of the signal. The RF had it in the "energy" feature (the mean of X²) and the CNN received the uncentered window. That level changes between sessions (because of drift and the RSSI of -55 to -71), so the models were learning "which session it is" (its fingerprint) instead of "whether there is motion".
- **Fix:** make the models see only changes within the window.
  - In the RF, "energy" is replaced by the **rate of change** (mean of |x[t+1] − x[t]|).
  - The CNN receives each window **centered**: from each subcarrier its mean in the window is subtracted (`comun.entrada_cnn`). Training, evaluation, Grad-CAM and the viewer all use it identically.
- **Results after the fix** (fixed split by session, 145 test windows):

| Model | Accuracy | Inference/window |
|---|---|---|
| Baseline (variance threshold) | 91.7 % | 0.03 ms |
| Random Forest | 90.3 % | 27.6 ms |
| CNN | 92.4 % | 4.1 ms |

- **Leave-one-session-out cross-validation** (18 folds, more reliable with few sessions):
  - baseline **81.4 %**;
  - RF with the new features **87.7 %**.
- **Key lesson for the presentation:** the biggest jump (from 60 % to 90 %) did not come from a more complex model, but from **understanding the data**. The information that let the model cheat had to be taken away: recognizing the session.

### 1 s window, to make the demo more instantaneous
- **Change:** window from 2 s → **1 s** (with 50 % overlap), and the viewer recomputes the prediction every **0.25 s** instead of every 0.5 s. The 2 s results are kept in `results/2clases_ventana2s/` (2 classes, 2 s window).
- **Dataset:** it now gives 1062 windows of 100 samples × 52 subcarriers (before it was 522 of 200).
- **Comparison:**

| Model | 2 s (fixed split) | 1 s (fixed split) | 2 s (LOSO) | 1 s (LOSO) |
|---|---|---|---|---|
| Baseline | 91.7 % | 87.5 % | 81.4 % | 80.5 % |
| Random Forest | 90.3 % | 87.5 % | 87.7 % | 86.8 % |
| CNN | 92.4 % | 88.5 % | — | — |

- **Conclusion:** about 3–4 points are lost in exchange for reacting twice as fast (≈1 s versus ≈2 s). It is the classic trade-off between **latency and accuracy**: fewer samples per window give less information, but the response is faster. For the live demo it is worth it.

### Process figures for the presentation
- **New script:** `python/figuras_presentacion.py`, which generates 13 PNGs in `results/presentacion/` from the real data (the final dataset, attempt 1 and the discarded session).
- **Figures:**
  - the evolution of the 6 attempts;
  - baud rate versus packets/s;
  - link stability;
  - the 64 subcarriers;
  - the raw signal per class;
  - quality control;
  - drift between sessions;
  - the session fingerprint;
  - the baseline threshold;
  - the still-hand limit;
  - the learning curve;
  - feature importance;
  - latency versus accuracy.
- **Real learning curve** (accuracy on a new session, with 3 repetitions per point):

| Sessions per type | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Baseline | 74.2 % | 80.2 % | 79.9 % | 78.5 % | 80.9 % |
| Random Forest | 72.2 % | 80.1 % | 80.9 % | 84.7 % | 87.1 % |

  → With little data the threshold wins or ties; **with more data the AI beats it**. It is direct proof that the AI's performance depends on the data.

### The demo, adapted to 2 classes, and the final script
- **Viewer (`viewer.py`):**
  - It shows the question "Is there motion between the boards?" and the class in large type: **NO MOTION** (`SIN MOVIMIENTO`) in blue or **MOTION** (`MOVIMIENTO`) in teal.
  - Below it appears the "No-AI backup (threshold)".
  - **New smoothing** (`--suavizado 3`): a vote among the last 3 predictions (~0.75 s) so that it does not flicker live.
  - Tested by replaying a real motion session: it predicts MOTION, the backup agrees and about 100 packets/s arrive. (The interface was redesigned afterwards; see the next section.)

### Demo interface, redesigned
- **Header:** "WiFi Sensing · Camera-free motion detection".
- **Large colored card** with the result in white: **NO MOTION** (blue) or **MOTION** (teal). Below it, a **confidence bar** of the same color.
- **Indicators:**
  - a dot with the "no-AI backup (threshold)";
  - a green or red dot for the **link status**: OK with 80 packets/s or more.
- **Waterfall:**
  - axis in seconds;
  - subcarriers without signal in white;
  - **color scale with a fixed minimum (8)**, so that the empty room looks calm and motion stands out. Before, the scale adjusted itself and the noise of the empty room looked like motion.
- **Real captures** (replaying sessions): `results/presentacion/14a_demo_sin_movimiento.png` (NO MOTION, confidence 90 %) and `14b_demo_movimiento.png` (MOTION, confidence 100 %).

### Public repository
- https://github.com/AndressAlvarezz/WifiSensing, with the code, the real data, the trained models and the figures.

### Experiment: window size (0.5 / 1 / 2 / 3 s)
- **How it was done:**
  - Full pipeline (preprocessing, 3 models and evaluation) with each window, using temporary configs. The results are in `results/experimento_ventanas/v05…v30`.
  - In addition, `python/experimento_ventanas.py` measures the leave-one-session-out accuracy and the inference time of one window.
- **Fixed split by session:**

| Window | No. of windows | Baseline | Random Forest | CNN |
|---|---|---|---|---|
| 0.5 s | 2142 | 84.4 % | 86.1 % | 85.9 % |
| 1 s | 1062 | 87.5 % | 87.5 % | 88.5 % |
| 2 s | 522 | 91.7 % | 90.3 % | 92.4 % |
| 3 s | 342 | 92.6 % | 93.7 % | 90.5 % |

- **Leave-one-session-out** (more reliable):

| Window | Baseline | Random Forest | RF, time per window | Demo reaction |
|---|---|---|---|---|
| 0.5 s | 78.6 % | 86.9 % | ~21 ms | ~1.25 s |
| 1 s | 80.5 % | 86.8 % | ~19 ms | ~1.75 s |
| 2 s | 81.4 % | 87.7 % | ~22 ms | ~2.75 s |
| 3 s | 81.9 % | 88.3 % | ~21 ms | ~3.75 s |

  The reaction is computed as the window plus the viewer's smoothing (0.75 s).
- **Conclusions:**
  1. With the reliable evaluation, accuracy **barely changes** with the window: the RF goes from 86.8 % to 88.3 %. The fixed split exaggerates the differences, because with long windows there are few test windows.
  2. The **RF beats the threshold by 6–8 points at any window size**, and the difference is larger with short windows. With little information per window, the AI makes better use of the data.
  3. **Timings:**
     - The RF takes about 20 ms per window regardless of its size: the fixed cost of the 200 trees dominates.
     - The CNN takes between 4 and 14 ms, and the threshold less than 0.1 ms.
     - All of them are more than fast enough to predict every 0.25 s.
  4. **The 1 s window is a good compromise for the demo:** almost the same accuracy as the 3 s one and it reacts twice as fast. The 0.5 s one would be even faster, but the backup threshold drops to 78.6 %.
- **Figure:** `results/presentacion/15_experimento_ventanas.png`.

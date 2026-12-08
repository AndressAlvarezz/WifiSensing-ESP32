"""Visor en directo: cascada de la CSI + paquetes/s + prediccion (modelo y baseline).

En vivo:        python python/viewer.py --port COM5 [--modelo results/cnn.keras]
Sin placas:     python python/viewer.py --archivo data/raw/<sesion>.csv [--modelo results/rf.joblib]
La lectura serie va en un hilo con cola; si el puerto se cae, reintenta cada segundo.
La prediccion del baseline (varianza, sin IA) se muestra siempre como modo respaldo.
Necesita data/processed/preproc_params.npz (lo crea preprocess.py) para predecir.
"""
import argparse
import os
import queue
import threading
import time
from collections import deque

import numpy as np

import comun

SEGUNDOS_CASCADA = 5.0     # segundos de historia en la cascada
SEGUNDOS_BUFFER = 8.0      # historia que guardamos
INTERVALO_PREDICCION = 0.25  # cada cuanto se recalcula la prediccion (s)

# Colores de cada clase en pantalla, por orden de config.yaml (clase 0, clase 1, ...)
# Con 2 clases: sin_movimiento = azul, movimiento = verde agua
COLORES_CLASE = ["#257de0", "#00b894", "#f47230", "#f2a600"]


TEXTO = "#191919"
TEXTO_2 = "#666666"
GRIS_ESPERA = "#b5b5b5"      # tarjeta mientras no hay prediccion
COLOR_ENLACE_OK = "#0aac23"  # >= 80 paquetes/s
COLOR_ENLACE_MAL = "#dc3c3d" # enlace lento o caido
ESCALA_MINIMA = 8.0          # escala minima de color de la cascada (amplitud)


def nombre_para_pantalla(clase):
    """'sin_movimiento' -> 'SIN MOVIMIENTO' (texto grande de la demo)."""
    return clase.replace("_", " ").upper()


def nombre_para_tarjeta(clase):
    """Como nombre_para_pantalla pero en dos lineas si es largo: 'SIN\\nMOVIMIENTO'."""
    texto = nombre_para_pantalla(clase)
    if len(texto) > 11 and " " in texto:
        partes = texto.split(" ", 1)
        texto = partes[0] + "\n" + partes[1]
    return texto


def voto_mayoritario(historial):
    """Clase que mas se repite en las ultimas predicciones (evita parpadeos en la demo)."""
    cuentas = {}
    for c in historial:
        cuentas[c] = cuentas.get(c, 0) + 1
    mejor = historial[-1]
    for c in cuentas:
        if cuentas[c] > cuentas[mejor]:
            mejor = c
    return mejor


def hilo_serie(puerto, baud, num_sub, cola, estado, parar):
    """Lee el puerto serie y mete paquetes en la cola. Reconecta si falla."""
    import serial
    while not parar.is_set():
        ser = None
        try:
            ser = serial.serial_for_url(puerto, baudrate=baud, timeout=0.2)
            estado["texto"] = "conectado a " + str(puerto)
            while not parar.is_set():
                linea = ser.readline()
                if len(linea) == 0:
                    continue
                paquete = comun.parsear_linea(linea, num_sub)
                if paquete is None:
                    estado["descartadas"] += 1
                    continue
                try:
                    cola.put_nowait(paquete)
                except queue.Full:
                    estado["descartadas"] += 1
        except Exception as error:
            estado["texto"] = "sin conexion (" + str(error)[:40] + "), reintentando..."
            time.sleep(1.0)
        finally:
            if ser is not None:
                try:
                    ser.close()
                except Exception:
                    pass


def hilo_archivo(ruta, cola, estado, parar, velocidad):
    """Reproduce una sesion CSV en tiempo real (bucle) como si llegara por serie."""
    try:
        ts, rssi, amps = comun.leer_sesion(ruta)
    except Exception as error:
        estado["texto"] = "no puedo leer el archivo: " + str(error)
        return
    estado["texto"] = "reproduciendo " + os.path.basename(str(ruta))
    desplazamiento = 0.0
    duracion = (ts[-1] - ts[0]) + 10000.0
    while not parar.is_set():
        t_real0 = time.time()
        for i in range(len(ts)):
            if parar.is_set():
                return
            objetivo = (ts[i] - ts[0]) / 1e6 / velocidad
            espera = objetivo - (time.time() - t_real0)
            if espera > 0:
                time.sleep(espera)
            try:
                cola.put_nowait((ts[i] + desplazamiento, rssi[i], amps[i]))
            except queue.Full:
                estado["descartadas"] += 1
        desplazamiento += duracion


def predecir_en_vivo(modelo, params, ts, amps, n_ventana):
    """Preprocesa la cola de paquetes y predice. Devuelve (indice_clase, confianza) o None."""
    x = comun.aplicar_preprocesado(ts, amps, params)
    if len(x) < n_ventana:
        return None
    ventana = x[-n_ventana:][None, ...]
    pred, conf = comun.predecir_lote(modelo, ventana)
    return int(pred[0]), float(conf[0])


def cargar_opcional(ruta, cfg, nombre):
    """Carga un modelo si existe; si falla devuelve None y lo cuenta (no tumba el visor)."""
    if ruta is None or not os.path.exists(ruta):
        print("(" + nombre + ": no encontrado, se sigue sin el)")
        return None
    try:
        return comun.cargar_modelo(ruta, cfg)
    except Exception as error:
        print("(" + nombre + ": no se pudo cargar: " + str(error) + ")")
        return None


def main():
    parser = argparse.ArgumentParser(description="Visor en directo de CSI con prediccion")
    comun.agregar_arg_config(parser)
    parser.add_argument("--port", default=None, help="puerto serie, ej. COM5 (por defecto el de config)")
    parser.add_argument("--baud", type=int, default=None, help="baudios (por defecto el de config)")
    parser.add_argument("--archivo", default=None, help="CSV de sesion para reproducir sin placas")
    parser.add_argument("--velocidad", type=float, default=1.0, help="velocidad de reproduccion del archivo")
    parser.add_argument("--modelo", default=None, help="modelo .keras (CNN) o .joblib (RF/baseline)")
    parser.add_argument("--baseline", default=None,
                        help="baseline .joblib (por defecto results/baseline.joblib o _sintetico)")
    parser.add_argument("--params", default=None, help="preproc_params.npz (por defecto data/processed)")
    parser.add_argument("--segundos-max", type=float, default=None,
                        help="cierra solo tras estos segundos (para pruebas)")
    parser.add_argument("--guardar-png", default=None, help="guarda la ultima imagen en este PNG al salir")
    parser.add_argument("--sin-pantalla", action="store_true", help="backend Agg (sin ventana, para pruebas)")
    parser.add_argument("--suavizado", type=int, default=3,
                        help="voto entre las ultimas N predicciones (1 = sin suavizar; 3 = ~0,75 s)")
    args = parser.parse_args()

    import matplotlib
    if args.sin_pantalla:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cfg = comun.cargar_config(args.config)
    num_sub = cfg["csi"]["num_subportadoras"]
    clases = cfg["clases"]
    puerto = args.port if args.port is not None else cfg["serie"]["puerto"]
    baud = args.baud if args.baud is not None else cfg["serie"]["baud"]
    res = comun.carpeta(cfg, "results")

    # Parametros de preprocesado (los mismos que en el entrenamiento)
    ruta_params = args.params
    if ruta_params is None:
        ruta_params = str(comun.carpeta(cfg, "processed") / "preproc_params.npz")
    params = None
    if os.path.exists(ruta_params):
        params = comun.cargar_params(ruta_params)
    else:
        print("AVISO: no existe " + ruta_params + ": sin prediccion hasta ejecutar preprocess.py")
    fs = params["fs"] if params is not None else comun.FS_REMUESTREO
    n_ventana, _ = comun.tamano_ventana(cfg, fs)

    # Modelos
    modelo = cargar_opcional(args.modelo, cfg, "modelo") if args.modelo else None
    ruta_baseline = args.baseline
    if ruta_baseline is None:
        ruta_baseline = str(res / "baseline.joblib")
        if not os.path.exists(ruta_baseline):
            ruta_baseline = str(res / "baseline_sintetico.joblib")
    baseline = cargar_opcional(ruta_baseline, cfg, "baseline")
    modelo_sintetico = False
    for m in [modelo, baseline]:
        if m is not None and m.get("sintetico", False):
            modelo_sintetico = True

    # Hilo lector
    cola = queue.Queue(maxsize=5000)
    estado = {"texto": "iniciando", "descartadas": 0}
    parar = threading.Event()
    if args.archivo is not None:
        hilo = threading.Thread(target=hilo_archivo,
                                args=(args.archivo, cola, estado, parar, args.velocidad), daemon=True)
    else:
        hilo = threading.Thread(target=hilo_serie,
                                args=(puerto, baud, num_sub, cola, estado, parar), daemon=True)
    hilo.start()

    # Buffer de paquetes recientes
    max_paquetes = int(SEGUNDOS_BUFFER * cfg["wifi"]["paquetes_por_segundo"] * 1.5)
    buf_ts = deque(maxlen=max_paquetes)
    buf_amps = deque(maxlen=max_paquetes)
    llegadas = deque()  # instantes reales de llegada, para paquetes/s

    # ------------------------------------------------------------ Figura (interfaz de la demo)
    from matplotlib.patches import FancyBboxPatch, Rectangle
    plt.rcParams.update({"font.size": 14, "font.family": "DejaVu Sans"})
    fig = plt.figure(figsize=(16, 9))
    fig.patch.set_facecolor("white")
    try:
        fig.canvas.manager.set_window_title("WiFi Sensing - demo")
    except Exception:
        pass

    # Cabecera
    fig.text(0.04, 0.95, "WiFi Sensing", fontsize=28, fontweight="bold", color=TEXTO, va="center")
    fig.text(0.04, 0.905, "Detección de movimiento sin cámara · 2 ESP32 · CSI del WiFi",
             fontsize=15, color=TEXTO_2, va="center")
    if modelo_sintetico:
        fig.text(0.96, 0.95, "MODELO SINTÉTICO (no real)", fontsize=14, color="#dc3c3d",
                 ha="right", va="center", fontweight="bold")

    malla = fig.add_gridspec(1, 2, width_ratios=[2.4, 1.3], left=0.05, right=0.97,
                             top=0.84, bottom=0.08, wspace=0.12)
    ax_img = fig.add_subplot(malla[0, 0])
    ax_txt = fig.add_subplot(malla[0, 1])
    ax_txt.axis("off")
    ax_txt.set_xlim(0, 1)
    ax_txt.set_ylim(0, 1)

    # Cascada: subportadoras (vertical) x tiempo (horizontal, en segundos)
    n_cascada = int(SEGUNDOS_CASCADA * cfg["wifi"]["paquetes_por_segundo"])
    mapa = plt.get_cmap("viridis").copy()
    mapa.set_bad("white")  # las subportadoras sin senal (NaN) salen en blanco
    imagen = ax_img.imshow(np.zeros((num_sub, n_cascada)), aspect="auto", cmap=mapa,
                           vmin=-5, vmax=5, interpolation="nearest",
                           extent=[-SEGUNDOS_CASCADA, 0, num_sub - 0.5, -0.5])
    ax_img.set_title("Lo que «ve» el WiFi: %d subportadoras en los últimos %d s" % (num_sub, SEGUNDOS_CASCADA),
                     loc="left", fontsize=16, color=TEXTO, pad=10)
    ax_img.set_xlabel("Tiempo (s)  ·  ahora →", color=TEXTO_2)
    ax_img.set_ylabel("Subportadora", color=TEXTO_2)
    ax_img.tick_params(colors=TEXTO_2)
    for borde in ax_img.spines.values():
        borde.set_visible(False)

    # Panel derecho: pregunta, tarjeta con la clase, confianza, respaldo y estado
    ax_txt.text(0.5, 0.95, "¿Hay movimiento entre las placas?", fontsize=17, ha="center",
                va="center", color=TEXTO_2)
    tarjeta = FancyBboxPatch((0.04, 0.56), 0.92, 0.32, boxstyle="round,pad=0,rounding_size=0.06",
                             facecolor=GRIS_ESPERA, edgecolor="none", mutation_aspect=1.6)
    ax_txt.add_patch(tarjeta)
    txt_clase = ax_txt.text(0.5, 0.72, "ESPERANDO\nDATOS", fontsize=36, fontweight="bold",
                            ha="center", va="center", color="white", linespacing=1.1)
    txt_conf = ax_txt.text(0.04, 0.49, "", fontsize=15, ha="left", va="center", color=TEXTO)
    ax_txt.add_patch(Rectangle((0.04, 0.42), 0.92, 0.035, facecolor="#e6e6e6", edgecolor="none"))
    barra_conf = Rectangle((0.04, 0.42), 0.0, 0.035, facecolor=GRIS_ESPERA, edgecolor="none")
    ax_txt.add_patch(barra_conf)
    punto_base = ax_txt.scatter([0.06], [0.29], s=260, color=GRIS_ESPERA, zorder=3)
    txt_base = ax_txt.text(0.11, 0.29, "Respaldo sin IA (umbral): -", fontsize=15, ha="left",
                           va="center", color=TEXTO)
    punto_enlace = ax_txt.scatter([0.06], [0.17], s=260, color=GRIS_ESPERA, zorder=3)
    txt_tasa = ax_txt.text(0.11, 0.17, "", fontsize=15, ha="left", va="center", color=TEXTO)
    txt_estado = ax_txt.text(0.04, 0.04, "", fontsize=11, ha="left", va="center", color=TEXTO_2)

    ultima_prediccion = [0.0]
    historial = deque(maxlen=max(1, args.suavizado))  # ultimas clases predichas (para el voto)
    color_modelo = [GRIS_ESPERA]
    texto_modelo = ["ESPERANDO\nDATOS"]
    confianza = [0.0]
    texto_base = ["Respaldo sin IA (umbral): -"]
    color_base = [GRIS_ESPERA]
    t_inicio = time.time()
    avisos = {"error": ""}

    def actualizar():
        # 1) vaciar la cola
        for _ in range(3000):
            try:
                ts, rssi, amps = cola.get_nowait()
            except queue.Empty:
                break
            buf_ts.append(ts)
            buf_amps.append(amps)
            llegadas.append(time.time())
        ahora = time.time()
        while len(llegadas) > 0 and ahora - llegadas[0] > 1.0:
            llegadas.popleft()

        # 2) cascada
        if len(buf_ts) > 10:
            datos = np.array(buf_amps)[-n_cascada:]
            # Subportadoras sin senal (centro y guarda): casi no varian -> se pintan en blanco
            sin_senal = datos.std(axis=0) < 0.3
            datos = datos - datos.mean(axis=0, keepdims=True)
            imagen_datos = np.zeros((num_sub, n_cascada))
            imagen_datos[:, n_cascada - len(datos):] = datos.T
            imagen_datos[sin_senal, :] = np.nan
            imagen.set_data(imagen_datos)
            # Escala de color con un minimo fijo: asi la sala vacia se ve tranquila
            # y el movimiento destaca (si se ajustara solo, el ruido llenaria la escala)
            limite = max(float(np.nanpercentile(np.abs(datos), 98)), ESCALA_MINIMA)
            imagen.set_clim(-limite, limite)

        # 3) prediccion cada ~0.5 s
        if ahora - ultima_prediccion[0] >= INTERVALO_PREDICCION and params is not None and len(buf_ts) > 50:
            ultima_prediccion[0] = ahora
            ts_arr = np.array(buf_ts)
            amps_arr = np.array(buf_amps)
            # Solo los ultimos ~3 s (la ventana de 2 s mas margen para los bordes del filtro)
            corte = ts_arr[-1] - (cfg["ventana"]["segundos"] + 1.0) * 1e6
            sel = ts_arr >= corte
            if modelo is not None:
                r = predecir_en_vivo(modelo, params, ts_arr[sel], amps_arr[sel], n_ventana)
                if r is None:
                    texto_modelo[0] = "RECOGIENDO\nDATOS"
                    color_modelo[0] = GRIS_ESPERA
                    confianza[0] = 0.0
                else:
                    # Voto entre las ultimas predicciones para que no parpadee
                    historial.append(int(r[0]))
                    clase_final = voto_mayoritario(list(historial))
                    if clase_final < len(clases):
                        texto_modelo[0] = nombre_para_tarjeta(clases[clase_final])
                        color_modelo[0] = COLORES_CLASE[clase_final % len(COLORES_CLASE)]
                    else:
                        texto_modelo[0] = "?"
                    confianza[0] = float(r[1])
            if baseline is not None:
                rb = predecir_en_vivo(baseline, params, ts_arr[sel], amps_arr[sel], n_ventana)
                if rb is not None:
                    texto_base[0] = "Respaldo sin IA (umbral): " + nombre_para_pantalla(clases[rb[0]]).lower()
                    color_base[0] = COLORES_CLASE[rb[0] % len(COLORES_CLASE)]
                    if modelo is None:
                        # Sin modelo de IA: el baseline pasa a ser la prediccion principal
                        texto_modelo[0] = nombre_para_tarjeta(clases[rb[0]])
                        color_modelo[0] = COLORES_CLASE[rb[0] % len(COLORES_CLASE)]
                        confianza[0] = float(rb[1])

        # 4) pintar el panel derecho
        txt_clase.set_text(texto_modelo[0])
        tarjeta.set_facecolor(color_modelo[0])
        if confianza[0] > 0:
            nombre_modelo = "IA" if modelo is not None else "umbral"
            txt_conf.set_text("Confianza ({}): {:.0f} %".format(nombre_modelo, confianza[0] * 100))
        else:
            txt_conf.set_text("Confianza: -")
        barra_conf.set_width(0.92 * confianza[0])
        barra_conf.set_facecolor(color_modelo[0])
        txt_base.set_text(texto_base[0])
        punto_base.set_color(color_base[0])
        tasa = len(llegadas)
        if tasa >= 80:
            txt_tasa.set_text("Enlace OK · {} paquetes/s".format(tasa))
            punto_enlace.set_color(COLOR_ENLACE_OK)
        else:
            txt_tasa.set_text("Enlace lento · {} paquetes/s".format(tasa))
            punto_enlace.set_color(COLOR_ENLACE_MAL)
        txt_estado.set_text(estado["texto"] + "\nlíneas descartadas: " + str(estado["descartadas"]) + avisos["error"])

    # Bucle principal: nunca debe morir por un error puntual
    try:
        while plt.fignum_exists(fig.number):
            try:
                actualizar()
                avisos["error"] = ""
            except Exception as error:
                avisos["error"] = "\nerror: " + str(error)[:50]
            try:
                plt.pause(0.05)
            except Exception:
                break
            if args.segundos_max is not None and time.time() - t_inicio > args.segundos_max:
                break
    except KeyboardInterrupt:
        pass
    finally:
        parar.set()
        if args.guardar_png is not None:
            fig.savefig(args.guardar_png, dpi=100)
            print("Imagen guardada en", args.guardar_png)
        plt.close("all")
    print("Visor cerrado. Ultimo estado:", estado["texto"], "| prediccion:",
          texto_modelo[0].replace("\n", " "), "|", texto_base[0])


if __name__ == "__main__":
    main()
